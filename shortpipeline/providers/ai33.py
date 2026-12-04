"""Tarefas assíncronas de áudio da AI33.PRO.

A narração usa as vozes do ElevenLabs através da AI33 (`elevenlabs_<voice_id>`): a mesma voz escolhida no canal, com
o modelo ElevenLabs do campo Modelo. A conta aceita no máximo 10 tarefas na fila; aqui ficam até 4 por vez e um 429
espera a fila andar em vez de falhar.
"""

from __future__ import annotations

import asyncio
import difflib
import json
import os
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote

import httpx

from . import ProviderError

BASE = "https://api.ai33.pro"
VOICE_ID = re.compile(r"(?:elevenlabs|minimax|clone|edge|kokoro|vbee|fishaudio)_[\w.-]+")
ELEVEN_VOICE = re.compile(r"[A-Za-z0-9]{10,40}")
DEFAULT_MODEL = "eleven_multilingual_v2"
MAX_PARALLEL = 4
QUEUE_WAIT = 240  # segundos esperando vaga na fila da AI33 (HTTP 429)
TASK_ERRORS = {
    "elevenlabs_voice_not_found": "a voz não existe no ElevenLabs (confira a voz escolhida no canal)",
    "insufficient_credits": "créditos insuficientes",
}
_slots: dict = {}


def _slot() -> asyncio.Semaphore:
    """Semáforo do event loop atual (os testes e o servidor podem ter loops diferentes)."""
    loop = asyncio.get_running_loop()
    if loop not in _slots:
        _slots.clear()
        _slots[loop] = asyncio.Semaphore(MAX_PARALLEL)
    return _slots[loop]


def voice_and_model(opts: dict) -> tuple[str, str]:
    """Voz ElevenLabs do canal (`voice_id`) e modelo ElevenLabs (`model`). Aceita o formato antigo, em que o campo
    Modelo guardava o ID completo `elevenlabs_…`."""
    model = (opts.get("model") or "").strip()
    voice = (opts.get("voice_id") or "").strip()
    if model.startswith("elevenlabs_") and VOICE_ID.fullmatch(model):
        voice, model = model, ""
    elif VOICE_ID.fullmatch(model):
        if not voice:
            raise ProviderError("A AI33.PRO aqui usa vozes do ElevenLabs: escolha a voz do canal em Canais → Voz "
                                f"(o ID {model} é de outro provedor)")
        model = ""
    if voice.startswith("elevenlabs_"):
        voice = voice.removeprefix("elevenlabs_")
    if not ELEVEN_VOICE.fullmatch(voice):
        raise ProviderError("Escolha uma voz do ElevenLabs para o canal (Canais → Voz) para narrar pela AI33.PRO")
    if not model.startswith("eleven_"):
        model = DEFAULT_MODEL
    return "elevenlabs_" + voice, model
_CUE = re.compile(r"(\d+):(\d\d):(\d\d)[,.](\d{3})")


def api_key(providers_cfg: dict) -> str:
    return ((providers_cfg.get("ai33") or {}).get("api_key") or os.environ.get("AI33_API_KEY") or "").strip()


async def _task(client: httpx.AsyncClient, key: str, endpoint: str, **body) -> dict:
    async with _slot():
        return await _run_task(client, key, endpoint, **body)


async def _run_task(client: httpx.AsyncClient, key: str, endpoint: str, **body) -> dict:
    headers = {"xi-api-key": key}
    waited = 0.0
    while True:
        response = await client.post(BASE + endpoint, headers=headers, **body)
        # fila cheia (10 tarefas): espera a fila andar
        if response.status_code != 429 or waited >= QUEUE_WAIT:
            break
        await asyncio.sleep(5)
        waited += 5
    response.raise_for_status()
    data = response.json()
    task_id = data.get("task_id")
    if not isinstance(task_id, str) or not task_id or data.get("success") is False:
        raise ProviderError("AI33.PRO não retornou um ID de tarefa")
    url = BASE + "/v1/task/" + quote(task_id, safe="")
    while True:
        await asyncio.sleep(2)
        response = await client.get(url, headers=headers)
        if response.status_code in (429, 502, 503, 504):
            continue
        response.raise_for_status()
        data = response.json()
        status = data.get("status")
        if status == "done":
            return data
        if status not in ("doing", "pending", "queued"):
            reason = str(data.get("error_message") or data.get("error") or data.get("message") or "")
            reason = TASK_ERRORS.get(reason, reason)[:200]
            raise ProviderError(f"AI33.PRO: a tarefa falhou ({reason or status or 'status desconhecido'})")


async def _download(client: httpx.AsyncClient, url: str) -> bytes:
    target = httpx.URL(url)
    host = target.host or ""
    if (target.scheme != "https" or target.userinfo or target.port not in (None, 443)
            or not any(host == domain or host.endswith("." + domain) for domain in ("ai33.pro", "openspeaker.ai"))):
        raise ProviderError("AI33.PRO devolveu um endereço de download inesperado")
    # O CDN recebe somente a URL de download, sem o cabeçalho da chave.
    response = await client.get(target)
    response.raise_for_status()
    return response.content


