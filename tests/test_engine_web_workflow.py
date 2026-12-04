import json
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from engine25d import AssetLibrary
from engine25d.sequence import _render, compile_sequence, export_sequence
from engine25d.timeline_document import TimelineDocument
from engine25d.web import WebEditor


class WebWorkflowTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        patcher = patch.dict("os.environ", {"ENGINE25D_LIBRARY": str(self.root / "library")})
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, name, **fields):
        path = self.root / name
        path.write_text(json.dumps({
            "width": 96, "height": 64, "fps": 10, "duration": 2,
            "layers": [{"type": "group", "id": "grupo"}],
            **fields,
        }), encoding="utf-8")
        return path

    def editor(self, path):
        result = WebEditor(path, self.root, projects=self.root / "projects")
        self.addCleanup(result.executor.shutdown, wait=True, cancel_futures=True)
        return result

    def test_library_insert_and_draft_recovery_reopen_the_active_scene(self):
        initial = self.write("inicio.json")
        character = AssetLibrary().save_character("Dani", {"hair": "bob"})
        opening = self.editor(initial)
        opened = opening.project({"op": "create", "name": "Novo estúdio", "revision": 0})
        self.assertEqual(opened["state"]["name"], "novo-estudio")
        key = f"character:{character.id}:{character.revision}"
        result = opening.project({"op": "insert", "key": key, "revision": 1})
        self.assertTrue(result["state"]["dirty"])
        self.assertEqual(result["state"]["characters"], ["dani"])
        self.assertNotIn("dani", opening.document.path.read_text())
        changed = opening.change({"op": "add", "label": "Ação da câmera", "frame": 7, "revision": 2})
        self.assertTrue(changed["state"]["dirty"])

        restarted = self.editor(initial)
        state = restarted.state()
        self.assertEqual(state["name"], "novo-estudio")
        self.assertTrue(state["dirty"])
        self.assertIn("recuperado", state["recovery"])
        self.assertEqual(state["items"][0]["time"], 7 / state["fps"])
        self.assertIn("dani", state["characters"])
        restarted.change({"op": "save", "revision": 0})
        self.assertFalse(restarted.state()["dirty"])
        self.assertFalse(restarted.workspace.draft_path(restarted.document.path).exists())

    def test_external_change_preserves_conflicting_draft_as_a_copy(self):
        source = self.write("plano.json")
        first = self.editor(source)
        first.change({"op": "add", "label": "Rascunho", "frame": 3, "revision": 0})
        self.write("plano.json", background="#365060")
        second = self.editor(source)
        self.assertTrue(second.state()["recover_copy"])
        self.assertFalse(second.state()["dirty"])
        second.change({"op": "add", "label": "Outra edição", "frame": 6, "revision": 0})
        result = second.project({"op": "recover", "name": "Cópia recuperada", "revision": 1})
        self.assertEqual(result["state"]["items"][0]["label"], "Rascunho")
        self.assertEqual(json.loads(source.read_text())["background"], "#365060")

    def test_split_preserves_playback_samples_duplicate_delete_and_group_move(self):
        source = self.write(
            "timeline.json",
            clips={"andar": {"duration": 1, "tracks": {"alvo": {"x": {"mode": "add", "keys": [
                {"time": 0, "value": 0}, {"time": 1, "value": 80},
            ]}}}}},
            events=[{"frame": 3, "play": {"clip": "andar", "bind": {"alvo": "grupo"}}}],
        )
        document = TimelineDocument(source)
        before = [document.scene.composition.frame(t, document.scene.layers).states["grupo"]["x"]
                  for t in (0.6, 0.8, 1.0)]
        first = next(item for item in document.items() if item.kind == "play")
        second_key = document.split(first, 8)
        after = [document.scene.composition.frame(t, document.scene.layers).states["grupo"]["x"]
                 for t in (0.6, 0.8, 1.0)]
        for old, new in zip(before, after):
            self.assertAlmostEqual(old, new)
        second = next(item for item in document.items() if item.key == second_key)
        duplicate = document.duplicate(second, 14)
        clips = [item for item in document.items() if item.kind == "play"]
        self.assertEqual([round(item.time * 10) for item in clips], [3, 8, 14])
        self.assertTrue(document.move(clips[:2], 2))
        clips = [item for item in document.items() if item.kind == "play"]
        self.assertEqual([round(item.time * 10) for item in clips], [5, 10, 14])
        self.assertTrue(document.delete([next(item for item in document.items() if item.key == duplicate)]))
        self.assertEqual(len([item for item in document.items() if item.kind == "play"]), 2)
        self.assertTrue(document.undo())
        self.assertEqual(len([item for item in document.items() if item.kind == "play"]), 3)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requer FFmpeg")
    def test_assembly_cuts_changes_resolution_and_keeps_music_through_the_join(self):
        first = self.write("rosa.json", background="#df6080", width=100, height=80)
        second = self.write("verde.json", background="#40c0a0", width=80, height=60, fps=12)
        song = self.root / "musica.wav"
        with wave.open(str(song), "wb") as audio:
            audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            audio.writeframes(b"\x10\x18" * 18000)
        sequence = compile_sequence([(first, 0.2, 0.8), (second, 0.6, 1.2)], song, shot_sound=False)
        self.assertEqual(sequence.frame_count, 12)
        self.assertEqual(_render(sequence, 0.5).getpixel((50, 40)), (223, 96, 128))
        self.assertEqual(_render(sequence, 0.6).getpixel((50, 40)), (64, 192, 160))
        output = export_sequence(sequence, self.root / "montagem.mp4")
        decoded = subprocess.check_output([
            "ffmpeg", "-v", "error", "-i", str(output), "-map", "0:a:0",
            "-ac", "1", "-ar", "8000", "-f", "s16le", "-",
        ])
        for moment in (0.3, 0.59, 0.62, 1.05):
            i = round(8000 * moment) * 2
            self.assertGreater(abs(int.from_bytes(decoded[i:i + 2], "little", signed=True)), 1000)
