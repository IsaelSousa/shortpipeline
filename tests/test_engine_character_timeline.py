import json
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from dataclasses import replace

from PIL import ImageChops

from engine25d import SceneError, export_video, load_scene, render_frame
from engine25d.character import SHIELD_STRAP


class CharacterTimelineTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def load(self, layers, events):
        path = self.root / "scene.json"
        path.write_text(json.dumps({
            "width": 160, "height": 128, "fps": 20, "duration": 2,
            "layers": layers, "events": events,
        }), encoding="utf-8")
        return load_scene(path)

    def test_native_armor_equipment_follows_each_wrist(self):
        scene = self.load([{
            "type": "character", "id": "paladina", "pose": "guard",
            "style": {"outfit": "plate_armor"}, "scale": 0.3, "y": 54,
            "equipment": {"left_hand": "sun_shield", "right_hand": "sword"},
        }], [{"time": 0, "character": "paladina", "action": "apontar"}])
        knight = scene.layers[0]
        for t in (0, 0.6, 1.5):
            self.assertEqual(knight.local_anchor(t, "hand"), knight.local_anchor(t, "right_hand"))
            self.assertLess(knight.local_anchor(t, "left_hand").x, knight.local_anchor(t, "right_hand").x)
            joints, *_ = knight.pose(t)
            # The sword handle sits in the right fist; the shield is strapped to the left forearm.
            grip = joints["right_hand"].attach(0, 8)
            self.assertAlmostEqual(joints["right_hand_item"].x, grip.x)
            self.assertAlmostEqual(joints["right_hand_item"].y, grip.y)
            strap = joints["left_forearm"].attach(0, knight.lower * SHIELD_STRAP)
            self.assertAlmostEqual(joints["left_hand_item"].x, strap.x)
            self.assertAlmostEqual(joints["left_hand_item"].y, strap.y)
        self.assertIsNotNone(render_frame(scene, 0.6, transparent=True).getbbox())

    def test_raise_shield_keeps_feet_and_raises_the_equipped_hand(self):
        for side in ("left", "right"):
            slot = f"{side}_hand"
            with self.subTest(side=side):
                scene = self.load([{
                    "type": "character", "id": "paladina", "pose": "guard",
                    "equipment": {slot: "sun_shield"}, "y": 56, "scale": 0.32,
                }], [{"time": 0.1, "character": "paladina", "action": "levantar_escudo"}])
                knight = scene.layers[0]
                rest, *_ = knight.pose(0.1)
                raised, *_ = knight.pose(1.0)
                after, *_ = knight.pose(1.95)
                self.assertGreater(rest[slot].y - raised[slot].y, 30)
                idle, *_ = replace(knight, actions={}).pose(1.95)
                self.assertEqual(after[slot], idle[slot])
                self.assertGreater(raised["torso"].y - rest["torso"].y, 3)
                strap = raised[slot.replace("hand", "forearm")].attach(0, knight.lower * SHIELD_STRAP)
                self.assertAlmostEqual(strap.x, raised[f"{slot}_item"].x)
                self.assertAlmostEqual(strap.y, raised[f"{slot}_item"].y)
                idle_legs = knight.braced_legs(rest["torso"])
                raised_legs = knight.braced_legs(raised["torso"])
                for foot in ("left_foot", "right_foot"):
                    self.assertEqual(idle_legs[foot], raised_legs[foot])
                self.assertNotEqual(idle_legs["left_thigh"], raised_legs["left_thigh"])
                self.assertIsNotNone(ImageChops.difference(
                    render_frame(scene, 0.1).convert("RGB"), render_frame(scene, 1).convert("RGB"),
                ).getbbox())

    def test_raise_shield_requires_an_equipped_shield(self):
        with self.assertRaisesRegex(SceneError, "sun_shield"):
            self.load([{"type": "character", "id": "a"}],
                      [{"time": 0, "character": "a", "action": "levantar_escudo"}])

    def test_unknown_equipment_is_rejected(self):
        with self.assertRaisesRegex(SceneError, "equipment"):
            self.load([{"type": "character", "id": "a", "equipment": {"left_hand": "unknown"}}], [])

    def test_same_wave_reaches_two_different_rigs_and_returns_to_idle(self):
        layers = [
            {"type": "character", "id": "a", "x": -35, "y": 53, "scale": 0.3,
             "style": {"height": 0.82, "build": "slim", "outfit": "dress", "hair": "bob"}},
            {"type": "character", "id": "b", "x": 35, "y": 53, "scale": 0.3,
             "style": {"height": 1.19, "build": "broad", "accessories": ["aviators"]}},
        ]
        events = [{"character": key, "frame": 2, "action": "acenar"} for key in ("a", "b")]
        animated = self.load(layers, events)
        idle = self.load(layers, [])
        a, b = animated.layers
        self.assertNotEqual(a.upper, b.upper)
        for character, rest in zip(animated.layers, idle.layers):
            raised = character.anchor(0.8, "hand")
            self.assertLess(raised["y"], rest.anchor(0.8, "hand")["y"])
            self.assertEqual(character.anchor(1.8, "hand"), rest.anchor(1.8, "hand"))
        self.assertIsNotNone(ImageChops.difference(render_frame(animated, 0.8), render_frame(idle, 0.8)).getbbox())
        self.assertEqual(render_frame(animated, 0.8, max_side=80).size, (80, 64))

    def test_simultaneous_effects_use_the_character_anchor(self):
        scene = self.load(
            [{"type": "character", "id": "g", "style": {"accessories": ["guitar"]}}],
            [{"time": 0.75, "label": "Acorde", "character": "g", "anchor": "guitar",
              "spark": {"duration": 0.2}, "shake": {}, "action": "guitarra"}],
        )
        character = scene.layers[0]
        event = scene.events[0]
        by_id = {"g": character}
        self.assertIsNone(event.spark_frame(0.74, by_id))
        _, effect = event.spark_frame(0.75, by_id)
        self.assertEqual(effect["x"], character.anchor(0.75, "guitar")["x"])
        self.assertEqual(effect["y"], character.anchor(0.75, "guitar")["y"])
        self.assertEqual(event.camera_offset(0.74), (0, 0))
        self.assertNotEqual(event.camera_offset(0.75), (0, 0))
        self.assertIsNone(event.spark_frame(0.96, by_id))

    def test_overlapping_actions_raise_a_scene_error(self):
        with self.assertRaisesRegex(SceneError, "Ações sobrepostas"):
            self.load(
                [{"type": "character", "id": "a"}],
                [{"character": "a", "time": time, "action": "acenar"} for time in (0, 0.5)],
            )

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requer FFmpeg")
    def test_repeated_sound_source_is_mixed_at_each_event_time(self):
        track = self.root / "note.wav"
        with wave.open(str(track), "wb") as note:
            note.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            note.writeframes(b"\xd0\x07" * 1600)
        scene = self.load(
            [{"type": "text", "text": "Demo"}],
            [{"frame": 5, "sound": "note.wav"}, {"time": 1, "sound": "note.wav"}],
        )
        output = export_video(scene, self.root / "out.mp4")
        audio = subprocess.check_output([
            "ffmpeg", "-v", "error", "-i", str(output), "-map", "0:a:0",
            "-ac", "1", "-ar", "8000", "-f", "s16le", "-",
        ])

        def level(time):
            start = int(time * 8000) * 2
            return max(abs(int.from_bytes(audio[n:n + 2], "little", signed=True))
                       for n in range(start, start + 200, 2))

        self.assertLess(level(0.10), 100)
        self.assertGreater(level(0.31), 300)
        self.assertLess(level(0.65), 100)
        self.assertGreater(level(1.06), 300)
