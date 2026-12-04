"""Configurable character art, joint hierarchy and reusable animation clips."""
from bisect import bisect_right
from dataclasses import dataclass, field
from math import atan2, cos, degrees, hypot, pi, radians, sin, tau

from . import character_art as art
from . import character_fantasy as fantasy
from .kinematics import planar_angles
from .scene import Layer, SceneError, Track, _asset_path, _color, _image_layer, _json_object, _number, _object, _shape_image, _transform_tracks

ACTION_DURATIONS = {
    "acenar": 1.5, "apontar": 1.35, "guitarra": 0.38, "falar": 1.6, "andar": 1.6, "levantar_escudo": 1.8,
    "maos_rosto": 1.5, "mao_queixo": 1.8, "encolher_ombros": 1.3, "correr": 1.2, "pular": 0.9,
    "olhar_cima": 1.4, "olhar_lado": 1.4,
    "surpreso": 1.6, "assustado": 1.6, "triste": 1.8, "bravo": 1.6, "pensativo": 1.8, "aliviado": 1.6,
}
ACTION_CHANNELS = {
    "acenar": "gesture", "apontar": "gesture", "maos_rosto": "gesture", "mao_queixo": "gesture",
    "encolher_ombros": "gesture", "guitarra": "guitar", "falar": "speech",
    "andar": "walk", "correr": "walk", "pular": "jump", "levantar_escudo": "shield",
    "olhar_cima": "head", "olhar_lado": "head",
    "surpreso": "expression", "assustado": "expression", "triste": "expression",
    "bravo": "expression", "pensativo": "expression", "aliviado": "expression",
}
ANCHORS = {"root", "head", "hand", "left_hand", "right_hand", "guitar"}
STYLE_OPTIONS = {
    "build": ("slim", "regular", "broad"), "face": ("oval", "round", "square"),
    "hair": ("short", "bob", "long", "spiky", "curly", "ponytail", "bun", "bald"), "outfit": ("jacket", "dress", "tee", "plate_armor", "robe", "ranger"),
}
STYLE_DEFAULTS = {"build": "regular", "face": "oval", "hair": "short", "outfit": "jacket"}
BODIES = ("masculine", "feminine", "neutral")
# Character sprites are rasterized at this density so they stay crisp at scale 2+.
SPRITE_DENSITY = 2
ACCESSORIES = ("earrings", "aviators", "guitar", "wizard_hat", "hood", "beard", "long_beard", "elf_ears")
STRINGS = (2, -17)
PICK_REACH = 10
HAND_SLOTS = ("left_hand", "right_hand")
EQUIPMENT = ("sword", "sun_shield", "staff", "bow", "axe")
# Anatomy rules shared by every native rig (front view):
# - ankles sit under the hip joints; a stance never splays the legs into an "A";
# - knees stay on the hip-ankle line: a frontal knee flexes toward the camera, so the
#   leg foreshortens instead of bowing sideways (at most KNEE_TRACK degrees, over the toes);
# - each foot turns slightly outward to its own side, never both to the same side.
# - a held weapon's handle sits inside the fist (guard above, pommel below) and the blade
#   follows the forearm beyond the wrist's range (radial/ulnar deviation, WRIST_RANGE);
# - a shield is strapped to the forearm: its centre rides between elbow and wrist.
HIP_SPREAD = 0.44
KNEE_TRACK = 4.0
WRIST_RANGE = 35.0
SHIELD_STRAP = 0.55
PALETTE = {
    "skin": "#db936d", "hair": "#442a4a", "clothes": "#7955b2", "pants": "#343050",
    "accent": "#ffcb78", "eyes": "#4f3424", "lips": "#b83560", "cloak": "#2f4a3a",
}


def leg_segment(legs):
    """Thigh and shin length: 2 units of slack so a planted foot is always reachable."""
    return (legs - 12) / 2


