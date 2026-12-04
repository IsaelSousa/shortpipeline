import json
import shutil
import tempfile
import unittest
import wave
from math import atan2, cos, degrees, hypot, radians, sin
from pathlib import Path

from engine25d import SceneError, load_scene, render_frame
from engine25d.composition import CAMERA, Ref, transform

ROOT = Path(__file__).resolve().parents[1] / "engine25d"


class CompositionTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def load(self, layers, **fields):
        descriptor = {"width": 160, "height": 128, "duration": 2, "layers": layers, **fields}
        path = self.folder / "scene.json"
        path.write_text(json.dumps(descriptor), encoding="utf-8")
        return load_scene(path)

    def test_hierarchy_and_follow_use_named_coordinates(self):
        scene = self.load([
            {"id": "group", "type": "group", "x": 10, "y": 20, "z": 33, "rotation": 90,
             "scale": 2, "opacity": 0.5, "anchors": {"socket": {"x": 4}}},
            {"id": "object", "type": "group", "parent": "group.socket", "x": 6, "y": 4,
             "z": 7, "scale": 0.5, "opacity": 0.4, "anchors": {"tip": {"x": 3}}},
            {"id": "light", "type": "group", "anchors": {"bulb": {"y": -4}},
             "constraints": [{"type": "follow", "source": "bulb", "target": "object.tip",
                              "depth": True, "offset": {"x": 3, "z": 5}}]},
        ], camera={"constraints": [{"type": "follow", "target": "group.socket"}]})
        frame = scene.composition.frame(0, scene.layers)
        obj = frame.states["object"]
        self.assertAlmostEqual(obj["x"], 2)
        self.assertAlmostEqual(obj["y"], 40)
        self.assertEqual(obj["z"], 40)
        self.assertAlmostEqual(obj["scale"], 1)
        self.assertAlmostEqual(obj["opacity"], 0.2)
        bulb = frame.anchor(Ref("light", "bulb"))
        self.assertAlmostEqual(bulb["x"], 2)
        self.assertAlmostEqual(bulb["y"], 46)
        self.assertEqual(bulb["z"], 45)
        self.assertAlmostEqual(frame.states[CAMERA]["x"], 10)
        self.assertAlmostEqual(frame.states[CAMERA]["y"], 28)

    def test_aim_preserves_named_pivot_and_reach_clamps_without_stretching(self):
        scene = self.load([
            {"id": "goal", "type": "group", "x": 90, "y": 90},
            {"id": "arm", "type": "group", "constraints": [
                {"type": "reach", "joint": "joint", "tip": "joint.tip", "target": "goal"}]},
            {"id": "joint", "type": "group", "parent": "arm", "x": 30, "anchors": {"tip": {"x": 40}}},
            {"id": "pointer", "type": "group", "x": 3, "y": 4,
             "anchors": {"base": {"x": -2, "y": 5, "rotation": 12}},
             "constraints": [{"type": "aim", "source": "base", "target": "goal"}]},
        ])
        frame = scene.composition.frame(0, scene.layers)
        tip, joint = frame.anchor(Ref("joint", "tip")), frame.states["joint"]
        self.assertAlmostEqual(hypot(joint["x"], joint["y"]), 30)
        self.assertAlmostEqual(hypot(tip["x"] - joint["x"], tip["y"] - joint["y"]), 40)
        self.assertAlmostEqual(hypot(tip["x"], tip["y"]), 70)
        self.assertAlmostEqual(tip["x"], tip["y"])
        base = frame.anchor(Ref("pointer", "base"))
        self.assertAlmostEqual(base["x"], 1)
        self.assertAlmostEqual(base["y"], 9)
        self.assertAlmostEqual(base["rotation"], degrees(atan2(90 - 9, 90 - 1)))

    def test_clip_role_can_bind_multiple_nodes_and_live_with_persistent_settings(self):
        scene = self.load(
            [{"id": "a", "type": "group", "x": 5}, {"id": "b", "type": "group", "x": -8}],
            clips={"move": {"duration": 1, "tracks": {"origin": {
                "x": {"mode": "add", "keys": [{"time": 0, "value": 0}, {"time": 1, "value": 12}]},
            }}}},
            events=[
                {"time": 0.1, "set": {"target": "a", "opacity": 0.5}},
                {"time": 0.2, "play": [
                    {"clip": "move", "bind": {"origin": "a"}, "speed": 2},
                    {"clip": "move", "bind": {"origin": "b"}, "hold": True},
                ]},
            ],
        )
        active = scene.composition.frame(0.45, scene.layers).states
        self.assertAlmostEqual(active["a"]["x"], 11)
        self.assertAlmostEqual(active["b"]["x"], -5)
        end = scene.composition.frame(1.8, scene.layers).states
        self.assertAlmostEqual(end["a"]["x"], 5)
        self.assertAlmostEqual(end["b"]["x"], 4)
        self.assertEqual(end["a"]["opacity"], 0.5)

    def test_cycle_is_rejected_before_rendering(self):
        with self.assertRaisesRegex(SceneError, "Ciclo na composição"):
            self.load([
                {"id": "a", "type": "group", "parent": "b"},
                {"id": "b", "type": "group", "constraints": [{"type": "follow", "target": "a"}]},
            ])

    def test_rack_focus_blurs_transparent_world_layers_at_each_resolution(self):
        square = {"type": "shapes", "width": 20, "height": 20,
                  "shapes": [{"type": "rectangle", "box": [0, 0, 20, 20], "fill": "#ff0000"}]}
        scene = self.load(
            [{**square, "x": -30}, {**square, "x": 60, "z": 1000}],
            camera={"defocus": 8, "focus_z": [{"time": 0, "value": 0}, {"time": 1, "value": 1000}]},
        )
        for max_side, scale in ((None, 1), (80, 0.5)):
            start = render_frame(scene, 0, max_side=max_side, transparent=True)
            end = render_frame(scene, 1, max_side=max_side, transparent=True)
            near_edge = (int(38 * scale), int(64 * scale))
            far_edge = (int(118 * scale), int(64 * scale))
            self.assertEqual(start.getpixel(near_edge)[3], 0)
            self.assertEqual(end.getpixel(far_edge)[3], 0)
            for image, point in ((start, far_edge), (end, near_edge)):
                red, green, blue, alpha = image.getpixel(point)
                self.assertEqual((red, green, blue), (255, 0, 0))
                self.assertGreater(alpha, 0)
                self.assertLess(alpha, 255)

    def test_camera_frames_an_anchor_with_roll_zoom_and_animated_weight(self):
        scene = self.load(
            [{"id": "actor", "type": "group", "x": 35, "y": 22, "z": 80,
              "anchors": {"eyes": {"y": -20, "z": 20}}}],
            focal_length=250,
            camera={"z": 30, "rotation": 30, "zoom": 2, "constraints": [
                {"type": "frame", "target": "actor.eyes", "screen": [25, -15], "focus": True,
                 "weight": [{"time": 0, "value": 0}, {"time": 1, "value": 1}]},
            ]},
        )
        frame = scene.composition.frame(1, scene.layers)
        camera = frame.states[CAMERA]
        target = frame.anchor(Ref("actor", "eyes"))
        heading = radians(camera["rotation"])
        dx, dy = target["x"] - camera["x"], target["y"] - camera["y"]
        scale = scene.focal_length * camera["zoom"] / (scene.focal_length + target["z"] - camera["z"])
        self.assertAlmostEqual((cos(heading) * dx + sin(heading) * dy) * scale, 25)
        self.assertAlmostEqual((-sin(heading) * dx + cos(heading) * dy) * scale, -15)
        self.assertEqual(camera["z"], 30)
        for time, factor in ((0, 0), (0.5, 0.5), (1, 1)):
            partial = scene.composition.frame(time, scene.layers).states[CAMERA]
            self.assertAlmostEqual(partial["x"], camera["x"] * factor)
            self.assertAlmostEqual(partial["focus_z"], target["z"] * factor)

    def test_depth_fog_preserves_alpha_and_screen_colors(self):
        square = {"type": "shapes", "width": 22, "height": 22,
                  "shapes": [{"type": "rectangle", "box": [0, 0, 22, 22], "fill": "#ff0000"}]}
        scene = self.load(
            [{**square, "x": -40, "opacity": 0.5},
             {**square, "z": 300, "opacity": 0.5},
             {**square, "x": 40, "z": 300, "space": "screen", "opacity": 0.5}],
            fog={"color": "#0000ff", "near": 25, "far": 250, "strength": 0.5},
        )
        image = render_frame(scene, 0, transparent=True)
        self.assertEqual(image.getpixel((40, 64)), (255, 0, 0, 128))
        self.assertEqual(image.getpixel((80, 64)), (128, 0, 128, 128))
        self.assertEqual(image.getpixel((120, 64)), (255, 0, 0, 128))
        self.assertEqual(image.getpixel((20, 20)), (0, 0, 0, 0))

    def test_spotlight_casts_shadow_on_a_surface_and_leaves_hud_alone(self):
        panel = {"type": "shapes", "id": "panel", "width": 140, "height": 100,
                 "shapes": [{"type": "rectangle", "box": [0, 0, 140, 100], "fill": "#ffffff"}]}
        scene = self.load([
            panel,
            {"type": "group", "id": "lamp", "z": -100},
            {"type": "group", "id": "block", "z": -50},
            {**panel, "id": "hud", "space": "screen", "scale": 0.1, "x": 59, "y": 30},
        ], lighting={
            "ambient": 0.1,
            "lights": [{"at": "lamp", "target": "panel", "angle": 30, "intensity": 3}],
            "blockers": [{"at": "block", "radius": 7}],
        })
        image = render_frame(scene, 0, transparent=True)
        self.assertLess(image.getpixel((80, 64))[0], 40)
        self.assertGreater(image.getpixel((107, 64))[0], 220)
        self.assertEqual(image.getpixel((24, 34))[0], 26)
        self.assertEqual(image.getpixel((139, 94)), (255, 255, 255, 255))

    def test_tilt_changes_perspective_width_across_a_plane(self):
        scene = self.load([{"type": "shapes", "width": 100, "height": 100, "tilt": [-55, 0],
                            "shapes": [{"type": "rectangle", "box": [0, 0, 100, 100], "fill": "#fff"}]}],
                          focal_length=160)
        alpha = render_frame(scene, 0, transparent=True).getchannel("A")
        top, bottom = (sum(alpha.getpixel((x, y)) > 127 for x in range(scene.width)) for y in (50, 83))
        self.assertGreater(top, 70)
        self.assertGreater(bottom, top + 15)

    def test_depth_buffer_resolves_intersecting_opaque_and_translucent_planes(self):
        def plane(color, **properties):
            return {"type": "shapes", "width": 120, "height": 112,
                    "shapes": [{"type": "rectangle", "box": [0, 0, 120, 112], "fill": color}],
                    **properties}

        scene = self.load([plane("#0000ff"), plane("#ff0000", z=8, tilt=[46, 0]),
                           plane("#00ff00", z=2, opacity=0.5)], depth_test=True, focal_length=300)
        image = render_frame(scene, 0)
        self.assertEqual(image.getpixel((80, 46)), (255, 0, 0))
        self.assertEqual(image.getpixel((80, 83)), (0, 0, 255))

    def test_intersecting_translucent_planes_switch_order_per_pixel(self):
        def plane(color, **properties):
            return {"type": "shapes", "width": 120, "height": 112, "opacity": 0.5,
                    "shapes": [{"type": "rectangle", "box": [0, 0, 120, 112], "fill": color}],
                    **properties}
        scene = self.load([plane("#0000ff"), plane("#ff0000", tilt=[46, 0])],
                          depth_test=True, focal_length=300)
        image = render_frame(scene, 0)
        self.assertEqual(image.getpixel((80, 46)), (128, 0, 64))
        self.assertEqual(image.getpixel((80, 83)), (64, 0, 128))

    def test_surface_aligns_an_anchor_and_contact_shadow_fades_with_separation(self):
        floor = {"type": "shapes", "id": "floor", "width": 120, "height": 110, "tilt": [-45, 0],
                 "shapes": [{"type": "rectangle", "box": [0, 0, 120, 110], "fill": "#ffffff"}]}
        scene = self.load([floor,
                           {"type": "group", "id": "foot", "z": 20, "anchors": {"sole": {"y": 5}},
                            "constraints": [{"type": "surface", "target": "floor", "source": "sole"}]},
                           {"type": "group", "id": "body", "y": [
                               {"time": 0, "value": 0}, {"time": 1, "value": -70},
                           ]}],
                          contact_shadows=[{"at": "body", "surface": "floor", "height": 40,
                                            "radius": 22, "color": "#000000", "opacity": 1}])
        composed = scene.composition.frame(0, scene.layers)
        self.assertAlmostEqual(composed.anchor(Ref("foot", "sole"))["y"], -20)
        self.assertLess(render_frame(scene, 0).getpixel((80, 64))[0], 45)
        self.assertEqual(render_frame(scene, 1).getpixel((80, 64)), (255, 255, 255))

    def test_layered_rig_instances_keep_independent_motion_and_planted_feet(self):
        scene = load_scene(ROOT / "examples/rigs.json")
        first = scene.composition.frame(0.15, scene.layers)
        later = scene.composition.frame(0.32, scene.layers)
        ref = Ref("vigia-a/canela-e", "sola")
        self.assertAlmostEqual(first.anchor(ref)["x"], later.anchor(ref)["x"])
        self.assertAlmostEqual(first.anchor(ref)["y"], later.anchor(ref)["y"])
        reacted = scene.composition.frame(0.83, scene.layers).states
        self.assertLess(reacted["vigia-a/cabeca"]["rotation"], -10)
        self.assertEqual(reacted["vigia-b/cabeca"]["rotation"], 0)

    def test_polygon_shadow_uses_the_contour_and_scene_transform(self):
        panel = {"type": "shapes", "id": "panel", "width": 150, "height": 110,
                 "shapes": [{"type": "rectangle", "box": [0, 0, 150, 110], "fill": "#ffffff"}]}
        scene = self.load([panel, {"type": "group", "id": "lamp", "z": -100},
                           {"type": "group", "id": "door", "z": -50, "rotation": 90}],
                          lighting={"ambient": 0.1, "lights": [{"at": "lamp", "target": "panel",
                                                                 "angle": 35, "intensity": 3}],
                                    "blockers": [{"at": "door", "points": [[-20, -5], [20, -5], [20, 5], [-20, 5]],
                                                  "softness": 0}]})
        image = render_frame(scene, 0)
        self.assertLess(image.getpixel((80, 92))[0], 40)
        self.assertGreater(image.getpixel((108, 64))[0], 220)

    def test_camera_damping_and_dead_zone_are_deterministic_when_scrubbing(self):
        scene = self.load(
            [{"type": "group", "id": "target", "x": [{"time": 0, "value": 0}, {"time": 2, "value": 200}]}],
            camera={"constraints": [{"type": "frame", "target": "target", "damping": 0.25,
                                     "dead_zone": [15, 0]}]},
        )
        def x(time):
            return scene.composition.frame(time, scene.layers).states[CAMERA]["x"]
        self.assertEqual(x(0.1), 0)
        self.assertGreater(x(1), 40)
        self.assertLess(x(1), 85)
        middle = x(1)
        self.assertGreater(x(1.8), middle)
        self.assertEqual(x(1), middle)

    def test_walking_foot_stays_planted_while_the_character_moves(self):
        scene = self.load(
            [{"type": "character", "id": "luna", "x": [{"time": 0, "value": 0}, {"time": 2, "value": 140}]}],
            events=[{"time": 0, "character": "luna", "action": "andar"}],
        )
        character = scene.layers[0]

        def root(time):
            return scene.composition.frame(time, scene.layers).states["luna"]

        def foot(time):
            state = root(time)
            joint = character.walking_joints(time, character.actions["walk"][0], state, root)["left_foot"]
            return state["x"] + joint.x, state["y"] + joint.y

        for first, second in zip(foot(0.08), foot(0.31)):
            self.assertAlmostEqual(first, second)
        self.assertNotEqual(foot(0.27), foot(0.60))

    def test_camera_clip_and_shake_leave_screen_overlay_unchanged(self):
        background = {"type": "shapes", "width": 160, "height": 128,
                      "shapes": [{"type": "rectangle", "box": [0, 0, 160, 128], "fill": "#a0a0a0"}]}
        overlay = {"type": "shapes", "space": "screen", "width": 12, "height": 12, "x": 65, "y": 50,
                   "shapes": [{"type": "rectangle", "box": [0, 0, 12, 12], "fill": "#ffffff"}]}
        scene = self.load(
            [background, overlay],
            clips={"darken": {"duration": 0.5, "tracks": {"lens": {"vignette": 1}}}},
            events=[
                {"time": 0.25, "play": {"clip": "darken", "bind": {"lens": "@camera"}}},
                {"time": 1.25, "shake": {"duration": 0.25, "strength": 0, "roll": 30}},
            ],
        )
        still = render_frame(scene, 0, transparent=True)
        vignette = render_frame(scene, 0.5, transparent=True)
        shake = render_frame(scene, 1.25, transparent=True)
        for image in (vignette, shake):
            self.assertEqual(image.getpixel((145, 114)), (255, 255, 255, 255))
        self.assertEqual(vignette.getpixel((80, 64)), still.getpixel((80, 64)))
        self.assertLess(vignette.getpixel((3, 3))[0], still.getpixel((3, 3))[0])
        self.assertEqual(vignette.getpixel((3, 3))[3], 255)
        self.assertNotEqual(shake.tobytes(), still.tobytes())
        self.assertEqual(render_frame(scene, 1.5, transparent=True).tobytes(), still.tobytes())

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requer FFmpeg")
    def test_demo_uses_one_gesture_clip_for_two_objects_and_reaches_the_moving_target(self):
        scene = load_scene(ROOT / "examples/composicao.json")
        beat = next(event for event in scene.events if event.attachment)
        self.assertIsNone(beat.character)
        moment = beat.time + 0.085
        for time in (0, moment, 1.2, 2.5, 3.75, 4.6):
            frame = scene.composition.frame(time, scene.layers)
            contact = frame.anchor(Ref("orb", "contact"))
            tip = frame.anchor(Ref("lower", "tip"))
            self.assertAlmostEqual(tip["x"], contact["x"])
            self.assertAlmostEqual(tip["y"], contact["y"])
            focus = frame.anchor(Ref("arena", "focus"))
            self.assertAlmostEqual(frame.states[CAMERA]["x"], focus["x"])
            self.assertAlmostEqual(frame.states[CAMERA]["y"], focus["y"])
            head = frame.anchor(Ref("guia", "head"))
            lamp = transform(head, {"x": 63, "y": -23, "z": 0, "rotation": 0, "scale": 1, "opacity": 1})
            self.assertAlmostEqual(frame.states["foco"]["x"], lamp["x"])
            self.assertAlmostEqual(frame.states["foco"]["y"], lamp["y"])
        frame = scene.composition.frame(moment, scene.layers)
        self.assertAlmostEqual(frame.states["nucleo"]["scale"], 1.27)
        self.assertAlmostEqual(frame.states["foco"]["scale"], 1.27)
        _, spark = beat.spark_frame(moment, {}, frame)
        self.assertAlmostEqual(spark["x"], frame.anchor(beat.attachment)["x"])
        self.assertEqual(render_frame(scene, moment, max_side=160).size, (160, 99))

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requer FFmpeg")
    def test_speech_and_pause_can_set_properties_without_a_character(self):
        source = self.folder / "fala.wav"
        with wave.open(str(source), "wb") as speech:
            speech.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            speech.writeframes(b"\x00\x00" * 800 + b"\xa0\x2a" * 2000 + b"\x00\x00" * 4200)
        scene = self.load(
            [{"id": "light", "type": "group", "opacity": 0.2}],
            audio_analysis=[{"mode": "speech", "src": source.name, "play": False,
                             "on_speech": {"set": {"target": "light", "opacity": 1}},
                             "on_pause": {"set": {"target": "light", "opacity": 0.2}}}],
        )
        self.assertEqual(scene.composition.frame(0.2, scene.layers).states["light"]["opacity"], 1)
        self.assertEqual(scene.composition.frame(0.6, scene.layers).states["light"]["opacity"], 0.2)
