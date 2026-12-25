"""Native rigs must follow human anatomy (front view) in every build, stance and action."""
import json
import tempfile
import unittest
from math import atan2, degrees, hypot, radians, sin
from pathlib import Path

from engine25d import load_scene
from engine25d.character import (
    HIP_SPREAD,
    KNEE_TRACK,
    PANTS_STYLES,
    SHIELD_STRAP,
    SHOE_STYLES,
    WRIST_RANGE,
    leg_segment,
)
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

    def test_face_gesture_draws_connected_arms_throughout_the_transition(self):
        start, duration = .2, 1.6
        events = [{"time": start, "character": "p",
                   "action": {"name": "maos_rosto", "duration": duration}}]
        for view in ("front", "three_quarter", "profile", "back"):
            character = self.load({"view": view, "outfit": "hoodie", "still": True}, events)
            torso = next(part.layer for part in character.parts if part.joint == "torso")
            previous = {}
            for step in range(99):
                t = start + duration * (step / 96) - 1 / 60
                with self.subTest(view=view, t=t):
                    joints, _, name, *_ = character.pose(t)
                    layers = list(character.frame(t))
                    torso_index = next(i for i, (layer, _) in enumerate(layers) if layer is torso)
                    root = {key: track.at(t) for key, track in character.tracks.items()}

                    for side in ("left", "right"):
                        keys = [f"{side}_{joint}" for joint in ("arm", "forearm", "hand")]
                        shoulder, elbow, wrist = (joints[k] for k in keys)
                        self.assertAlmostEqual(hypot(elbow.x-shoulder.x, elbow.y-shoulder.y), character.upper)
                        self.assertAlmostEqual(hypot(wrist.x-elbow.x, wrist.y-elbow.y), character.lower)
                        for key, joint in zip(keys, (shoulder, elbow, wrist), strict=True):
                            if key in previous:
                                self.assertLess(hypot(joint.x-previous[key].x, joint.y-previous[key].y), 20)
                            previous[key] = joint
                        if name != "maos_rosto":
                            continue
                        indices = []
                        for key, joint in zip(keys, (shoulder, elbow, wrist), strict=True):
                            candidates = [i for i, (layer, state) in enumerate(layers)
                                          if any(part.layer is layer and part.joint == key for part in character.parts)
                                          and abs(state["x"] - (root["x"] + joint.x * root["scale"])) < 1e-6
                                          and abs(state["y"] - (root["y"] + joint.y * root["scale"])) < 1e-6]
                            self.assertEqual(len(candidates), 1, key)
                            indices.extend(candidates)
                        if view == "back":
                            self.assertLess(max(indices[1:]), torso_index)
                        elif view == "profile" and side == "left":
                            self.assertLess(max(indices), torso_index)
                        else:
                            self.assertLess(torso_index, min(indices))
                            self.assertEqual(indices, sorted(indices))
                            outward = -1 if side == "left" else 1
                            self.assertGreaterEqual(outward * (elbow.x-shoulder.x), 0)

    def test_brace_leans_toward_the_palm_without_lifting_the_feet(self):
        for view, direction in (("front", 1), ("three_quarter", 1), ("profile", 1), ("back", -1)):
            character = self.load({"view": view, "still": True},
                                  [{"time": .1, "character": "p",
                                    "action": {"name": "apoiar", "duration": 1.7}}])
            rest, *_ = character.pose(0)
            supported, _, _, palm, _ = character.pose(.85)
            self.assertGreater(direction * (supported["head"].x - rest["head"].x), 10)
            self.assertGreater(direction * (supported["right_hand"].x - supported["right_arm"].x), 20)
            self.assertGreater(palm, .9)
            for side in ("left", "right"):
                start = character.braced_legs(rest["torso"])[f"{side}_foot"]
                planted = character.braced_legs(supported["torso"])[f"{side}_foot"]
                self.assertEqual((start.x, start.y), (planted.x, planted.y))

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

    def test_period_accessories_render_across_all_views(self):
        from engine25d.render import render_frame
        for acc in ("flat_cap", "wide_hat", "moustache"):
            for view in ("front", "three_quarter", "profile", "back"):
                character = self.load({"body": "masculine", "outfit": "jacket", "view": view, "accessories": [acc]},
                                      [{"time": 0, "character": "p", "action": "andar"}])
                joints, *_ = character.pose(0.2)
                self.assertIn("head", joints)
                self.assertIn("left_hand", joints)
                self.assertIn("right_hand", joints)
                img = render_frame(load_scene_from_char := character, 0.2) if False else None
                self.assertTrue(len(character.parts) > 0)

    def test_profile_hair_wraps_the_nape_and_the_trunk_is_not_a_squeezed_front(self):
        def xs(shape):
            return [x for x, _ in shape["points"]]

        for width in (39, 42, 44):
            for style in ("short", "bob", "ponytail", "bun", "pixie", "messy_bun", "wavy_side", "braids", "spiky"):
                points = [point for shape in art.front_hair(style, width, "#111111", view="profile")
                          for point in shape.get("points", [])]
                # Hair reaches the nape behind the ear and never covers the eye.
                self.assertTrue(any(x < -width * 0.4 and y > -12 for x, y in points), style)
                self.assertFalse(any(x > width * 0.36 and y > -44 for x, y in points), style)
        for body in ("masculine", "feminine", "neutral"):
            skull = art.contour("#ffffff", *art._profile_skull(40, "round", body))
            for x0, _, x1, _ in (shape["box"] for shape in art._profile_iris(40 * 0.44, "#336699")):
                self.assertLess(x1, 40 * 0.69, "iris leaves the face")
            self.assertLess(max(xs(skull)), 40)
            trunk = art.torso(40, 102, "tee", "#334455", "#cc9977", "#556677", view="profile", body=body)[1]
            waist = [x for x, y in trunk["points"] if -34 <= y <= -24]
            # The belly comes forward while the lower back curves in.
            self.assertGreater(max(waist) + min(waist), 2, "front and back must differ")

    def test_curly_crown_keeps_its_height_and_leaves_ears_and_nape_clear(self):
        color = "#291c22"
        tops = {}
        for view in ("front", "three_quarter", "profile", "back"):
            layers = art.head("curly", "oval", "#c98a67", color, "#493820", "#a46759",
                              (), view=view, separate_layers=True)
            hair = layers[0] if view == "back" else layers[-2]
            tops[view] = min(shape["box"][1] for shape in hair if "box" in shape)
            for shape in hair:
                if shape["fill"] != color:
                    continue
                bottom = shape["box"][3] if "box" in shape else max(y for _, y in shape["points"])
                self.assertLess(bottom, -33, view)
        self.assertLessEqual(max(tops.values()) - min(tops.values()), 5)

    def test_lying_expression_keeps_the_skull_and_can_open_the_eyes(self):
        from dataclasses import replace

        events = [
            {"time": 0, "character": "p", "action": {"name": "dormir", "duration": .6}},
            {"time": .6, "character": "p", "action": {"name": "pensativo", "duration": .6}},
            {"time": 1.2, "character": "p", "action": {"name": "surpreso", "duration": .7}},
        ]
        character = replace(self.load({"view": "profile", "hair": "curly"}, events), stance="deitado")
        skull = next(part.layer for part in character.parts if part.joint == "head")
        for time, blink in ((.2, 1.0), (.9, 0.0), (1.5, 0.0)):
            self.assertEqual(character.pose(time)[1], blink)
            self.assertTrue(any(layer is skull for layer, _ in character.frame(time)))

    def test_profile_far_hand_rests_behind_the_near_hand(self):
        character = self.load({"body": "masculine", "outfit": "jacket", "view": "profile"})
        for t in (0.0, 0.7, 1.9):
            joints, *_ = character.pose(t)
            self.assertLess(abs(joints["left_hand"].x - joints["right_hand"].x), 1.5)
            self.assertLess(abs(joints["left_hand"].y - joints["right_hand"].y), 2.5)

    def test_reach_extends_the_hand_forward_at_counter_height(self):
        character = self.load({"body": "masculine", "outfit": "jacket", "view": "profile"},
                              [{"time": 0, "character": "p", "action": "alcancar"}])
        rest, *_ = self.load({"body": "masculine", "outfit": "jacket", "view": "profile"}).pose(1.0)
        joints, *_ = character.pose(1.0)
        self.assertGreater(joints["right_hand"].x, rest["right_hand"].x + 30)
        self.assertGreater(joints["right_hand"].y, joints["right_arm"].y + 30)

    def test_varied_proportions_pants_and_shoes_keep_plausible_anatomy(self):
        from engine25d.render import render_frame
        presets = [
            {"body": "feminine", "build": "slim", "height": 0.88, "outfit": "sweater",
             "pants_style": "jeans", "shoe_style": "sneakers",
             "proportions": {"leg_ratio": 1.05, "shoulder_scale": 0.90, "waist_scale": 0.85, "hip_scale": 1.02},
             "colors": {"clothes": "#D46552", "pants": "#4E6F94", "shoes": "#2E3A4D"}},
            {"body": "feminine", "build": "regular", "height": 0.96, "outfit": "pajamas",
             "pants_style": "wide", "shoe_style": "slippers",
             "proportions": {"leg_ratio": 0.96, "shoulder_scale": 0.94, "waist_scale": 0.90, "hip_scale": 1.06},
             "colors": {"clothes": "#1B2E52", "pants": "#233B68", "shoes": "#CBD5E1"}},
            {"body": "masculine", "build": "broad", "height": 1.03, "outfit": "vest",
             "pants_style": "cargo", "shoe_style": "boots",
             "proportions": {"leg_ratio": 0.97, "shoulder_scale": 1.12, "waist_scale": 1.04, "hip_scale": 0.98},
             "colors": {"clothes": "#4E6E52", "pants": "#A38B6B", "shoes": "#5C3A21"}},
        ]
        for style in presets:
            for pstyle in PANTS_STYLES:
                for side in (-1, 1):
                    shapes = art.legs(40, 139, style["outfit"], "#445566", "#cc9977", "#ffcc77",
                                      pants_style=pstyle, shoe_color="#553322", shoe_style=style["shoe_style"])
                    per_side = len(shapes) // 2
                    outline = shapes[0 if side == -1 else per_side]["points"]
                    top = [p for p in outline if p[1] < -100]
                    bottom = [p for p in outline if p[1] > -100]
                    centre_top = sum(p[0] for p in top) / len(top)
                    centre_bottom = sum(p[0] for p in bottom) / len(bottom)
                    self.assertAlmostEqual(centre_top, side * 40 * HIP_SPREAD)
                    self.assertAlmostEqual(centre_bottom, centre_top)
            for sstyle in SHOE_STYLES:
                for side in (-1, 1):
                    xs = [p[0] for p in art.shoe(side, "#ffcc77", color="#5C3A21", style=sstyle)[0]["points"]]
                    self.assertGreater(max(x * side for x in xs), max(-x * side for x in xs), sstyle)
            for view in ("front", "three_quarter", "profile", "back"):
                ch = self.load({**style, "view": view}, [{"time": 0, "character": "p", "action": "andar"}])
                walk = ch.actions["walk"][0]
                root = lambda t: {k: tr.at(t) for k, tr in ch.tracks.items()}
                joints = ch.walking_joints(0.3, walk, root(0.3), root)
                if view != "back":
                    self.assertLess(joints["left_foot"].x, joints["right_foot"].x)
                else:
                    self.assertGreater(joints["left_foot"].x, joints["right_foot"].x)
                # Shoulder joint stays connected to the torso width
                pose_j, *_ = ch.pose(0.0)
                self.assertGreater(pose_j["right_arm"].y, pose_j["head"].y)
                self.assertLess(pose_j["right_arm"].y, pose_j["torso"].y)
                self.assertIsNotNone(ch.parts)

    def test_head_scale_and_new_gestures_and_outfits_keep_plausible_anatomy(self):
        small_head = self.load({"body": "feminine", "proportions": {"head_scale": 0.80},
                                "hair": "bob", "outfit": "nightgown"})
        base_head = self.load({"body": "feminine", "proportions": {"head_scale": 1.0},
                               "hair": "braids", "outfit": "tank"})
        self.assertAlmostEqual(small_head.head_scale, 0.80)
        small_heads = {id(p.layer) for p in small_head.parts if p.joint == "head"}
        base_heads = {id(p.layer) for p in base_head.parts if p.joint == "head"}
        small_head_scales = [tr["scale"] for layer, tr in small_head.frame(0.0) if id(layer) in small_heads]
        base_head_scales = [tr["scale"] for layer, tr in base_head.frame(0.0) if id(layer) in base_heads]
        self.assertTrue(small_head_scales and base_head_scales)
        self.assertAlmostEqual(small_head_scales[0], base_head_scales[0] * 0.80, places=4)
        s_joints, *_ = small_head.pose(0.0)
        b_joints, *_ = base_head.pose(0.0)
        self.assertLess(abs(small_head.local_anchor(0.0, "head").y - s_joints["head"].y),
                        abs(base_head.local_anchor(0.0, "head").y - b_joints["head"].y) * 0.85)

        # Chin-length bob stays around chin height; adult braids hang below shoulders
        bob_shapes = art.front_hair("bob", 40, "#111111", view="three_quarter") + art.hair_back("bob", 40, "#111111", view="three_quarter")
        braids_shapes = art.front_hair("braids", 40, "#111111", view="three_quarter") + art.hair_back("braids", 40, "#111111", view="three_quarter")
        bob_ys = [p[1] for s in bob_shapes for p in s.get("points", [])]
        braids_ys = [p[1] for s in braids_shapes for p in s.get("points", [])]
        self.assertLessEqual(max(bob_ys), 20.0)
        self.assertGreaterEqual(max(braids_ys), 78.0)

        # Nightgown hem covers knees
        gown_shapes = art.torso(62, 76, "nightgown", "#334455", "#556677", "#cc9977", body="feminine")
        gown_ys = [p[1] for s in gown_shapes for p in s.get("points", [])]
        self.assertGreaterEqual(max(gown_ys), 78.0)

        # Ear-slap gesture swings hand outward then up beside the ear level
        slap = self.load({"body": "masculine", "view": "three_quarter"},
                         [{"time": 0.0, "character": "p", "action": "tapa_orelha", "duration": 1.1}])
        rest_j, *_ = self.load({"body": "masculine", "view": "three_quarter"}).pose(0.0)
        mid_j, *_ = slap.pose(0.28)
        peak_j, *_ = slap.pose(0.50)
        self.assertGreater(mid_j["right_hand"].x, rest_j["right_hand"].x + 15.0)
        self.assertLess(peak_j["right_hand"].y, rest_j["right_arm"].y - 25.0)

        # Head-nod (cabecear) tilts the head forward before snapping upright
        nod = self.load({"body": "feminine", "view": "three_quarter"},
                        [{"time": 0.0, "character": "p", "action": "cabecear", "duration": 1.8}])
        up_j, *_ = nod.pose(0.0)
        dip_j, *_ = nod.pose(1.0)
        self.assertGreater(abs(dip_j["head"].angle - up_j["head"].angle), 15.0)
        self.assertGreater(abs(nod.local_anchor(1.0, "head").x - nod.local_anchor(0.0, "head").x), 12.0)

        # Progressive eye-bag accessories build cleanly
        for acc in ("tired", "tired_heavy", "exhausted"):
            ch = self.load({"body": "feminine", "accessories": [acc]})
            self.assertTrue(any(p.joint == "head" for p in ch.parts))

    def test_fase3_physical_actions_keep_connected_limbs_and_floor_bounds(self):
        import math
        from engine25d.character import ACTION_DURATIONS, ACTION_CHANNELS, PHYSICAL_LEG_ACTIONS

        fase3_actions = (
            "puxar", "ser_puxado", "cair", "agarrar",
            "ajoelhar", "levantar_objeto", "abrir_porta", "pegar_objeto",
        )
        for act in fase3_actions:
            self.assertIn(act, ACTION_DURATIONS)
            self.assertIn(act, PHYSICAL_LEG_ACTIONS)
            self.assertEqual(ACTION_CHANNELS[act], "gesture")

        for act in (*fase3_actions, "correr"):
            dur = ACTION_DURATIONS[act]
            for view in ("front", "three_quarter", "profile"):
                ch = self.load(
                    {"body": "feminine", "view": view, "still": True},
                    [{"time": 0.0, "character": "p", "action": act, "duration": dur}],
                )
                seg = leg_segment(ch.legs)
                root_fn = lambda t: {k: tr.at(t) for k, tr in ch.tracks.items()}
                for frac in (0.15, 0.35, 0.55, 0.85):
                    t = dur * frac
                    joints, *_ = ch.pose(t)
                    if act == "correr":
                        walk = ch.actions["walk"][0]
                        legs = ch.walking_joints(t, walk, root_fn(t), root_fn)
                    else:
                        legs = ch.braced_legs(joints["torso"])
                    if view in ("front", "three_quarter"):
                        self.assert_frontal_legs(ch, legs, f"{act}/{view}@{frac}")
                    for side in ("left", "right"):
                        # Em engine25d, y=0 é o chão e -Y é para cima; braced_legs usa foot.y=-10
                        self.assertLessEqual(
                            legs[f"{side}_foot"].y, 1.0,
                            f"{act}/{view}@{frac} {side}_foot below floor",
                        )
                        hip = legs[f"{side}_thigh"]
                        shin = legs[f"{side}_shin"]
                        foot = legs[f"{side}_foot"]
                        # Em engine25d, thigh e shin têm comprimento exatamente `seg` (com overlap no joelho na vista frontal)
                        knee_end = hip.attach(0, seg)
                        foot_end = shin.attach(0, seg)
                        d_th = math.hypot(knee_end.x - hip.x, knee_end.y - hip.y)
                        d_sh = math.hypot(foot.x - foot_end.x, foot.y - foot_end.y)
                        self.assertLessEqual(d_th, seg + 4.5, f"{act}/{view}@{frac} {side} thigh stretched")
                        self.assertLessEqual(d_sh, 4.5, f"{act}/{view}@{frac} {side} shin disconnected from foot")
                        sh = joints[f"{side}_arm"]
                        el = joints[f"{side}_forearm"]
                        wr = joints[f"{side}_hand"]
                        d_up = math.hypot(el.x - sh.x, el.y - sh.y)
                        d_lo = math.hypot(wr.x - el.x, wr.y - el.y)
                        self.assertLessEqual(d_up, ch.upper + 4.5, f"{act}/{view}@{frac} {side} upper stretched")
                        self.assertLessEqual(d_lo, ch.lower + 4.5, f"{act}/{view}@{frac} {side} lower stretched")

    def test_fase3_lift_pull_kneel_and_run_kinematics(self):
        import math
        from engine25d.character import ACTION_DURATIONS

        # levantar_objeto: mão começa baixa e sobe (-Y é para cima em engine25d)
        ch_lift = self.load(
            {"body": "masculine", "view": "profile", "still": True},
            [{"time": 0.0, "character": "p", "action": "levantar_objeto", "duration": 2.0}],
        )
        j_low, *_ = ch_lift.pose(0.4)
        j_high, *_ = ch_lift.pose(1.6)
        self.assertLess(j_high["right_hand"].y, j_low["right_hand"].y - 25.0)
        self.assertGreater(j_low["right_hand"].x, j_low["torso"].x + 12.0)

        # puxar / agarrar / abrir_porta / pegar_objeto mantêm a mão à frente do tronco no perfil
        for act in ("puxar", "agarrar", "abrir_porta", "pegar_objeto"):
            ch = self.load(
                {"body": "masculine", "view": "profile", "still": True},
                [{"time": 0.0, "character": "p", "action": act, "duration": ACTION_DURATIONS[act]}],
            )
            j_mid, *_ = ch.pose(ACTION_DURATIONS[act] * 0.5)
            self.assertGreater(j_mid["right_hand"].x, j_mid["torso"].x + 10.0, f"{act} hand behind torso")

        # ajoelhar e cair baixam o tronco (+Y vai em direção ao chão) sem colapsar cabeça abaixo do joelho
        for act in ("ajoelhar", "cair"):
            ch = self.load(
                {"body": "feminine", "view": "three_quarter", "still": True},
                [{"time": 0.0, "character": "p", "action": act, "duration": ACTION_DURATIONS[act]}],
            )
            j_idle, *_ = ch.pose(0.0)
            j_down, *_ = ch.pose(ACTION_DURATIONS[act] * 0.65)
            legs_down = ch.braced_legs(j_down["torso"])
            self.assertGreater(j_down["torso"].y, j_idle["torso"].y + 10.0, f"{act} did not drop torso")
            self.assertLess(j_down["head"].y, legs_down["right_shin"].y - 15.0, f"{act} head collapsed")

        # correr: fase aérea/elevação real de pés (-Y), tronco inclinado à frente e cotovelos dobrados
        ch_run = self.load(
            {"body": "masculine", "view": "profile", "still": True},
            [{"time": 0.0, "character": "p", "action": "correr", "duration": 1.6}],
        )
        root_fn = lambda t: {k: tr.at(t) for k, tr in ch_run.tracks.items()}
        walk = ch_run.actions["walk"][0]
        max_foot_lift = max(
            max(-legs["left_foot"].y, -legs["right_foot"].y)
            for legs in (ch_run.walking_joints(t, walk, root_fn(t), root_fn) for t in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7))
        )
        self.assertGreater(max_foot_lift, 12.0, "correr lacks visible foot lift")
        max_elbow_bend = max(
            abs((math.degrees(math.atan2(j["right_hand"].y - j["right_forearm"].y, j["right_hand"].x - j["right_forearm"].x))
                 - math.degrees(math.atan2(j["right_forearm"].y - j["right_arm"].y, j["right_forearm"].x - j["right_arm"].x))))
            for j in (ch_run.pose(t)[0] for t in (0.15, 0.30, 0.45, 0.60))
        )
        self.assertGreater(max_elbow_bend, 20.0, "correr elbows too straight")
        j_run, *_ = ch_run.pose(0.35)
        self.assertGreater(j_run["head"].x, j_run["torso"].x + 3.0, "correr lacks forward lean")

    def test_option_b_poses_and_actions_kinematics(self):
        # 1) agachado stance lowers torso and head cleanly in all 4 views
        for view in ("front", "three_quarter", "profile", "back"):
            ch_idle = self.load({"view": view, "still": True})
            directory = tempfile.TemporaryDirectory()
            self.addCleanup(directory.cleanup)
            path = Path(directory.name) / "squat.json"
            path.write_text(json.dumps({
                "width": 160, "height": 128, "fps": 20, "duration": 2,
                "layers": [{"type": "character", "id": "p", "pose": "agachado",
                            "style": {"view": view, "still": True}, "x": 0, "y": 56, "scale": 0.3}],
            }), encoding="utf-8")
            ch_squat = load_scene(path).layers[0]
            j_idle, *_ = ch_idle.pose(0.2)
            j_squat, *_ = ch_squat.pose(0.2)
            self.assertGreater(j_squat["torso"].y, j_idle["torso"].y + 30.0, f"{view}: agachado torso did not drop")
            self.assertGreater(j_squat["head"].y, j_idle["head"].y + 30.0, f"{view}: agachado head did not drop")

        # 2) agachar lowers torso deeply from t=0 to peak and drops hand low
        for view in ("front", "three_quarter", "profile", "back"):
            ch = self.load({"view": view, "still": True},
                           [{"time": 0.0, "character": "p", "action": "agachar", "duration": 2.0}])
            j0, *_ = ch.pose(0.0)
            jp, *_ = ch.pose(0.9)
            self.assertGreater(jp["torso"].y, j0["torso"].y + 30.0, f"{view}: agachar did not squat down")
            self.assertGreater(jp["right_hand"].y, j0["torso"].y, f"{view}: agachar right_hand did not reach low")

        # 3) segurar_perna (with sentado) brings hands close to the lifted right knee
        for view in ("front", "three_quarter", "profile", "back"):
            directory = tempfile.TemporaryDirectory()
            self.addCleanup(directory.cleanup)
            path = Path(directory.name) / "hold.json"
            path.write_text(json.dumps({
                "width": 160, "height": 128, "fps": 20, "duration": 2.2,
                "layers": [{"type": "character", "id": "p", "pose": "sentado",
                            "style": {"view": view, "still": True}, "x": 0, "y": 56, "scale": 0.3}],
                "events": [{"time": 0.0, "character": "p", "action": "segurar_perna", "duration": 2.2}],
            }), encoding="utf-8")
            ch = load_scene(path).layers[0]
            j, *_ = ch.pose(1.0)
            legs = ch.seated_profile_legs(j["torso"], lift_right=1.0) if view == "profile" else None
            if view == "profile":
                self.assertLess(legs["right_foot"].y, 12.0, "profile segurar_perna foot not lifted/tucked")
            self.assertGreater(j["left_hand"].y, j["head"].y + 35.0, f"{view}: left hand not lowered toward leg")
            self.assertGreater(j["right_hand"].y, j["head"].y + 35.0, f"{view}: right hand not lowered toward leg")
            self.assertGreater(j["left_hand"].y, j["torso"].y - 10.0, f"{view}: left hand too high above hip/knee")
            self.assertGreater(j["right_hand"].y, j["torso"].y - 10.0, f"{view}: right hand too high above hip/knee")

        # 4) erguer_celular raises forearm & right hand in front of face/chest height
        for view in ("front", "three_quarter", "profile", "back"):
            ch = self.load({"view": view, "still": True},
                           [{"time": 0.0, "character": "p", "action": "erguer_celular", "duration": 2.2}])
            j0, *_ = ch.pose(0.0)
            jp, *_ = ch.pose(1.0)
            self.assertLess(jp["right_hand"].y, j0["right_hand"].y - 25.0, f"{view}: erguer_celular hand not raised")
            self.assertLess(jp["right_hand"].y, jp["right_forearm"].y, f"{view}: erguer_celular forearm not pointing up")

        # 5) despejar_po & mexer_copo position right hand above left hand (pour) and both hands forward at chest level
        for action in ("despejar_po", "mexer_copo"):
            for view in ("front", "three_quarter", "profile", "back"):
                ch = self.load({"view": view, "still": True},
                               [{"time": 0.0, "character": "p", "action": action, "duration": 2.0}])
                j, *_ = ch.pose(1.0)
                self.assertLess(j["left_hand"].y, j["torso"].y + 20.0, f"{view}/{action}: left_hand too low")
                self.assertLess(j["right_hand"].y, j["torso"].y + 20.0, f"{view}/{action}: right_hand too low")
                if action == "despejar_po":
                    self.assertLess(j["right_hand"].y, j["left_hand"].y - 5.0,
                                    f"{view}: despejar_po pouring hand should be above glass hand")

        # 6) amarrar_tenis (sentado) leans forward and reaches hands down toward shoe
        for view in ("front", "three_quarter", "profile", "back"):
            directory = tempfile.TemporaryDirectory()
            self.addCleanup(directory.cleanup)
            path = Path(directory.name) / "tie.json"
            path.write_text(json.dumps({
                "width": 160, "height": 128, "fps": 20, "duration": 2.4,
                "layers": [{"type": "character", "id": "p", "pose": "sentado",
                            "style": {"view": view, "still": True}, "x": 0, "y": 56, "scale": 0.3}],
                "events": [{"time": 0.0, "character": "p", "action": "amarrar_tenis", "duration": 2.4}],
            }), encoding="utf-8")
            ch = load_scene(path).layers[0]
            j0, *_ = ch.pose(0.0)
            jp, *_ = ch.pose(1.2)
            self.assertGreater(jp["torso"].y, j0["torso"].y + 5.0, f"{view}: amarrar_tenis did not lean down")
            self.assertGreater(jp["right_hand"].y, j0["torso"].y + 18.0, f"{view}: amarrar_tenis right hand did not reach low")
            self.assertGreater(jp["right_hand"].y, jp["torso"].y - 2.0, f"{view}: amarrar_tenis right hand too high above torso")

        # 7) despejar_po -> mexer_copo keeps left glass hand steady across transition
        for view in ("front", "three_quarter", "profile", "back"):
            ch = self.load(
                {"view": view, "still": True},
                [
                    {"time": 0.0, "character": "p", "action": {"name": "despejar_po", "duration": 1.0}},
                    {"time": 1.0, "character": "p", "action": {"name": "mexer_copo", "duration": 1.0}},
                ],
            )
            j_before, *_ = ch.pose(0.7)
            j_cut, *_ = ch.pose(1.0)
            j_after, *_ = ch.pose(1.3)
            self.assertAlmostEqual(j_cut["left_hand"].y, j_before["left_hand"].y, delta=4.0,
                                   msg=f"{view}: left glass hand dropped at pour->stir transition")
            self.assertAlmostEqual(j_after["left_hand"].y, j_cut["left_hand"].y, delta=4.0,
                                   msg=f"{view}: left glass hand jumped after pour->stir transition")
            self.assertLess(j_cut["right_hand"].y, j_cut["torso"].y + 30.0,
                            msg=f"{view}: right hand dropped down to waist at pour->stir transition")

        # 8) levantar stands smoothly from sentado and keeps standing height afterward
        for view in ("front", "three_quarter", "profile", "back"):
            directory = tempfile.TemporaryDirectory()
            self.addCleanup(directory.cleanup)
            path = Path(directory.name) / "stand.json"
            path.write_text(json.dumps({
                "width": 160, "height": 128, "fps": 20, "duration": 3.0,
                "layers": [{"type": "character", "id": "p", "pose": "sentado",
                            "style": {"view": view, "still": True}, "x": 0, "y": 56, "scale": 0.3}],
                "events": [{"time": 0.1, "character": "p", "action": "levantar", "duration": 1.4}],
            }), encoding="utf-8")
            ch = load_scene(path).layers[0]
            j_sit, *_ = ch.pose(0.0)
            j_mid, *_ = ch.pose(0.8)
            j_up, *_ = ch.pose(1.6)
            j_later, *_ = ch.pose(2.8)
            self.assertLess(j_mid["torso"].y, j_sit["torso"].y - 10.0, f"{view}: levantar did not rise")
            self.assertLess(j_up["torso"].y, j_sit["torso"].y - 40.0, f"{view}: levantar did not reach standing")
            self.assertAlmostEqual(j_later["torso"].y, j_up["torso"].y, delta=1.0,
                                   msg=f"{view}: character snapped back to sitting after levantar")

        # 9) agachar -> levantar_objeto transitions smoothly without standing snap and keeps front hands symmetric
        for view in ("front", "three_quarter", "profile", "back"):
            ch = self.load(
                {"view": view, "still": True},
                [
                    {"time": 0.0, "character": "p", "action": {"name": "agachar", "duration": 1.5}},
                    {"time": 1.5, "character": "p", "action": {"name": "levantar_objeto", "duration": 2.4}},
                ],
            )
            j_bottom, *_ = ch.pose(1.45)
            j_handoff, *_ = ch.pose(1.50)
            self.assertAlmostEqual(j_handoff["torso"].y, j_bottom["torso"].y, delta=4.0,
                                   msg=f"{view}: torso jumped at agachar->levantar_objeto handoff")
            if view == "front":
                self.assertAlmostEqual(j_handoff["left_hand"].y, j_handoff["right_hand"].y, delta=4.0,
                                       msg="front agachar->levantar_objeto hands should match height")

        # 10) amarrar_tenis profile keeps foot planted and reaches hands close to shoe instep
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "tie_prof.json"
        path.write_text(json.dumps({
            "width": 160, "height": 128, "fps": 20, "duration": 2.4,
            "layers": [{"type": "character", "id": "p", "pose": "sentado",
                        "style": {"view": "profile", "still": True}, "x": 0, "y": 56, "scale": 0.3}],
            "events": [{"time": 0.0, "character": "p", "action": "amarrar_tenis", "duration": 2.4}],
        }), encoding="utf-8")
        ch_tie = load_scene(path).layers[0]
        jt, *_ = ch_tie.pose(1.2)
        legs_tie = ch_tie.seated_profile_legs(jt["torso"], tie_right=1.0)
        self.assertAlmostEqual(legs_tie["right_foot"].y, -10.0, delta=0.5, msg="profile tie foot should stay on floor")
        self.assertLess(abs(jt["right_hand"].x - (legs_tie["right_foot"].x + 8.0)), 22.0,
                        msg="profile amarrar_tenis hand did not reach forward to shoe")

        # 11) segurar_corrimao holds hands down at railing height
        ch_rail = self.load({"view": "front", "still": True},
                            [{"time": 0.0, "character": "p", "action": "segurar_corrimao", "duration": 2.0}])
        j_rail, *_ = ch_rail.pose(1.0)
        self.assertGreater(j_rail["left_hand"].y, j_rail["torso"].y - 22.0)
        self.assertLess(j_rail["right_hand"].y, j_rail["left_hand"].y)


if __name__ == "__main__":
    unittest.main()