def frontal_leg(name, side, hip, foot, segment):
    """Front-view leg: the knee stays on the hip-ankle line and only tracks a little over the toes."""
    dx, dy = foot.x - hip.x, foot.y - hip.y
    line = degrees(atan2(-dx, dy))
    compression = max(0.0, 2 * segment - hypot(dx, dy))
    thigh = Pose(hip.x, hip.y, line - side * min(KNEE_TRACK, compression * 0.5))
    knee = thigh.attach(0, segment)
    shin_angle = degrees(atan2(-(foot.x - knee.x), foot.y - knee.y))
    a = radians(shin_angle)
    # The shin ends at the ankle; any extra length overlaps the thigh at the knee (foreshortening).
    shin = Pose(foot.x + segment * sin(a), foot.y - segment * cos(a), shin_angle)
    return {f"{name}_thigh": thigh, f"{name}_shin": shin, f"{name}_foot": Pose(foot.x, foot.y, 0)}


def ease(progress):
    p = max(0.0, min(1.0, progress))
    return p * p * (3 - 2 * p)


@dataclass(frozen=True)
class Pose:
    x: float = 0
    y: float = 0
    angle: float = 0

    def attach(self, x, y, angle=0):
        a = radians(self.angle % 360)
        c, s = cos(a), sin(a)
        return Pose(self.x + x * c - y * s, self.y + x * s + y * c, self.angle + angle)


@dataclass(frozen=True)
class Part:
    joint: str
    layer: Layer
    visibility: str = "always"


@dataclass(frozen=True)
class Action:
    name: str
    time: float
    duration: float
    strength: float = 1
    offset: float = 0
    source_duration: float | None = None