async def _generate(providers_cfg: dict, endpoint: str, *, transcript: bool = False, **body) -> tuple[bytes, str]:
    key = api_key(providers_cfg)
    if not key:
        raise ProviderError("Configure a chave da AI33.PRO em Provedores ou AI33_API_KEY")
    try:
        async with asyncio.timeout(300 + QUEUE_WAIT), httpx.AsyncClient(timeout=30) as client:
            task = await _task(client, key, endpoint, **body)
            metadata = task.get("metadata") or {}
            url = metadata.get("audio_url") or metadata.get("output_uri") or task.get("output_uri")
            if not isinstance(url, str) or not url:
                raise ProviderError("AI33.PRO concluiu a tarefa sem arquivo de áudio")
            audio = await _download(client, url)
            if not audio.startswith(b"ID3") and not (len(audio) > 2 and audio[0] == 255 and audio[1] & 224 == 224):
                raise ProviderError("AI33.PRO devolveu um arquivo que não é MP3")
            captions = ""
            # tempos por palavra (json_url, alinhamento do ElevenLabs) e, na falta dele, a legenda SRT
            for kind in ("json_url", "srt_url") if transcript else ():
                if isinstance(metadata.get(kind), str) and metadata[kind]:
                    try:
                        captions = (await _download(client, metadata[kind])).decode("utf-8-sig")
                        break
                    except (httpx.HTTPError, httpx.InvalidURL, ProviderError, UnicodeError):
                        pass  # o áudio está pronto e a etapa de narração pode estimar a sincronia
            return audio, captions
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        detail = {401: "chave inválida", 402: "créditos insuficientes", 403: "acesso negado", 429: "limite de requisições"}.get(code)
        if code == 429:
            detail = "fila cheia por mais de 4 minutos (máx. 10 tarefas)"
        raise ProviderError(f"AI33.PRO HTTP {code}" + (f": {detail}" if detail else "")) from exc
    except (TimeoutError, httpx.TimeoutException) as exc:
        raise ProviderError("AI33.PRO excedeu o tempo limite") from exc
    except (httpx.RequestError, httpx.InvalidURL, ValueError, AttributeError) as exc:
        raise ProviderError("Não foi possível obter uma resposta válida da AI33.PRO") from exc


def _seconds(match: re.Match) -> float:
    h, m, s, ms = map(int, match.groups())
    return h * 3600 + m * 60 + s + ms / 1000


def _json_words(raw: str) -> list[dict] | None:
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    segments = data if isinstance(data, list) else [data]
    words = []
    for seg in segments:
        for w in (seg or {}).get("words") or [] if isinstance(seg, dict) else []:
            if isinstance(w, dict) and w.get("type", "word") == "word" and str(w.get("text") or "").strip():
                try:
                    words.append({"text": str(w["text"]).strip(), "start": float(w["start"]), "end": float(w["end"])})
                except (KeyError, TypeError, ValueError):
                    return None
    return words or None


def _srt_words(captions: str) -> list[dict]:
    from .tts import even_words

    words = []
    for cue in re.split(r"\n\s*\n", captions.replace("\r", "")):
        lines = cue.splitlines()
        for i, line in enumerate(lines):
            times = list(_CUE.finditer(line))
            if "-->" in line and len(times) == 2:
                start, end = map(_seconds, times)
                if end > start:
                    for word in even_words(" ".join(lines[i + 1:]), end - start):
                        words.append({**word, "start": start + word["start"], "end": start + word["end"]})
                break
    return words


def _norm(word: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", word.lower()) if ch.isalnum())


def align(text: str, heard: list[dict]) -> list[dict]:
    """O json da AI33 é uma transcrição do áudio (pode errar palavras). A legenda usa o texto do roteiro e só os
    tempos da transcrição: palavras que batem copiam o tempo; as outras são interpoladas entre as vizinhas."""
    tokens = re.findall(r"\S+", text)
    if not tokens or not heard:
        return []
    times: list[tuple[float, float] | None] = [None] * len(tokens)
    matcher = difflib.SequenceMatcher(None, [_norm(t) for t in tokens], [_norm(w["text"]) for w in heard],
                                      autojunk=False)
    for a, b, size in matcher.get_matching_blocks():
        for k in range(size):
            times[a + k] = (heard[b + k]["start"], heard[b + k]["end"])
    end_all = heard[-1]["end"]
    i = 0
    while i < len(tokens):
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < len(tokens) and times[j] is None:
            j += 1
        t0 = times[i - 1][1] if i > 0 else heard[0]["start"]
        t1 = times[j][0] if j < len(tokens) else end_all
        t1 = max(t1, t0)
        total = sum(len(tokens[k]) for k in range(i, j)) or 1
        t = t0
        for k in range(i, j):
            d = (t1 - t0) * len(tokens[k]) / total
            times[k] = (t, t + d)
            t += d
        i = j
    return [{"text": tok, "start": round(a, 3), "end": round(max(b, a), 3)} for tok, (a, b) in zip(tokens, times)]


async def narrate(text: str, dest: Path, opts: dict, providers_cfg: dict) -> list[dict]:
    voice, model = voice_and_model(opts)
    try:
        speed = float(opts.get("speed") if opts.get("speed") is not None else 1)
    except (TypeError, ValueError) as exc:
        raise ProviderError("A velocidade da AI33.PRO deve ser numérica") from exc
    if not 0.5 <= speed <= 1.5:
        raise ProviderError("A velocidade da AI33.PRO deve ficar entre 0,5 e 1,5")
    fields = {"text": text, "voice_id": voice, "model_id": model, "speed": str(speed), "with_transcript": "true"}
    audio, captions = await _generate(providers_cfg, "/v3/text-to-speech", transcript=True,
                                      files={name: (None, value) for name, value in fields.items()})
    dest.write_bytes(audio)
    heard = _json_words(captions)
    return (align(text, heard) if heard else None) or _srt_words(captions)


async def sound_effect(body: dict, providers_cfg: dict) -> bytes:
    audio, _ = await _generate(providers_cfg, "/v1/task/sound-effect",
                               json={**body, "model_id": "eleven_text_to_sound_v2"})
    return audio
