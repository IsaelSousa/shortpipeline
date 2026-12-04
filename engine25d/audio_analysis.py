"""Detect emphasized attacks and derive a mouth envelope from local audio."""
from array import array
from functools import lru_cache
from math import ceil, pi, sin, sqrt
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess
import sys
import tempfile

from .character import ACTION_DURATIONS, ease
from .scene import SceneError, Track, _asset_path, _integer, _number, _object

RATE = 16000
WINDOW = RATE // 100
STEP = WINDOW / RATE


@lru_cache(maxsize=8)
def _features(path: Path, revision: int, size: int, duration: float):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SceneError("A análise de áudio precisa do FFmpeg no PATH.")
    command = [
        ffmpeg, "-v", "error", "-nostdin", "-i", str(path), "-t", f"{duration:.9f}",
        "-map", "0:a:0", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1",
    ]
    energy, attack = [], []
    previous = 0
    with tempfile.TemporaryFile() as errors:
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors) as process:
            try:
                for block in iter(lambda: process.stdout.read(2 * WINDOW), b""):
                    samples = array("h")
                    samples.frombytes(block)
                    if sys.byteorder != "little":
                        samples.byteswap()
                    total, difference = 0, 0
                    for sample in samples:
                        total += sample * sample
                        difference += (sample - previous) ** 2
                        previous = sample
                    energy.append(sqrt(total / len(samples)) / 32768)
                    attack.append(sqrt(difference / len(samples)) / 32768)
            except BaseException:
                process.kill()
                raise
        if process.returncode or not energy:
            errors.seek(0)
            detail = errors.read().decode("utf-8", errors="replace").strip()
            raise SceneError(f"Não foi possível analisar o áudio {path}. {detail}")
    return tuple(energy), tuple(attack)


def detect_beats(energy, attack, sensitivity, min_interval):
    """Find rising transients relative to a short local history."""
    peaks = []
    peak = max(energy, default=0)
    floor = max(0.002, peak * (0.19 - 0.14 * sensitivity))
    level = [rms + 1.2 * high for rms, high in zip(energy, attack)]
    gap = min_interval / STEP
    threshold = 2.85 - 1.45 * sensitivity
    for i, rms in enumerate(energy):
        if rms < floor or (peaks and i - peaks[-1] < gap - 1e-8):
            continue
        before = level[max(0, i - 12):max(0, i - 2)]
        baseline = max(floor, median(before) if before else 0)
        previous = level[i - 1] if i else 0
        if level[i] >= threshold * baseline and level[i] >= previous * 1.12:
            peaks.append(i)
    return tuple(index * STEP for index in peaks)


def speech_envelope(energy):
    """Gate silence and normalize mouth opening against the louder windows."""
    loud = sorted(value for value in energy if value > 0.002)
    if not loud:
        return (0.0,) * len(energy)
    reference = loud[min(len(loud) - 1, int(len(loud) * 0.85))]
    gate = max(0.002, reference * 0.07)
    values = []
    for i, rms in enumerate(energy):
        neighboring = energy[max(0, i - 1):i + 2]
        smooth = (rms + sum(neighboring) / len(neighboring)) * 0.5
        values.append(ease((smooth - gate) / max(0.002, reference * 0.66)))
    return tuple(values)


_VOWEL_CLUSTER_RE = re.compile(r"[aeiouáéíóúâêîôûãõàüy]+", re.IGNORECASE)


def _syllable_peaks(text: str) -> list[float]:
    clusters = _VOWEL_CLUSTER_RE.findall(text or "")
    if not clusters:
        return [0.82] if re.search(r"\w", text or "") else []
    peaks = []
    for cl in clusters:
        ch = cl[0].lower()
        if ch in "aáàâã":
            peaks.append(0.95)
        elif ch in "eéêoóôõ":
            peaks.append(0.84)
        else:
            peaks.append(0.72)
    return peaks


def word_timing_envelope(words, duration: float, step: float = STEP) -> tuple[float, ...]:
    """Gera envelope de abertura bucal por sílabas a partir dos tempos de palavras, zerando nas pausas."""
    n = max(1, int(ceil(duration / step)))
    values = [0.0] * n
    parsed = []
    for w in words or ():
        if not isinstance(w, dict):
            continue
        txt = str(w.get("text") or "")
        st = max(0.0, float(w.get("start", 0.0)))
        en = min(duration, float(w.get("end", 0.0)))
        peaks = _syllable_peaks(txt)
        if en > st + 1e-4 and peaks:
            parsed.append((st, en, peaks))
    for w_idx, (st, en, peaks) in enumerate(parsed):
        n_syl = len(peaks)
        syl_dur = (en - st) / n_syl
        prev_touch = w_idx > 0 and (st - parsed[w_idx - 1][1]) < 0.035
        next_touch = (w_idx + 1 < len(parsed)) and (parsed[w_idx + 1][0] - en) < 0.035
        i0 = max(0, int(st / step))
        i1 = min(n - 1, int(ceil(en / step)))
        for idx in range(i0, i1 + 1):
            t = idx * step
            if t < st or t > en:
                continue
            rel = (t - st) / syl_dur
            k = min(n_syl - 1, max(0, int(rel)))
            u = max(0.0, min(1.0, rel - k))
            floor_left = 0.16 if (k > 0 or prev_touch) else 0.0
            floor_right = 0.16 if (k < n_syl - 1 or next_touch) else 0.0
            edge_floor = floor_left * (1.0 - u) + floor_right * u
            val = edge_floor + (peaks[k] - edge_floor) * (sin(pi * u) ** 0.85)
            if val > values[idx]:
                values[idx] = min(1.0, val)
    return tuple(values)