@dataclass(frozen=True)
class Character:
    id: str
    tracks: dict[str, Track]
    space: str
    parts: tuple[Part, ...]
    width: float
    torso: float
    legs: float
    upper: float
    lower: float
    phase: float
    guitar: bool
    actions: dict[str, tuple[Action, ...]] = field(default_factory=dict)
    speech: tuple[Track, ...] = ()
    stance: str = "idle"
    shield_hand: str | None = None

    def _action_at(self, channel, time):
        actions = self.actions.get(channel, ())
        index = bisect_right(actions, time, key=lambda action: action.time)
        if index:
            action = actions[index - 1]
            elapsed = time - action.time
            if elapsed < action.duration:
                return action
        return None

    def _active(self, channel, time):
        action = self._action_at(channel, time)
        if action is not None:
            progress = (time - action.time + action.offset) / (action.source_duration or action.duration)
            return action.name, progress, action.strength
        return "", 0, 1

    def shield_amount(self, time):
        action = self._action_at("shield", time)
        if action is None:
            return 0.0
        progress = (time - action.time + action.offset) / (action.source_duration or action.duration)
        return min(1.0, action.strength) * ease(progress / 0.34) * ease((1 - progress) / 0.25)

    def pose(self, time):
        sway = sin(tau * (time + self.phase) / 2.5)
        torso = Pose(0.9 * sway, -self.legs - 1.9 * sway, -1.5 * sway)
        head_angle = 3 * sin(tau * (time + self.phase) / 3.6)
        blink_time = (time + self.phase) % 3.15 - 1.05
        blink = ease(1 - abs(blink_time) / 0.11)

        name, progress, gesture_strength = self._active("gesture", time)
        guitar, strum, strum_strength = self._active("guitar", time)
        talking, speech_progress, speech_strength = self._active("speech", time)
        gesture = 0
        mouth = max((track.at(time) for track in self.speech), default=0)
        if talking:
            pulse = abs(sin(tau * speech_progress * 3.4))
            mouth = max(mouth, min(1, pulse * speech_strength
                                  * ease(speech_progress / 0.1) * ease((1 - speech_progress) / 0.1)))
        head_angle += 3 * mouth
        shield = self.shield_amount(time)
        side = -1 if self.shield_hand == "left_hand" else 1
        if shield:
            # Weight shifts over the shield-side foot with a slight knee flex; hips stay level.
            torso = Pose(torso.x + side * 4 * shield, torso.y + 5 * shield, torso.angle + side * 2 * shield)
            head_angle -= side * 6 * shield

        seat = self.width + 3
        shoulder_y = -self.torso + 19
        pick_shoulder = -seat - 3 if self.guitar else -seat
        left = (13 + 2 * sway, 13.0)
        right = (-14 + 2 * sway, -12.0)
        if self.stance == "guard":
            left = self._reach(-seat - 9, shoulder_y + self.upper * 1.62, -seat, shoulder_y, bend=-1)
            right = self._reach(seat + 19, shoulder_y + self.upper * 1.60, seat, shoulder_y, bend=1)
        if self.guitar:
            # The picking elbow sits outside the jacket, with the forearm crossing the guitar.
            stroke = sin(tau * strum) * ease((1 - strum) / 0.25) * strum_strength
            left = self._reach(
                STRINGS[0] + 3 * stroke, STRINGS[1] + 6 * stroke,
                pick_shoulder, shoulder_y, bend=-1, hand_reach=PICK_REACH,
            )
            right = self._reach(103, -71, seat, shoulder_y, bend=-1)

        if name:
            blend = ease(progress / 0.25) * ease((1 - progress) / 0.25)
            k = blend * gesture_strength
            if name == "maos_rosto":
                # Wrists beside the jaw, elbows out: the palms rise over the cheeks.
                face_x = 33
                jaw_y = -self.torso - 24
                left = tuple(r + (g - r) * k for r, g in zip(
                    left, self._reach(-face_x, jaw_y, -seat, shoulder_y, bend=1)))
                right = tuple(r + (g - r) * k for r, g in zip(
                    right, self._reach(face_x, jaw_y, seat, shoulder_y, bend=-1)))
                head_angle -= 4 * k
            elif name == "mao_queixo":
                # Elbow low, forearm up: the wrist sits under the chin so the fist props it.
                right = tuple(r + (g - r) * k for r, g in zip(
                    right, self._reach(12, -self.torso + 16, seat, shoulder_y, bend=1)))
                head_angle += 7 * k
            elif name == "encolher_ombros":
                left = tuple(r + (g - r) * blend * gesture_strength for r, g in zip(left, (38, 95)))
                right = tuple(r + (g - r) * blend * gesture_strength for r, g in zip(right, (-38, -95)))
                head_angle += 5 * blend * gesture_strength
            else:
                target = (-76, -82 + 22 * sin(tau * progress * 3.7)) if name == "acenar" else (-91, -5)
                right = tuple(rest + (goal - rest) * blend * gesture_strength for rest, goal in zip(right, target))
                head_angle += 8 * blend * gesture_strength
            gesture = ease((blend * gesture_strength - 0.25) / 0.55) if name in ("acenar", "apontar", "maos_rosto") else 0.0
        if guitar:
            head_angle += 17 * sin(strum * pi) ** 2 * strum_strength
        walk = self._action_at("walk", time)
        if walk and walk.strength and not name and not self.guitar:
            is_run = walk.name == "correr"
            period = 0.48 if is_run else 0.8
            amp = 34 if is_run else 19
            swing = amp * walk.strength * sin(tau * (time - walk.time + walk.offset) / period)
            left = (left[0] + swing, left[1] + (25 * walk.strength if is_run else 0))
            right = (right[0] - swing, right[1] - (25 * walk.strength if is_run else 0))
        head_act = self._action_at("head", time)
        if head_act and head_act.strength:
            hp = max(0.0, min(1.0, (time - head_act.time) / head_act.duration))
            hb = ease(hp / 0.25) * ease((1 - hp) / 0.25) * head_act.strength
            head_angle += (-18 if head_act.name == "olhar_cima" else 14) * hb
        jump = self._action_at("jump", time)
        if jump and jump.strength:
            jp = max(0.0, min(1.0, (time - jump.time) / jump.duration))
            lift = -55 * sin(pi * jp) * jump.strength
            torso = Pose(torso.x, torso.y + lift, torso.angle)
            head_angle += 6 * sin(pi * jp) * jump.strength
            left = (left[0] + 45 * sin(pi * jp), left[1])
            right = (right[0] - 45 * sin(pi * jp), right[1])

        if shield:
            rest = left if side == -1 else right
            arm = Pose(side * seat, shoulder_y, rest[0]).attach(0, self.upper, rest[1]).attach(0, self.lower)
            target_x = side * (seat + 17)
            target_y = shoulder_y + self.upper * 0.42
            raised = self._reach(arm.x + (target_x - arm.x) * shield, arm.y + (target_y - arm.y) * shield,
                                 side * seat, shoulder_y, bend=side)
            if side == -1:
                left = raised
            else:
                right = raised

        joints = {
            "root": Pose(),
            "torso": torso,
            "head": torso.attach(0, -self.torso - 8, head_angle),
            "guitar": torso,
        }
        for side, offset, pair in (("left", pick_shoulder, left), ("right", seat, right)):
            shoulder = torso.attach(offset, shoulder_y, pair[0])
            elbow = shoulder.attach(0, self.upper, pair[1])
            joints[f"{side}_arm"] = shoulder
            joints[f"{side}_forearm"] = elbow
            joints[f"{side}_hand"] = elbow.attach(0, self.lower)
        for slot in HAND_SLOTS:
            hand = joints[slot]
            # The wrist can hold the item upright only within its range; past it the item turns with the forearm.
            wrist = max(-WRIST_RANGE, min(WRIST_RANGE, (hand.angle + 180) % 360 - 180))
            if slot == self.shield_hand:
                strap = joints[slot.replace("hand", "forearm")].attach(0, self.lower * SHIELD_STRAP)
                # Strapped across the forearm, the shield face stays upright and only tilts with the arm.
                joints[f"{slot}_item"] = Pose(strap.x, strap.y, wrist * 0.3)
            else:
                grip = hand.attach(0, 8)
                joints[f"{slot}_item"] = Pose(grip.x, grip.y, hand.angle - wrist)
        joints["mouth"] = joints["head"].attach(0, -11)
        return joints, blink, name, gesture, mouth

    def _reach(self, x, y, shoulder_x, shoulder_y, bend, hand_reach=0):
        dx, dy = x - shoulder_x, y - shoulder_y
        lower = self.lower + hand_reach
        return planar_angles(atan2(-dx, dy), hypot(dx, dy), self.upper, lower, bend, margin=0.01)

    def walking_joints(self, time, action, root, sample_root):
        """Place the supported foot in world space and solve each leg back to the hip."""
        period = 0.8
        source_start = action.time - action.offset
        source_end = source_start + (action.source_duration or action.duration)
        elapsed = time - source_start
        heading = Pose(root["x"], root["y"], root["rotation"])
        half_leg = leg_segment(self.legs)
        feet = {}
        for name, side, phase_offset in (("left", -1, 0), ("right", 1, 0.5)):
            phase = elapsed / period + phase_offset
            step_start = source_start + (int(phase) - phase_offset) * period
            phase %= 1
            targets = []
            for moment in (step_start + period * 0.25, step_start + period * 1.25):
                sample = sample_root(min(source_end, max(source_start, moment)))
                target = Pose(sample["x"], sample["y"], sample["rotation"]).attach(
                    side * self.width * HIP_SPREAD * sample["scale"], -10 * sample["scale"])
                targets.append(target)
            swing = max(0, (phase - 0.5) * 2)
            blend = ease(swing)
            x = targets[0].x + (targets[1].x - targets[0].x) * blend
            y = targets[0].y + (targets[1].y - targets[0].y) * blend
            angle = radians(-heading.angle % 360)
            dx, dy = (x - heading.x) / root["scale"], (y - heading.y) / root["scale"]
            x = cos(angle) * dx - sin(angle) * dy
            y = sin(angle) * dx + cos(angle) * dy - 20 * action.strength * sin(pi * swing)
            feet[name] = [side, x, y, swing]
        # A front-facing body side-steps: the swinging foot is kept a stance apart from the
        # planted one, so the legs never cross and the supporting foot never slides.
        gap = self.width * HIP_SPREAD
        left, right = feet["left"], feet["right"]
        if right[1] - left[1] < gap:
            if left[3] > right[3]:
                left[1] = right[1] - gap
            else:
                right[1] = left[1] + gap
        joints = {}
        for name, (side, x, y, _) in feet.items():
            # The knee flexes toward the camera (foreshortening) instead of bowing sideways.
            hip = Pose(side * self.width * HIP_SPREAD, -self.legs + 4)
            joints.update(frontal_leg(name, side, hip, Pose(x, y), half_leg))
        return joints

    def braced_legs(self, torso):
        """Keep the ankles planted under the hips and foreshorten the legs when the hips drop."""
        segment = leg_segment(self.legs)
        joints = {}
        for name, side in (("left", -1), ("right", 1)):
            hip = torso.attach(side * self.width * HIP_SPREAD, 4)
            foot = Pose(side * self.width * HIP_SPREAD, -10)
            joints.update(frontal_leg(name, side, hip, foot, segment))
        return joints

    def frame(self, time, root=None, *, sample_root=None):
        if root is None:
            root = {name: track.at(time) for name, track in self.tracks.items()}
        joints, blink, name, gesture, mouth = self.pose(time)
        walk = self._action_at("walk", time)
        walking = walk is not None and walk.strength and root["scale"]
        if walking:
            if sample_root is None:
                def sample_root(moment):
                    return {key: track.at(moment) for key, track in self.tracks.items()}
            joints.update(self.walking_joints(time, walk, root, sample_root))
        articulated_legs = walking or bool(self.actions.get("shield"))
        if articulated_legs and not walking:
            joints.update(self.braced_legs(joints["torso"]))
        focus = self.shield_amount(time)
        orientation = Pose(root["x"], root["y"], root["rotation"])

        def transform(joint, is_face=False):
            view = self.style.get("view", "front") if hasattr(self, "style") and isinstance(self.style, dict) else "front"
            dx = (8 if view == "three_quarter" else 14 if view == "profile" else 0) if is_face else 0
            return orientation.attach((joint.x + dx) * root["scale"], joint.y * root["scale"], joint.angle)

        expr_act = self._action_at("expression", time)
        expr_name = expr_act.name if expr_act and expr_act.strength else ""
        expr_strength = expr_act.strength if expr_act else 0.0
        for part in self.parts:
            opacity, scale = root["opacity"], root["scale"]
            if (part.visibility == "walking" and not articulated_legs) or (part.visibility == "standing" and articulated_legs):
                continue
            if part.visibility.startswith("expr:"):
                _, ename, slot = part.visibility.split(":")
                if ename != expr_name:
                    continue
                opacity *= expr_strength * ((1 - blink) if slot == "eyes" else (1 - ease(mouth / 0.25)) if slot == "mouth" else 1.0)
            elif part.visibility == "open":
                opacity *= (1 - blink) * (1 - focus) * (1 - expr_strength)
            elif part.visibility == "focused_eyes":
                opacity *= (1 - blink) * focus
            elif part.visibility == "eyebrows":
                opacity *= (1 - focus) * (1 - expr_strength)
            elif part.visibility == "focused_brows":
                opacity *= focus
            elif part.visibility == "focused_mouth":
                opacity *= focus * (1 - ease(mouth / 0.25))
            elif part.visibility == "closed":
                opacity *= blink
            elif part.visibility == "neutral_hand":
                opacity *= 1 - gesture
            elif part.visibility == "chin_arm":
                opacity *= 1 if name == "mao_queixo" else 0
            elif part.visibility == "hands_on_face":
                opacity *= gesture if name == "maos_rosto" else 0
            elif part.visibility in ("acenar", "apontar"):
                opacity *= gesture if name == part.visibility else 0
            elif part.visibility == "smile":
                opacity *= (1 - focus) * (1 - expr_strength) * (1 - ease(mouth / 0.25))
            elif part.visibility == "speaking":
                opacity *= ease(mouth / 0.25)
                scale *= 0.45 + 0.55 * mouth
            if opacity == 0:
                continue
            where = transform(joints[part.joint], is_face=(part.joint in ("head", "mouth")))
            yield part.layer, {**root, "x": where.x, "y": where.y, "rotation": where.angle,
                               "opacity": opacity, "scale": scale}

    def local_anchor(self, time, name):
        joints, *_ = self.pose(time)
        return {
            "root": joints["root"],
            "head": joints["head"].attach(0, -45),
            "hand": joints["right_hand"].attach(0, 13),
            **{slot: joints[slot].attach(0, 13) for slot in HAND_SLOTS},
            "guitar": joints["guitar"].attach(*STRINGS),
        }[name]

    def anchor(self, time, name):
        state = {key: track.at(time) for key, track in self.tracks.items()}
        anchor = self.local_anchor(time, name)
        where = Pose(state["x"], state["y"], state["rotation"]).attach(
            anchor.x * state["scale"], anchor.y * state["scale"], anchor.angle
        )
        return {**state, "x": where.x, "y": where.y, "rotation": where.angle}


