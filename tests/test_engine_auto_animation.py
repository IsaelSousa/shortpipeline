import json
import shutil
import struct
import tempfile
import unittest
import wave
from math import hypot, sin, tau
from pathlib import Path

from engine25d import load_scene
from engine25d.character_editor import save_preset
from engine25d.preview_import import add_audio_source

ROOT = Path(__file__).resolve().parents[1] / "engine25d"


class AutomaticAnimationTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "Requer FFmpeg")
    def test_riff_triggers_all_seven_guitar_attacks_without_manual_events(self):
        scene = load_scene(ROOT / "examples/ritmo-automatico.json")
        attacks = [event for event in scene.events if event.action is not None]
        self.assertEqual([round(event.time * scene.fps) for event in attacks], [16, 33, 51, 69, 92, 114, 133])
        for attack in attacks:
            self.assertEqual(attack.action.name, "guitarra")
            self.assertIsNotNone(attack.spark)
            self.assertIsNotNone(attack.shake)
        self.assertEqual(sum(event.sound is not None for event in scene.events), 1)

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requer FFmpeg")
    def test_speech_from_audio_opens_mouth_during_a_gesture_and_gates_pauses(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            rate = 8000
            with wave.open(str(folder / "speech-rhythm.wav"), "wb") as voice:
                voice.setparams((1, 2, rate, 0, "NONE", "not compressed"))
                frames = [
                    round(9000 * sin(tau * 170 * index / rate))
                    if 0.15 <= index / rate < 0.38 or 0.75 <= index / rate < 0.90 else 0
                    for index in range(rate)
                ]
                voice.writeframes(struct.pack(f"<{len(frames)}h", *frames))
            preset = folder / "presets" / "alex.json"
            save_preset(preset, {"build": "broad", "hair": "spiky", "colors": {"clothes": "#8c49ce"}})
            path = folder / "scene.json"
            path.write_text(json.dumps({
                "width": 320, "height": 300, "duration": 1.6, "fps": 30,
                "layers": [{"id": "alex", "type": "character", "style_file": "presets/alex.json"}],
                "events": [{"time": 0, "character": "alex", "action": "apontar"}],
                "audio_analysis": [{"mode": "speech", "src": "speech-rhythm.wav", "character": "alex", "play": False}],
            }), encoding="utf-8")
            scene = load_scene(path)
            character = scene.layers[0]
            _, _, gesture, amount, mouth = character.pose(0.28)
            self.assertEqual(gesture, "apontar")
            self.assertGreater(amount, 0.8)
            self.assertGreater(mouth, 0.8)
            self.assertEqual(character.pose(0.56)[-1], 0)
            self.assertEqual(character.pose(1.29)[-1], 0)
            self.assertEqual(character.width, 48)
            self.assertEqual(sum(event.label.startswith("Fala") for event in scene.events), 2)
            self.assertEqual(sum(event.label.startswith("Pausa") for event in scene.events), 2)

    def test_manual_speech_guitar_and_right_arm_can_overlap(self):
        from engine25d.character import Action, load_character
        from dataclasses import replace

        character = load_character({"id": "nico", "style": {"accessories": ["guitar"]}}, "nico", 2)
        playing = replace(character, actions={
            "gesture": (Action("acenar", 0, 1.1),),
            "guitar": (Action("guitarra", 0.3, 0.4),),
            "speech": (Action("falar", 0, 1.1),),
        })
        idle_joints = character.pose(0.39)[0]
        joints, _, gesture, amount, mouth = playing.pose(0.39)
        self.assertGreater(mouth, 0.5)
        self.assertGreater(amount, 0.8)
        self.assertEqual(gesture, "acenar")
        self.assertNotEqual(joints["left_hand"], idle_joints["left_hand"])
        self.assertNotEqual(joints["right_hand"], idle_joints["right_hand"])

    def test_strum_keeps_the_elbow_at_the_flank_and_pick_on_the_strings(self):
        from dataclasses import replace

        from engine25d.character import PICK_REACH, STRINGS, Action, load_character

        character = load_character({
            "id": "nico", "style": {"build": "broad", "height": 1.04, "accessories": ["guitar"]},
        }, "nico", 2)
        character = replace(character, actions={"guitar": (Action("guitarra", 0.5, 0.4),)})
        for time in (0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
            joints = character.pose(time)[0]
            shoulder, elbow = joints["left_arm"], joints["left_forearm"]
            wrist = joints["left_hand"]
            self.assertLess(elbow.x, joints["torso"].x - character.width * 0.85)
            self.assertAlmostEqual(hypot(elbow.x - shoulder.x, elbow.y - shoulder.y), character.upper)
            self.assertAlmostEqual(hypot(wrist.x - elbow.x, wrist.y - elbow.y), character.lower)
            pick = wrist.attach(0, PICK_REACH)
            contact = joints["guitar"].attach(*STRINGS)
            distance = hypot(pick.x - contact.x, pick.y - contact.y)
            self.assertLess(distance, 7)
            if time == 0.5:
                self.assertAlmostEqual(distance, 0)

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requer FFmpeg")
    def test_import_saves_valid_source_and_leaves_scene_untouched_on_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scene.json"
            path.write_text(json.dumps({
                "duration": 5, "layers": [
                    {"type": "character", "id": "nico", "style": {"accessories": ["guitar"]}}
                ]
            }))
            source = ROOT / "examples/assets/riff-demo.flac"
            imported = add_audio_source(path, source, "nico", "beats", 0, guitar=True)
            self.assertEqual(len(imported.layers[0].actions["guitar"]), 7)
            self.assertEqual(len(load_scene(path).layers[0].actions["guitar"]), 7)
            original = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "Ações sobrepostas"):
                add_audio_source(path, source, "nico", "beats", 0, guitar=True)
            self.assertEqual(path.read_bytes(), original)