def build_word_speech_track(
    words,
    duration: float,
    *,
    audio_values: tuple[float, ...] | None = None,
    start: float = 0.0,
    step: float = STEP,
) -> Track:
    """Combina envelope silábico dos tempos de palavras com energia de áudio (ou usa só palavras)."""
    w_env = word_timing_envelope(words, max(0.05, duration - start), step=step)
    points = []
    for i, w_val in enumerate(w_env):
        t = start + i * step
        if t >= duration:
            break
        if w_val <= 0.0:
            val = 0.0
        elif audio_values is not None and i < len(audio_values):
            val = w_val * (0.45 + 0.55 * audio_values[i])
        else:
            val = w_val
        points.append((t, round(val, 4)))
    points.append((duration, 0.0))
    if start > 0:
        points.insert(0, (max(0.0, start - min(step, start)), 0.0))
    times, strengths = zip(*points)
    return Track(times, strengths, ("linear",) * len(times))


def _phrases(values):
    start = last = None
    for index, value in enumerate(values):
        if value > 0.08:
            if start is None:
                start = index
            last = index
        elif start is not None and index - last >= 25:
            if last - start >= 5:
                yield start * STEP, (last + 1) * STEP
            start = last = None
    if start is not None and last - start >= 5:
        yield start * STEP, (last + 1) * STEP


def _trigger(spec, key, label):
    if key not in spec:
        return None
    template = _object(spec[key], f"{label}.{key}")
    if "time" in template or "frame" in template:
        raise SceneError(f"{label}.{key} recebe seu tempo da análise de áudio.")
    return template


def _timed(template, time, label):
    return {"time": time, "label": label, "marker": True, **(template or {})}