def _choice(data, field, default, options, label):
    value = data.get(field, default)
    if not isinstance(value, str) or value not in options:
        raise SceneError(f"{label}.{field} inválido. Use {', '.join(options)}.")
    return value


def load_character(data, label, duration, *, base=None):
    identifier = data.get("id")
    if not isinstance(identifier, str) or not identifier.strip():
        raise SceneError(f"{label}.id precisa identificar o personagem.")

    if "style_file" in data:
        if "style" in data or base is None:
            raise SceneError(f"{label} deve usar style ou style_file.")
        path = _asset_path(base, data["style_file"], f"{label}.style_file")
        style = _json_object(path, "Preset")
    else:
        style = _object(data.get("style", {}), f"{label}.style")
    style_label = f"{label}.style"
    build, face, hairstyle, outfit = (
        _choice(style, key, STYLE_DEFAULTS[key], options, style_label) for key, options in STYLE_OPTIONS.items()
    )
    height = _number(style.get("height", 1), f"{style_label}.height", 0.75, 1.3)
    accessories = style.get("accessories", [])
    if not isinstance(accessories, list) or any(item not in ACCESSORIES for item in accessories):
        raise SceneError(f"{style_label}.accessories aceita {', '.join(ACCESSORIES)}.")
    if "beard" in accessories or "long_beard" in accessories:
        inferred = "masculine"
    elif outfit == "dress" or "earrings" in accessories or hairstyle in ("long", "bob"):
        inferred = "feminine"
    else:
        inferred = "neutral"
    body = _choice(style, "body", inferred, BODIES, style_label)
    ground_shadow = style.get("ground_shadow", True)
    if type(ground_shadow) is not bool:
        raise SceneError(f"{style_label}.ground_shadow deve ser booleano.")

    stance = _choice(data, "pose", "idle", ("idle", "guard"), label)
    equipment = _object(data.get("equipment", {}), f"{label}.equipment")
    for slot, item in equipment.items():
        if slot not in HAND_SLOTS or item not in EQUIPMENT:
            raise SceneError(f"{label}.equipment aceita left_hand e right_hand com {', '.join(EQUIPMENT)}.")
    if equipment and "guitar" in accessories:
        raise SceneError(f"{label} deve usar equipment ou o acessório guitar.")

    palette_data = _object(style.get("colors", {}), f"{style_label}.colors")
    palette = {}
    for name, default in PALETTE.items():
        # Canonicalize to avoid passing unvalidated colors into generated geometry.
        rgba = _color(palette_data.get(name, default), f"{style_label}.colors.{name}")
        palette[name] = "#" + bytes(rgba).hex()
    skin, hair, clothes, pants, accent, eyes, lips, cloak_color = palette.values()
    if "lips" not in palette_data and body != "feminine":
        lips = art.natural_lips(skin)
    space = _choice(data, "space", "world", ("world", "screen"), label)
    tracks = _transform_tracks(data, label, duration)
    phase = _number(data.get("idle_offset", 0), f"{label}.idle_offset", 0, 60)
    width = {"slim": 32, "regular": 40, "broad": 48}[build]
    torso_length, leg_length = 102 * height, 139 * height
    upper_length, lower_length = 48 * height, 44 * height
    face_width = {"oval": 39, "round": 44, "square": 42}[face]
    face_art, eye_art, closed_art, glasses, smile, speaking = art.head(hairstyle, face, skin, hair, eyes, lips, accessories,
                                                                       body)
    neck = 14 if body == "masculine" else 11 if body == "feminine" else 12
    thickness = 12 + (width - 32) / 8
    upper = art.arm(upper_length, thickness, skin if outfit == "dress" else clothes, accent)
    forearm = art.arm(lower_length, thickness - 2, skin)
    hand = art.hand(skin)
    torso = art.torso(width, torso_length, outfit, clothes, skin, accent, neck)
    if outfit == "plate_armor":
        upper = art.armor_arm(upper_length, thickness, clothes, accent, shoulder=True)
        forearm = art.armor_arm(lower_length, thickness - 2, clothes, accent)
        torso = art.breastplate(width, torso_length, clothes, accent)
    elif outfit == "robe":
        # Long sleeves to the wrist with an accent cuff; the skirt reaches the ankles.
        upper = art.arm(upper_length, thickness, clothes)
        forearm = art.arm(lower_length, thickness - 1, clothes, accent)
        torso = art.torso(width, torso_length, "dress", clothes, skin, accent, neck)[:6] + fantasy.robe_trim(
            width, torso_length, accent)
    elif outfit == "ranger":
        forearm = art.arm(lower_length, thickness - 2, "#6b4a35", accent)
        torso = art.torso(width, torso_length, "tee", clothes, skin, accent, neck)[:6] + fantasy.ranger_trim(
            width, torso_length, accent)
    if "elf_ears" in accessories:
        face_art = fantasy.elf_ears(face_width, skin) + face_art[4:]
    chin = {"oval": 17, "round": 24, "square": 31}[face]
    if "beard" in accessories or "long_beard" in accessories:
        face_art = face_art + fantasy.beard(face_width, hair, chin, long="long_beard" in accessories)
    hair_behind = art.hair_back(hairstyle, face_width, hair)
    headwear = list(glasses)
    if "hood" in accessories:
        hair_behind = fantasy.hood_back(face_width, cloak_color)
        headwear += fantasy.hood_front(face_width, cloak_color, accent)
    if "wizard_hat" in accessories:
        headwear += fantasy.wizard_hat(face_width, clothes, accent)
    grip = art.grip(skin) if equipment else []
    weapons = []
    shields = []
    for slot, item in equipment.items():
        outward = -1 if slot == "left_hand" else 1
        artwork = {
            "sword": lambda: art.sword(accent),
            "sun_shield": lambda: art.sun_shield(clothes, accent),
            # Long enough to rest on the ground from a relaxed hand.
            "staff": lambda: fantasy.staff(leg_length * 0.98, accent),
            "bow": lambda: fantasy.bow(outward),
            "axe": lambda: fantasy.axe(outward, accent),
        }[item]()
        (shields if item == "sun_shield" else weapons).append((f"{slot}_item", artwork, "always"))
    shield_hand = next((slot for slot in HAND_SLOTS if equipment.get(slot) == "sun_shield"), None)
    brows, focused_brows, focused_eyes, focused_mouth = art.shield_expression(face_width, hair, eyes, body)
    specifications = [
        ("root", art.legs(width, leg_length, outfit, pants, skin, accent), "standing"),
        ("head", hair_behind, "always"),
        ("left_arm", upper, "always"),
        ("right_arm", upper, "always"),
        ("torso", torso, "always"),
        # In "mao_queixo" the upper arm crosses the chest, so it is drawn over the torso.
        ("right_arm", upper, "chin_arm"),
        ("guitar", art.guitar() if "guitar" in accessories else [], "always"),
        ("left_forearm", forearm, "always"),
        ("right_forearm", forearm, "always"),
        *weapons,
        ("left_hand", grip if "left_hand" in equipment else
         art.picking_hand(skin, accent) if "guitar" in accessories else hand, "always"),
        ("right_hand", grip if "right_hand" in equipment else hand,
         "always" if "right_hand" in equipment else "neutral_hand"),
        *(("right_hand", art.gesture_hand(skin, gesture), gesture)
          for gesture in ("acenar", "apontar") if "right_hand" not in equipment),
        *shields,
        ("head", face_art, "always"),
        ("head", brows, "eyebrows"),
        ("head", focused_brows if shield_hand else [], "focused_brows"),
        ("head", focused_eyes if shield_hand else [], "focused_eyes"),
        ("head", focused_mouth if shield_hand else [], "focused_mouth"),
        ("head", smile, "smile"),
        ("mouth", speaking, "speaking"),
        ("head", eye_art, "open"),
        ("head", closed_art, "closed"),
        *[("head", shapes, f"expr:{ename}:{slot}")
          for ename, slots in art.extra_expressions(face_width, hair, eyes, body).items()
          for slot, shapes in slots.items()],
        ("head", headwear, "always"),
        # Palms over the cheeks: copies of the hands drawn in front of the face during "maos_rosto".
        *((slot, hand, "hands_on_face") for slot in HAND_SLOTS if slot not in equipment),
    ]
    if outfit == "robe":
        # The skirt hangs from the waist in front of the legs and behind the torso.
        specifications.insert(specifications.index(("torso", torso, "always")),
                              ("torso", fantasy.robe_skirt(width, leg_length, clothes, accent), "always"))
    if outfit == "ranger":
        specifications.insert(0, ("torso", fantasy.cloak(width, torso_length, leg_length, cloak_color), "always"))
    leg_color = skin if outfit == "dress" else pants
    half_leg = leg_segment(leg_length)
    thigh = art.arm(half_leg, 12 + width * 0.11, leg_color)
    shin = art.arm(half_leg, 10 + width * 0.09, leg_color)
    shoes = {side: art.shoe(-1 if side == "left" else 1, accent) for side in ("left", "right")}
    specifications[1:1] = [
        (f"{side}_{joint}", artwork, "walking")
        for side in ("left", "right")
        for joint, artwork in (("thigh", thigh), ("shin", shin), ("foot", shoes[side]))
    ]
    if ground_shadow:
        specifications.insert(0, ("root", art.ground_shadow(width), "always"))
    parts = []
    sprites = {}
    for joint, shapes, visibility in specifications:
        if not shapes:
            continue
        if id(shapes) not in sprites:
            artwork, pivot = art.scaled(*art.sprite_data(shapes), SPRITE_DENSITY)
            sprites[id(shapes)] = _image_layer(_shape_image(artwork, label), space=space, pivot=pivot,
                                               density=SPRITE_DENSITY)
        parts.append(Part(joint, sprites[id(shapes)], visibility))
    return Character(
        identifier, tracks, space, tuple(parts), width, torso_length, leg_length,
        upper_length, lower_length, phase, "guitar" in accessories, stance=stance, shield_hand=shield_hand,
    )
