"""Audio transport for the local preview, backed by its export mix."""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from time import monotonic

from .export import audio_mix_arguments

CLOCK = re.compile(rb"(-?\d+(?:\.\d+)?)\s+M-A:")


class PreviewAudio:
    def __init__(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.wave = self.directory / "timeline.wav"
        self.mix = None
        self.player = None
        self.log = None
        self.tail = b""
        self.sample = None
        self.ready = False
        self.status = ""

    @staticmethod
    def _stop(process):
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=0.35)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    def prepare(self, scene, soundtrack=None):
        self.pause()
        self._stop(self.mix)
        self.mix, self.ready = None, False
        self.wave.unlink(missing_ok=True)
        args = audio_mix_arguments(scene, soundtrack)
        if not args:
            self.status = "Cena sem trilha"
            return
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg or not shutil.which("ffplay"):
            self.status = "Som da prévia requer FFmpeg e FFplay"
            return
        self.status = "Preparando áudio…"
        self.mix = subprocess.Popen(
            [ffmpeg, "-v", "error", "-nostdin", "-y", *args, "-map", "[mix]", "-c:a", "pcm_s16le", str(self.wave)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    def update(self):
        if self.mix is not None and (code := self.mix.poll()) is not None:
            self.ready = code == 0 and self.wave.is_file()
            self.status = "Áudio sincronizado" if self.ready else "Falha ao preparar áudio"
            self.mix = None
        return self.mix is None

    def play(self, time):
        self.pause()
        if not self.ready:
            return False
        logfile = self.directory / "player.log"
        with logfile.open("wb") as errors:
            self.player = subprocess.Popen(
                ["ffplay", "-nodisp", "-autoexit", "-loglevel", "error", "-stats",
                 "-ss", f"{time:.9f}", "-i", str(self.wave)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors,
            )
        self.log = logfile.open("rb")
        return True

    def position(self):
        if self.log is None:
            return None
        data = self.log.read()
        if data:
            buffer = self.tail + data
            pieces = buffer.split(b"\r")
            self.tail = pieces.pop()[-256:]
            points = CLOCK.findall(b"\r".join(pieces))
            if points:
                self.sample = float(points[-1]), monotonic()
        if self.player.poll() not in (None, 0):
            self.status = "Saída de áudio indisponível"
        if self.sample is None:
            return None
        return self.sample[0] + monotonic() - self.sample[1]

    def pause(self):
        self._stop(self.player)
        self.player = None
        if self.log is not None:
            self.log.close()
            self.log = None
        self.sample = None
        self.tail = b""

    def close(self):
        self.pause()
        self._stop(self.mix)
        self.temporary.cleanup()
