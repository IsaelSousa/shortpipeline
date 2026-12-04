"""Native rigs must follow human anatomy (front view) in every build, stance and action."""
import json
import tempfile
import unittest
from math import atan2, degrees, hypot, radians, sin
from pathlib import Path

from engine25d import load_scene
from engine25d.character import HIP_SPREAD, KNEE_TRACK, SHIELD_STRAP, WRIST_RANGE, leg_segment
from engine25d import character_art as art
from engine25d import character_fantasy as fantasy

BUILDS = ("slim", "regular", "broad")
HEIGHTS = (0.8, 1.0, 1.25)


def knee_offset(hip, knee, ankle):
    """Signed perpendicular distance of the knee from the hip-ankle line (+ = toward +x)."""
    dx, dy = ankle.x - hip.x, ankle.y - hip.y
    return (dy * (knee.x - hip.x) - dx * (knee.y - hip.y)) / hypot(dx, dy)


class AnatomyTest(unittest.TestCase):
    def load(self, style, events=(), equipment=None, x=0):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        layer = {"type": "character", "id": "p", "style": style, "x": x, "y": 56, "scale": 0.3}
        if equipment:
            layer["equipment"] = equipment
        path = Path(directory.name) / "scene.json"
        path.write_text(json.dumps({"width": 160, "height": 128, "fps": 20, "duration": 2,
                                    "layers": [layer], "events": list(events)}), encoding="utf-8")
        return load_scene(path).layers[0]

    def assert_frontal_legs(self, character, joints, label):
        segment = leg_segment(character.legs)
        for name, side in (("left", -1), ("right", 1)):
            thigh, ankle = joints[f"{name}_thigh"], joints[f"{name}_foot"]
            knee = thigh.attach(0, segment)
            # Ankles under the hips: no "A" stance; a weight shift leans the leg at most 5 degrees.
            lean = degrees(atan2(abs(ankle.x - thigh.x), ankle.y - thigh.y))
            self.assertLess(lean, 5, f"{label}: {name} leg splays")
            # The knee never bows sideways; it may only track slightly outward over the toes.
            offset = knee_offset(thigh, knee, ankle)
            self.assertLessEqual(abs(offset), segment * sin(radians(KNEE_TRACK)) + 1e-6, f"{label}: {name} knee bows")
            self.assertGreaterEqual(offset * side, -1e-6, f"{label}: {name} knee collapses inward")
        self.assertLess(joints["left_foot"].x, joints["right_foot"].x, f"{label}: legs cross")

    def test_guard_legs_stay_under_the_hips_for_every_body(self):
        for build in BUILDS:
            for height in HEIGHTS:
                for slot in ("left_hand", "right_hand"):
                    character = self.load({"build": build, "height": height, "outfit": "plate_armor"},
                                          [{"time": 0.1, "character": "p", "action": "levantar_escudo"}],
                                          {slot: "sun_shield"})
                    for t in (0.1, 0.5, 1.0, 1.6):
                        joints, *_ = character.pose(t)
                        legs = character.braced_legs(joints["torso"])
                        self.assert_frontal_legs(character, legs, f"{build}/{height}/{slot}@{t}")

    def test_walking_is_a_side_step_that_never_crosses_the_legs(self):
        for direction in (1, -1):
            character = self.load({}, [{"time": 0, "character": "p", "action": "andar"}],
                                  x=[{"time": 0, "value": 0}, {"time": 2, "value": 140 * direction}])
            walk = character.actions["walk"][0]

            def root(t):
                return {name: track.at(t) for name, track in character.tracks.items()}
            for step in range(40):
                t = step * 0.05
                joints = character.walking_joints(t, walk, root(t), root)
                gap = joints["right_foot"].x - joints["left_foot"].x
                self.assertGreaterEqual(gap, character.width * HIP_SPREAD - 1e-6, f"feet cross @{t}")
                legs = {k: v for k, v in joints.items()}
                segment = leg_segment(character.legs)
                for name, side in (("left", -1), ("right", 1)):
                    thigh, ankle = legs[f"{name}_thigh"], legs[f"{name}_foot"]
                    offset = knee_offset(thigh, thigh.attach(0, segment), ankle)
                    self.assertLessEqual(abs(offset), segment * sin(radians(KNEE_TRACK)) + 1e-6)

    def test_weapons_sit_in_the_fist_and_respect_the_wrist(self):
        for pose in ("idle", "guard"):
            character = self.load({"outfit": "plate_armor"},
                                  [{"time": 0.1, "character": "p", "action": "levantar_escudo"},
                                   {"time": 0.3, "character": "p", "action": "apontar"}],
                                  {"left_hand": "sun_shield", "right_hand": "sword"})
            character = __import__("dataclasses").replace(character, stance=pose)
            for step in range(20):
                t = step * 0.1
                joints, *_ = character.pose(t)
                hand, sword = joints["right_hand"], joints["right_hand_item"]
                grip = hand.attach(0, 8)
                self.assertAlmostEqual((sword.x, sword.y), (grip.x, grip.y))
                deviation = (sword.angle - hand.angle + 180) % 360 - 180
                self.assertLessEqual(abs(deviation), WRIST_RANGE + 1e-6, f"{pose}@{t}: wrist bent past its range")
                # The shield rides on the forearm, between elbow and wrist, not at the fingertips.
                elbow, wrist = joints["left_forearm"], joints["left_hand"]
                shield = joints["left_hand_item"]
                strap = elbow.attach(0, character.lower * SHIELD_STRAP)
                self.assertAlmostEqual((shield.x, shield.y), (strap.x, strap.y))
                self.assertLess(hypot(shield.x - elbow.x, shield.y - elbow.y), hypot(wrist.x - elbow.x, wrist.y - elbow.y))

    def test_fantasy_equipment_sits_in_the_fist_for_every_hand(self):
        for item in ("staff", "bow", "axe"):
            for slot in ("left_hand", "right_hand"):
                character = self.load({"outfit": "robe", "accessories": ["wizard_hat", "long_beard"]},
                                      equipment={slot: item})
                for step in range(10):
                    joints, *_ = character.pose(step * 0.2)
                    hand, held = joints[slot], joints[f"{slot}_item"]
                    grip = hand.attach(0, 8)
                    self.assertAlmostEqual((held.x, held.y), (grip.x, grip.y), msg=f"{item}/{slot}")
                    deviation = (held.angle - hand.angle + 180) % 360 - 180
                    self.assertLessEqual(abs(deviation), WRIST_RANGE + 1e-6, f"{item}/{slot}")

    def test_bow_string_faces_the_archer_and_staff_reaches_the_ground(self):
        for side in (-1, 1):
            shapes = fantasy.bow(side)
            string_x = shapes[0]["points"][0][0]
            limb_x = max((x * side for x, _ in shapes[1]["points"]))
            self.assertLess(string_x * side, -15, "string must sit a hand's width toward the body")
            self.assertGreater(limb_x, 0, "limbs bow away from the body")
        character = self.load({"outfit": "robe"}, equipment={"right_hand": "staff"})
        joints, *_ = character.pose(0)
        bottom = max(y for shape in fantasy.staff(character.legs * 0.98, "#7fe3ff")
                     for _, y in shape.get("points", []))
        self.assertAlmostEqual(joints["right_hand_item"].y + bottom, 0, delta=character.legs * 0.12)

    def test_sword_handle_is_the_origin_with_guard_above_and_pommel_below(self):
        shapes = art.sword("#ffcc77")
        guard = shapes[3]["points"]
        self.assertLess(max(y for _, y in guard if abs(_) > 10), 0, "crossguard must sit above the fist")
        self.assertGreater(shapes[-1]["box"][3], 6, "pommel must sit below the fist")

    def test_standing_art_has_vertical_legs_and_mirrored_feet(self):
        for build, width in (("slim", 32), ("broad", 48)):
            shapes = art.legs(width, 139, "jacket", "#333333", "#cc9977", "#ffcc77")
            per_side = len(shapes) // 2
            for side, group in ((-1, shapes[:per_side]), (1, shapes[per_side:])):
                outline = group[0]["points"]
                top = [p for p in outline if p[1] < -100]
                bottom = [p for p in outline if p[1] > -100]
                centre_top = sum(p[0] for p in top) / len(top)
                centre_bottom = sum(p[0] for p in bottom) / len(bottom)
                self.assertAlmostEqual(centre_top, side * width * HIP_SPREAD, msg=build)
                self.assertAlmostEqual(centre_bottom, centre_top, msg=f"{build}: leg not vertical")
            for side in (-1, 1):
                xs = [p[0] for p in art.shoe(side, "#ffcc77")[0]["points"]]
                # The toe turns outward: the shoe extends further to its own side.
                self.assertGreater(max(x * side for x in xs), max(-x * side for x in xs))


if __name__ == "__main__":
    unittest.main()
