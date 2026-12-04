import asyncio
import json

import httpx
import pytest

from shortpipeline import sound
from shortpipeline.providers import ProviderError, ai33, tts


def _mock_api(monkeypatch, handler):
    client_class = httpx.AsyncClient
    monkeypatch.setattr(ai33.httpx, "AsyncClient", lambda **kwargs: client_class(
        transport=httpx.MockTransport(handler), **kwargs))

    async def no_wait(_):
        pass

    monkeypatch.setattr(ai33.asyncio, "sleep", no_wait)


def test_ai33_narration_uses_task_api_and_srt_sync(monkeypatch, tmp_path):
    requests = []
    audio = b"ID3" + b"audio" * 250

    def handler(request):
        requests.append(request)
        if request.method == "POST":
            assert request.url.path == "/v3/text-to-speech"
            assert "multipart/form-data" in request.headers["content-type"]
            assert b"elevenlabs_bIHbv24MWmeRgasZH58o" in request.content and b"with_transcript" in request.content
            assert b"eleven_multilingual_v2" in request.content
            assert b"[whispers]" not in request.content
            return httpx.Response(200, json={"success": True, "task_id": "test"})
        if request.url.path == "/v1/task/test":
            if len(requests) == 2:
                return httpx.Response(200, json={"status": "doing"})
            return httpx.Response(200, json={"status": "done", "metadata": {
                "audio_url": "https://cdn.ai33.pro/voice.mp3", "srt_url": "https://cdn.ai33.pro/voice.srt"}})
        if request.url.path.endswith(".mp3"):
            return httpx.Response(200, content=audio)
        return httpx.Response(200, text="1\r\n00:00:01,200 --> 00:00:02,000\r\nO sino.\r\n")

    _mock_api(monkeypatch, handler)
    dest = tmp_path / "voice.mp3"
    words = asyncio.run(tts.synthesize("[whispers] O sino.", dest,
                                      {"provider": "ai33", "model": "elevenlabs_bIHbv24MWmeRgasZH58o"},
                                      {"ai33": {"api_key": "test"}}))
    assert dest.read_bytes() == audio
    assert [w["text"] for w in words] == ["O", "sino."]
    assert words[0]["start"] == 1.2 and words[-1]["end"] == 2.0
    assert all(r.headers.get("xi-api-key") == "test" for r in requests[:3])
    assert all("xi-api-key" not in r.headers for r in requests[3:])


def test_ai33_sfx_reuses_its_own_cache(monkeypatch, tmp_path):
    requests = []
    audio = b"ID3" + b"effect" * 200

    def handler(request):
        requests.append(request)
        if request.method == "POST":
            assert request.url.path == "/v1/task/sound-effect"
            payload = json.loads(request.content)
            assert payload["loop"] is True and payload["duration_seconds"] == 10
            return httpx.Response(200, json={"task_id": "test"})
        if request.url.path == "/v1/task/test":
            return httpx.Response(200, json={"status": "done", "metadata": {
                "audio_url": "https://cdn.openspeaker.ai/effect.mp3"}})
        return httpx.Response(200, content=audio)

    _mock_api(monkeypatch, handler)
    monkeypatch.setattr(sound, "CACHE", tmp_path)
    existing = tmp_path / f"{sound._key('wind', 10, True)}.mp3"
    existing.write_bytes(b"eleven" * 200)
    cfg = {"sfx": {"provider": "ai33"}, "ai33": {"api_key": "test"}}
    first = asyncio.run(sound.generate("wind", cfg, duration=10, loop=True))
    assert first != existing and first.read_bytes() == audio
    assert asyncio.run(sound.generate("wind", cfg, duration=10, loop=True)) == first
    assert len(requests) == 3


def test_ai33_api_error_can_trigger_the_narration_fallback(monkeypatch, tmp_path):
    _mock_api(monkeypatch, lambda _: httpx.Response(402))
    with pytest.raises(ProviderError, match="créditos insuficientes"):
        asyncio.run(tts.synthesize("O sino.", tmp_path / "voice.mp3",
                                   {"provider": "ai33", "voice_id": "bIHbv24MWmeRgasZH58o"}, {"ai33": {"api_key": "test"}}))


