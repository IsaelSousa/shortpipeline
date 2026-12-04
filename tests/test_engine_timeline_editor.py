import json
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

from engine25d import SceneError, export_video, load_scene
from engine25d.timeline_document import TimelineDocument

PROJECT = Path(__file__).resolve().parents[1] / "engine25d"


class TimelineEditorTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.file = self.root / "timeline.json"

    def make_document(self, **fields):
        data = {"width": 120, "height": 120, "fps": 20, "duration": 3,
                "layers": [{"type": "text", "id": "label", "text": "Oi", "size": 24}], **fields}
        self.file.write_text(json.dumps(data), encoding="utf-8")
        return TimelineDocument(self.file)

    def test_move_resize_and_save_keep_linked_event_and_original_clip_definition(self):
        document = self.make_document(
            clips={"slide": {"duration": 1, "tracks": {"obj": {"x": 20}}}},
            events=[{"time": 0.4, "label": "Entrada", "play": {"clip": "slide", "bind": {"obj": "label"}},
                     "at": "label", "spark": {"size": 0.5}}],
        )
        before = self.file.read_bytes()
        clip = next(item for item in document.items() if item.kind == "play")
        self.assertTrue(document.edit(clip, frame=16, duration=0.5, intensity=0.6))
        self.assertEqual(document.scene.events[0].time, 0.8)
        self.assertIsNotNone(document.scene.events[0].spark)
        again = next(item for item in document.items() if item.kind == "play")
        self.assertEqual(again.duration, 0.5)
        self.assertEqual(again.intensity, 0.6)
        self.assertEqual(document.scene.composition.frame(0.9, document.scene.layers).states["label"]["x"], 12)
        self.assertEqual(self.file.read_bytes(), before)
        self.assertTrue(document.undo())
        self.assertFalse(document.dirty)
        self.assertTrue(document.redo())
        self.assertTrue(document.save())
        recovered = TimelineDocument(self.file)
        self.assertEqual(recovered.data["clips"]["slide"]["duration"], 1)
        self.assertEqual(recovered.data["events"][0]["play"]["speed"], 2)
        self.assertEqual(recovered.data["events"][0]["frame"], 16)
        self.assertFalse(document.dirty)

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requer FFmpeg")
    def test_auto_edit_is_per_occurrence_and_moves_with_the_audio_source(self):
        source = json.loads((PROJECT / "examples/composicao.json").read_text(encoding="utf-8"))
        source["audio_analysis"][0]["src"] = str(PROJECT / "examples/assets/riff-demo.flac")
        self.file.write_text(json.dumps(source), encoding="utf-8")
        document = TimelineDocument(self.file)
        clip = next(item for item in document.items() if item.origin == (0, "beat:0") and item.kind == "play")
        self.assertTrue(document.edit(clip, frame=18, duration=0.3, intensity=0.65))
        track = next(item for item in document.items() if item.origin == (0, "audio") and item.kind == "sound")
        self.assertTrue(document.edit(track, frame=3))
        cues = {event.origin: event for event in document.scene.events}
        self.assertEqual(cues[(0, "beat:0")].time, 21 / 30)
        self.assertEqual(cues[(0, "beat:0")].payload["play"][0]["strength"], 0.65)
        self.assertNotIn("strength", cues[(0, "beat:1")].payload["play"][0])
        self.assertNotIn("strength", document.data["audio_analysis"][0]["on_beat"]["play"][0])
        self.assertEqual(cues[(0, "audio")].time, 0.1)
        self.assertTrue(document.save())
        self.assertEqual(load_scene(self.file).events[0].sound.path, PROJECT / "examples/assets/riff-demo.flac")

    def test_failed_or_conflicting_edit_leaves_valid_working_scene(self):
        document = self.make_document(
            layers=[{"type": "character", "id": "x", "scale": 0.2}],
            events=[{"frame": 0, "character": "x", "action": {"name": "acenar", "duration": 0.8}},
                    {"frame": 20, "character": "x", "action": "apontar"}],
        )
        first = next(item for item in document.items() if item.kind == "action")
        with self.assertRaisesRegex(SceneError, "Ações sobrepostas"):
            document.edit(first, duration=1.2)
        self.assertFalse(document.dirty)
        self.assertFalse(document.undo())
        document.add_event(10, {"label": "Ponto", "marker": True})
        self.assertTrue(document.dirty)
        changed_outside = self.file.read_bytes() + b"\n"
        self.file.write_bytes(changed_outside)
        with self.assertRaisesRegex(SceneError, "mudou fora"):
            document.save()
        self.assertEqual(self.file.read_bytes(), changed_outside)

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requer FFmpeg")
    def test_trimmed_sound_in_editor_is_trimmed_in_export(self):
        file = self.root / "tom.wav"
        with wave.open(str(file), "wb") as note:
            note.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            note.writeframes(b"\x00\x30" * 8000)
        document = self.make_document(events=[{"time": 0.3, "sound": "tom.wav"}])
        sound = next(item for item in document.items() if item.kind == "sound")
        self.assertTrue(document.edit(sound, duration=0.2, intensity=0.5))
        video = export_video(document.scene, self.root / "video.mp4")
        samples = subprocess.check_output([
            "ffmpeg", "-v", "error", "-i", str(video), "-map", "0:a:0", "-ac", "1",
            "-ar", "8000", "-f", "s16le", "-",
        ])

        def level(time):
            start = round(time * 8000) * 2
            return max(abs(int.from_bytes(samples[n:n + 2], "little", signed=True))
                       for n in range(start, start + 200, 2))

        self.assertGreater(level(0.40), 1000)
        self.assertLess(level(0.64), 100)
