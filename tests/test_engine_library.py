import json
import tempfile
import unittest
import wave
from pathlib import Path

from PIL import Image, ImageChops

from engine25d import AssetLibrary, SceneError, load_scene, render_frame
from engine25d.library import ensure_editable
from engine25d.scene import DEFAULT_FONT


class AssetLibraryTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "originais"
        self.source.mkdir()
        self.library = AssetLibrary(self.root / "library")

    def write(self, name, data, **fields):
        file = self.source / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps({**data, **fields}, ensure_ascii=False), encoding="utf-8")
        return file

    def test_saving_twice_reuses_revision_and_preserves_older_presets(self):
        original = self.library.save_character("Lúcia", {"hair": "bob"})
        repeated = self.library.save_character("Lúcia", {"hair": "bob"})
        changed = self.library.save_character("Lúcia", {"hair": "spiky"})
        self.assertEqual(original, repeated)
        self.assertNotEqual(original.revision, changed.revision)
        self.assertEqual(original.id, "lucia")
        self.assertEqual(json.loads(original.descriptor.read_text())["hair"], "bob")
        self.assertEqual(len(list(self.library.list("character"))), 2)
        with self.assertRaisesRegex(SceneError, "cópia editável"):
            ensure_editable(changed.descriptor)

    def test_scene_copy_keeps_nested_media_audio_and_presets_without_originals(self):
        Image.new("RGBA", (12, 12), (255, 60, 100, 255)).save(self.source / "image.png")
        audio = self.source / "line.wav"
        with wave.open(str(audio), "wb") as riff:
            riff.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            riff.writeframes(bytes(800))
        self.write("preset.json", {"hair": "spiky"})
        self.write("nested/sticker.json", {
            "width": 80, "height": 64, "duration": 1,
            "layers": [{"type": "image", "src": "../image.png"}],
        })
        original = self.write("main.json", {
            "width": 100, "height": 90, "duration": 1,
            "layers": [
                {"type": "asset", "src": "nested/sticker.json"},
                {"type": "text", "text": "OK", "font": str(DEFAULT_FONT), "y": -20, "size": 13},
                {"type": "character", "id": "Nico", "style_file": "preset.json", "x": 400},
            ],
            "events": [{"time": 0.3, "sound": "line.wav"}],
        })
        before = render_frame(load_scene(original), 0.2)
        asset = self.library.save("scene", original, soundtrack=audio)
        identical = self.library.save("scene", original, soundtrack=audio)
        self.assertEqual(identical, asset)
        self.assertEqual(len(list(self.library.list("character"))), 1)
        self.assertEqual(len(list((asset.directory / "deps").glob("*.wav"))), 1)

        self.source.rename(self.root / "originais-movidos")
        copy = self.library.use(asset.descriptor, self.root / "editavel")
        scene = load_scene(copy)
        self.assertEqual(len(scene.events), 2)
        self.assertTrue(all(event.sound.path.is_relative_to(copy.parent) for event in scene.events))
        self.assertIsNone(ImageChops.difference(before, render_frame(scene, 0.2)).getbbox())
        with self.assertRaisesRegex(SceneError, "já existe"):
            self.library.use(asset.directory, copy.parent)

    def test_sticker_asset_starts_at_cue_and_composites_with_transparency(self):
        sticker = self.write("sticker.json", {
            "width": 40, "height": 40, "duration": 1, "background": "#ffffff",
            "layers": [{"type": "shapes", "width": 10, "height": 10,
                        "shapes": [{"type": "rectangle", "fill": "#ff0000", "box": [0, 0, 9, 9]}],
                        "x": [{"time": 0, "value": 0}, {"time": 1, "value": 10}]}],
        })
        asset = self.library.save("character", sticker)
        parent = self.write("scene.json", {
            "width": 80, "height": 60, "duration": 2, "background": "#142c3b",
            "layers": [{"type": "asset", "src": str(asset.descriptor), "start": 0.5, "loop": True}],
        })
        scene = load_scene(parent)
        initial, playing, looped = (render_frame(scene, moment) for moment in (0.3, 0.75, 1.75))
        self.assertEqual(initial.getpixel((42, 30)), (20, 44, 59))
        self.assertEqual(playing.getpixel((42, 30)), (255, 0, 0))
        self.assertEqual(playing.getpixel((25, 20)), (20, 44, 59))
        self.assertIsNone(ImageChops.difference(playing, looped).getbbox())

    def test_scene_asset_cycles_do_not_leave_visible_partial_revisions(self):
        a = self.write("a.json", {"duration": 1, "layers": [{"type": "asset", "src": "b.json"}]})
        self.write("b.json", {"duration": 1, "layers": [{"type": "asset", "src": "a.json"}]})
        with self.assertRaisesRegex(SceneError, "circular"):
            load_scene(a)
        with self.assertRaisesRegex(SceneError, "circular"):
            self.library.save("scene", a)
        self.assertEqual(list(self.library.list()), [])