def test_ai33_uses_the_channel_elevenlabs_voice_and_model():
    assert ai33.voice_and_model({"voice_id": "nPczCjzI2devNBz1zQrb", "model": "eleven_v3"}) == (
        "elevenlabs_nPczCjzI2devNBz1zQrb", "eleven_v3")
    # formato antigo (ID completo no campo Modelo) continua valendo
    assert ai33.voice_and_model({"model": "elevenlabs_nPczCjzI2devNBz1zQrb"}) == (
        "elevenlabs_nPczCjzI2devNBz1zQrb", "eleven_multilingual_v2")
    # ID de outro provedor no Modelo: usa a voz ElevenLabs do canal
    assert ai33.voice_and_model({"voice_id": "nPczCjzI2devNBz1zQrb", "model": "minimax_x"})[0] == (
        "elevenlabs_nPczCjzI2devNBz1zQrb")
    for bad in ({"model": "minimax_voice"}, {}, {"voice_id": "x y"}):
        with pytest.raises(ProviderError, match="ElevenLabs"):
            ai33.voice_and_model(bad)
    assert tts.supports_tags({"provider": "ai33", "model": "eleven_v3"})


def test_ai33_waits_for_queue_slot_reports_task_errors_and_uses_word_timings(monkeypatch, tmp_path):
    posts = []
    audio = b"ID3" + b"audio" * 250
    words_json = json.dumps([{"text": "O sino.", "words": [
        {"text": "O", "start": 0.19, "end": 0.32, "type": "word"}, {"text": " ", "start": 0.32, "end": 0.32, "type": "spacing"},
        {"text": "sino.", "start": 0.32, "end": 0.9, "type": "word"}]}])

    def handler(request):
        if request.method == "POST":
            posts.append(request)
            if len(posts) < 3:  # fila cheia duas vezes
                return httpx.Response(429, json={"success": False, "message": "You have too many tasks in queue (10/10)"})
            return httpx.Response(200, json={"success": True, "task_id": f"t{len(posts)}"})
        if request.url.path == "/v1/task/t3":
            return httpx.Response(200, json={"status": "done", "metadata": {
                "audio_url": "https://cdn.ai33.pro/v.mp3", "json_url": "https://cdn.ai33.pro/v.json",
                "srt_url": "https://cdn.ai33.pro/v.srt"}})
        if request.url.path == "/v1/task/t4":
            return httpx.Response(200, json={"status": "error", "error_message": "elevenlabs_voice_not_found"})
        if request.url.path.endswith(".json"):
            return httpx.Response(200, text=words_json)
        return httpx.Response(200, content=audio)

    _mock_api(monkeypatch, handler)
    opts = {"provider": "ai33", "voice_id": "bIHbv24MWmeRgasZH58o", "model": "eleven_v3"}
    words = asyncio.run(tts.synthesize("O sino.", tmp_path / "a.mp3", opts, {"ai33": {"api_key": "test"}}))
    assert len(posts) == 3 and b"eleven_v3" in posts[-1].content
    assert words == [{"text": "O", "start": 0.19, "end": 0.32}, {"text": "sino.", "start": 0.32, "end": 0.9}]
    with pytest.raises(ProviderError, match="voz não existe no ElevenLabs"):
        asyncio.run(tts.synthesize("O sino.", tmp_path / "b.mp3", opts, {"ai33": {"api_key": "test"}}))


def test_ai33_word_timings_keep_the_script_text():
    heard = [{"text": t, "start": a, "end": b} for t, a, b in [
        ("Resta", 0.28, 0.5), ("em", 0.54, 0.6), ("número", 0.67, 0.95), ("dois", 0.99, 1.3), ("então", 1.35, 1.6),
        ("da", 1.62, 1.7), ("narração.", 1.72, 2.4)]]
    words = ai33.align("[whispers] Teste número dois da narração.", heard)
    assert [w["text"] for w in words] == ["[whispers]", "Teste", "número", "dois", "da", "narração."]
    assert words[2] == {"text": "número", "start": 0.67, "end": 0.95} and words[-1]["end"] == 2.4
    assert all(a["end"] <= b["start"] + 1e-9 for a, b in zip(words, words[1:]))
    assert words[1]["start"] >= 0.28 and words[1]["end"] <= 0.67
    assert [w["text"] for w in tts._drop_tag_words(words)][0] == "Teste"
