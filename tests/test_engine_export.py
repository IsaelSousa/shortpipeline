import json
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

from engine25d import export_video, load_scene


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requer FFmpeg e FFprobe")
class AudioExportTest(unittest.TestCase):
    def test_audio_matches_video_duration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scene_path = root / "scene.json"
            scene_path.write_text(json.dumps({
                "width": 160, "height": 100, "fps": 25, "duration": 0.28,
                "layers": [{"type": "text", "text": "Céu"}],
            }), encoding="utf-8")
            scene = load_scene(scene_path)

            for samples in (800, 8000):
                with self.subTest(audio_samples=samples):
                    track = root / "track.wav"
                    with wave.open(str(track), "wb") as audio:
                        audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                        audio.writeframes(bytes(samples * 2))

                    video = export_video(scene, root / "scene.mp4", audio=track)
                    report = subprocess.check_output([
                        "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(video),
                    ])
                    picture, sound = json.loads(report)["streams"]
                    self.assertEqual(picture["codec_name"], "h264")
                    self.assertEqual(picture["nb_frames"], "7")
                    self.assertEqual(sound["codec_name"], "aac")
                    self.assertAlmostEqual(float(sound["duration"]), 0.28, delta=0.002)