def analyze_sources(data, base, duration, fps, characters, validate_event):
    if not isinstance(data, list):
        raise SceneError("audio_analysis deve ser uma lista.")
    entries, speech = [], {}
    for index, value in enumerate(data):
        label = f"audio_analysis[{index}]"
        spec = _object(value, label)
        mode = spec.get("mode")
        if mode not in ("beats", "speech"):
            raise SceneError(f"{label}.mode aceita beats ou speech.")
        identity = spec.get("character")
        on_beat = _trigger(spec, "on_beat", label)
        on_speech = _trigger(spec, "on_speech", label)
        on_pause = _trigger(spec, "on_pause", label)
        if (mode == "beats" and (on_speech is not None or on_pause is not None or "words" in spec)
                or mode == "speech" and on_beat is not None):
            raise SceneError(f"{label} declara gatilhos incompatíveis com o modo {mode}.")
        for template in (on_beat, on_speech, on_pause):
            if template is not None:
                validate_event(_timed(template, 0, label))
        generic = on_beat is not None if mode == "beats" else (on_speech is not None or on_pause is not None)
        if identity is None and not generic:
            raise SceneError(f"{label}.character deve identificar um personagem.")
        if identity is not None and (not isinstance(identity, str) or identity not in characters):
            raise SceneError(f"{label}.character deve identificar um personagem.")
        start = _number(spec.get("time", 0), f"{label}.time", 0, duration)
        if start >= duration:
            raise SceneError(f"{label} deve começar antes do fim da cena.")
        length = None
        if "duration" in spec:
            length = _number(spec["duration"], f"{label}.duration", 0.001, 86400)
        analyzed_duration = duration - start if length is None else min(length, duration - start)
        end_time = start + analyzed_duration
        overrides = _object(spec.get("overrides", {}), f"{label}.overrides")
        for cue, override in overrides.items():
            override = _object(override, f"{label}.overrides.{cue}")
            if set(override) - {"frame_offset", "action", "play", "spark", "shake", "sound", "disabled", "remove"}:
                raise SceneError(f"{label}.overrides.{cue} contém uma propriedade desconhecida.")
            _integer(override.get("frame_offset", 0), f"{label}.overrides.{cue}.frame_offset",
                     -86400 * fps, 86400 * fps)
            removed = override.get("remove", [])
            if (type(override.get("disabled", False)) is not bool or not isinstance(removed, list)
                    or any(key not in ("action", "play", "spark", "shake", "sound", "set") for key in removed)):
                raise SceneError(f"{label}.overrides.{cue} contém uma remoção inválida.")

        def emit(cue, entry):
            override = dict(overrides.get(cue, {}))
            if override.pop("disabled", False):
                return
            removed = override.pop("remove", [])
            if "frame_offset" in override:
                offset = override.pop("frame_offset")
                last = max(0, ceil(duration * fps - 1e-9) - 1)
                frame = min(last, max(0, round(entry["time"] * fps) + offset))
                entry["time"] = frame / fps
            entry.update(override)
            for key in removed:
                entry.pop(key, None)
            if removed:
                entry["marker"] = True
            entries.append(((index, cue), entry))

        words = spec.get("words")
        if words is not None and not isinstance(words, list):
            raise SceneError(f"{label}.words deve ser uma lista de tempos de palavras.")
        raw_src = spec.get("src")
        if raw_src is None and mode == "speech" and words is not None:
            playback = spec.get("play", False)
            if type(playback) is not bool:
                raise SceneError(f"{label}.play deve ser booleano.")
            if playback:
                raise SceneError(f"{label}.src é obrigatório quando play=True.")
            tr = build_word_speech_track(words, end_time, audio_values=None, start=start)
            if identity is not None:
                speech.setdefault(identity, []).append(tr)
            continue

        path = _asset_path(base, raw_src, f"{label}.src").resolve()
        if not path.is_file():
            raise SceneError(f"{label}.src não foi encontrado ({path}).")
        source_name = identity or path.stem
        info = path.stat()
        energy, attack = _features(path, info.st_mtime_ns, info.st_size, analyzed_duration)
        playback = spec.get("play", True)
        if type(playback) is not bool:
            raise SceneError(f"{label}.play deve ser booleano.")
        if playback:
            sound = {"src": str(path), "gain": spec.get("gain", 1)}
            if length is not None:
                sound["duration"] = length
            emit("audio", {"time": start, "label": f"Áudio · {source_name}", "sound": sound})

        if mode == "speech":
            values = speech_envelope(energy)
            if words:
                tr = build_word_speech_track(words, end_time, audio_values=values, start=start)
                if identity is not None:
                    speech.setdefault(identity, []).append(tr)
            else:
                points = [(start + i * STEP, level) for i, level in enumerate(values) if start + i * STEP < end_time]
                end = min(end_time, start + len(values) * STEP)
                points.append((end, 0))
                if start > 0:
                    points.insert(0, (max(0, start - min(STEP, start)), 0))
                times, strengths = zip(*points)
                if identity is not None:
                    speech.setdefault(identity, []).append(Track(times, strengths, ("linear",) * len(times)))
            for phrase, (onset, pause) in enumerate(_phrases(values)):
                if start + onset < end_time:
                    emit(f"speech:{phrase}", _timed(on_speech, start + onset, f"Fala · {source_name}"))
                if start + pause < duration:
                    emit(f"pause:{phrase}", _timed(on_pause, start + pause, f"Pausa · {source_name}"))
            continue

        sensitivity = _number(spec.get("sensitivity", 0.6), f"{label}.sensitivity", 0, 1)
        interval = _number(spec.get("min_interval", 0.24), f"{label}.min_interval", 0.05, 60)
        frames = dict.fromkeys(round((start + time) * fps)
                               for time in detect_beats(energy, attack, sensitivity, interval))
        hits = [frame / fps for frame in frames if frame / fps < duration]
        if on_beat is not None:
            for beat, time in enumerate(hits):
                emit(f"beat:{beat}", _timed(on_beat, time, f"Ataque {beat + 1} · {source_name}"))
            continue

        action = spec.get("action", "guitarra")
        if not isinstance(action, str) or action not in ACTION_DURATIONS:
            raise SceneError(f"{label}.action deve ser uma ação conhecida.")
        if action == "guitarra" and not characters[identity].guitar:
            raise SceneError(f"{label} exige o acessório guitar para a ação guitarra.")
        for hit_index, time in enumerate(hits):
            clip = ACTION_DURATIONS[action]
            if hit_index + 1 < len(hits):
                clip = min(clip, hits[hit_index + 1] - time)
            event = {
                "time": time, "label": f"Ataque {hit_index + 1} · {identity}", "character": identity,
                "action": {"name": action, "duration": clip}, "spark": spec.get("spark", {}),
            }
            if action == "guitarra":
                event["anchor"] = "guitar"
            if "shake" in spec:
                event["shake"] = spec["shake"]
            emit(f"beat:{hit_index}", event)
    return entries, speech
