"""Verifica a cadência ao cortar uma animação legendada com B-frames."""
import asyncio
import json
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from shortpipeline.pipeline.animated_e25d import _captioned
from shortpipeline.render import mux_animation


@pytest.mark.skipif(not all(map(shutil.which, ("ffmpeg", "ffprobe"))), reason="Requer FFmpeg")
@pytest.mark.parametrize("fps", [15, 30])
def test_captioned_animation_ends_on_regular_frame(tmp_path, fps):
    silent, voice, captions, result = (tmp_path / name for name in
                                       ("silent.mp4", "voice.wav", "captioned.mp4", "preview.mp4"))
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    f"testsrc2=size=144x256:rate={fps}:duration=1.5", "-c:v", "libx264",
                    str(silent), "-f", "lavfi", "-i", "sine=duration=1", str(voice)], check=True)
    (tmp_path / "timings.json").write_text(json.dumps([[{"text": "Um", "start": 0, "end": 1}]]))
    ctx = SimpleNamespace(dir=tmp_path, ch={"video": {}}, data={"durations": [1.0]})
    asyncio.run(_captioned(ctx, silent, captions, (144, 256)))
    asyncio.run(mux_animation(captions, voice, {}, "test", result, total=1, music=None))
    frames = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
        "frame=pts_time", "-of", "json", str(result)
    ]))["frames"]
    assert [float(f["pts_time"]) for f in frames] == pytest.approx([i / fps for i in range(fps)], abs=1e-6)
