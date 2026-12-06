"""Configurable character art, joint hierarchy and reusable animation clips."""
from bisect import bisect_right
from dataclasses import dataclass, field
from math import atan2, cos, degrees, floor, hypot, pi, radians, sin, tau

from . import character_art as art
from . import character_fantasy as fantasy
from .kinematics import planar_angles
from .scene import Layer, SceneError, Track, _asset_path, _color, _image_layer, _json_object, _number, _object, _shape_image, _track, _transform_tracks

ACTION_DURATIONS = {
    "acenar": 1.5, "apontar": 1.35, "guitarra": 0.38, "falar": 1.6, "andar": 1.6, "levantar_escudo": 1.8,
    "maos_rosto": 1.5, "mao_queixo": 1.8, "encolher_ombros": 1.3, "correr": 1.2, "pular": 0.9,
    "olhar_cima": 1.4, "olhar_lado": 1.4, "suando": 3.0,
    "surpreso": 1.6, "assustado": 1.6, "triste": 1.8, "bravo": 1.6, "pensativo": 1.8, "aliviado": 1.6,
}
ACTION_CHANNELS = {
    "acenar": "gesture", "apontar": "gesture", "maos_rosto": "gesture", "mao_queixo": "gesture",
    "encolher_ombros": "gesture", "guitarra": "guitar", "falar": "speech",
    "andar": "walk", "correr": "walk", "pular": "jump", "levantar_escudo": "shield",
    "olhar_cima": "head", "olhar_lado": "head", "suando": "sweat",
    "surpreso": "expression", "assustado": "expression", "triste": "expression",
    "bravo": "expression", "pensativo": "expression", "aliviado": "expression",
}
ANCHORS = {"root", "head", "hand", "left_hand", "right_hand", "guitar"}
STYLE_OPTIONS = {
    "build": ("slim", "regular", "broad"), "face": ("oval", "round", "square"),
    "hair": ("short", "bob", "long", "spiky", "curly", "ponytail", "bun", "bald", "clown_tufts"),
    "outfit": ("jacket", "dress", "tee", "plate_armor", "robe", "ranger", "clown", "pajamas"),
}
STYLE_DEFAULTS = {"build": "regular", "face": "oval", "hair": "short", "outfit": "jacket"}
BODIES = ("masculine", "feminine", "neutral")
VIEWS = ("front", "three_quarter", "profile", "back")
# Character sprites are rasterized at this density so they stay crisp at scale 2+.
SPRITE_DENSITY = 2
ACCESSORIES = (
    "earrings", "aviators", "guitar", "wizard_hat", "hood", "beard", "long_beard", "elf_ears", "clown_makeup",
)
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
    view: str = "front"
    gaze_tracks: dict[str, Track] = field(default_factory=dict)
    secondary_motion: bool = True
    still: bool = False
    face_width: float = 40.0

    def _mouth_at(self, time):
        talking, speech_progress, speech_strength = self._active("speech", time)
        mouth = max((track.at(time) for track in self.speech), default=0)
        if talking:
            pulse = abs(sin(tau * speech_progress * 3.4))
            mouth = max(mouth, min(1, pulse * speech_strength
                                  * ease(speech_progress / 0.1) * ease((1 - speech_progress) / 0.1)))
        return mouth

    def _driver_poses_at(self, time, sample_root=None):
        """Fast torso and head world poses at `time` (skips arm/leg IK) for deterministic secondary motion."""
        root = sample_root(time) if sample_root is not None else {k: tr.at(time) for k, tr in self.tracks.items()}
        sway = 0.0 if self.still else sin(tau * (time + self.phase) / 2.5)
        if self.stance == "deitado":
            scale_h = self.legs / 139.0
            torso = Pose(42.0 * scale_h, -22.0 - 0.8 * sway, -85.0)
            head_angle = 10.0 + (0.0 if self.still else 1.5 * sway)
        elif self.stance == "sentado":
            torso = Pose(0.5 * sway, -self.legs * 0.58 - 0.8 * sway, -0.8 * sway)
            head_angle = 0.0 if self.still else 2.0 * sin(tau * (time + self.phase) / 3.6)
        else:
            torso = Pose(0.9 * sway, -self.legs - 1.9 * sway, -1.5 * sway)
            head_angle = 0.0 if self.still else 3 * sin(tau * (time + self.phase) / 3.6)
        mouth = self._mouth_at(time)
        head_angle += 3 * mouth
        shield = self.shield_amount(time)
        side = -1 if self.shield_hand == "left_hand" else 1
        if self.view == "back":
            side = -side
        if shield:
            torso = Pose(torso.x + side * 4 * shield, torso.y + 5 * shield, torso.angle + side * 2 * shield)
            head_angle -= side * 6 * shield
        name, progress, gesture_strength = self._active("gesture", time)
        guitar, strum, strum_strength = self._active("guitar", time)
        if name:
            blend = ease(progress / 0.25) * ease((1 - progress) / 0.25)
            k = blend * gesture_strength
            if name == "maos_rosto":
                head_angle += 4 * k if self.view == "back" else -4 * k
            elif name == "mao_queixo":
                head_angle += (-7 if self.view == "back" else -5 if self.view == "profile" else 7) * k
            elif name == "encolher_ombros":
                head_angle += (-5 if self.view == "back" else 5) * blend * gesture_strength
            else:
                head_angle += (-6 if self.view == "profile" else -8 if self.view == "back" else 8) * blend * gesture_strength
        if guitar:
            head_angle += 17 * sin(strum * pi) ** 2 * strum_strength
        walk = self._action_at("walk", time)
        if walk and walk.strength:
            torso = Pose(torso.x, torso.y + self._walk_hip_bob(time, walk), torso.angle)
        head_act = self._action_at("head", time)
        if head_act and head_act.strength:
            hp = max(0.0, min(1.0, (time - head_act.time) / head_act.duration))
            hb = ease(hp / 0.25) * ease((1 - hp) / 0.25) * head_act.strength
            head_angle += (-18 if head_act.name == "olhar_cima" else 14) * hb
        jump = self._action_at("jump", time)
        if jump and jump.strength:
            jp = max(0.0, min(1.0, (time - jump.time) / jump.duration))
            torso = Pose(torso.x, torso.y - 55 * sin(pi * jp) * jump.strength, torso.angle)
            head_angle += 6 * sin(pi * jp) * jump.strength
        if "head_angle" in self.gaze_tracks:
            head_angle += self.gaze_tracks["head_angle"].at(time)
        mx = self.gaze_tracks["motion_x"].at(time) if "motion_x" in self.gaze_tracks else 0.0
        my = self.gaze_tracks["motion_y"].at(time) if "motion_y" in self.gaze_tracks else 0.0
        scale = root["scale"]
        orientation = Pose(root["x"] + mx * scale, root["y"] + my * scale, root["rotation"])
        head = torso.attach(0, -self.torso - 8, head_angle)
        return (
            orientation.attach(torso.x * scale, torso.y * scale, torso.angle),
            orientation.attach(head.x * scale, head.y * scale, head.angle),
            scale,
        )

    def _secondary_pose(self, time, base_joint, joint_role, sample_root=None):
        """Deterministic spring-damper follow-through for hair, hood, cloak, and ponytail."""
        if not self.secondary_motion or time <= 0.0:
            return base_joint
        params = {
            "cloak": ("torso", 95.0, 10.5, 9.0, 0.65, 12.0, 1.6, 0.8),
            "hair_back": ("head", 130.0, 12.0, 7.0, 0.55, 11.0, 1.4, 0.85),
            "hood_back": ("head", 150.0, 14.0, 4.5, 0.45, 7.0, 0.9, 0.70),
            "hood_front": ("head", 170.0, 16.0, 2.0, 0.30, 3.5, 0.45, 0.45),
            "hair_front": ("head", 185.0, 17.5, 1.2, 0.25, 2.0, 0.25, 0.35),
        }
        driver_kind, k, c, max_off, off_gain, max_rot, pend_gain, rot_gain = params[joint_role]
        driver_idx = 0 if driver_kind == "torso" else 1

        t_start = 0.0 if time <= 2.0 else max(0.0, floor((time - 2.0) * 60.0) / 60.0)
        start_state = self._driver_poses_at(t_start, sample_root)
        p0 = start_state[driver_idx]
        sx, sy, sa = p0.x, p0.y, p0.angle
        vx = vy = va = 0.0

        dt_fixed = 1.0 / 60.0
        cur_t = t_start
        while cur_t < time - 1e-9:
            step = min(dt_fixed, time - cur_t)
            cur_t += step
            state = self._driver_poses_at(cur_t, sample_root)
            tgt = state[driver_idx]
            ax = k * (tgt.x - sx) - c * vx
            ay = k * (tgt.y - sy) - c * vy
            aa = k * (tgt.angle - sa) - c * va
            vx += ax * step
            vy += ay * step
            va += aa * step
            sx += vx * step
            sy += vy * step
            sa += va * step

        end_state = self._driver_poses_at(time, sample_root)
        target_w = end_state[driver_idx]
        scale = end_state[2]
        wx_lag = sx - target_w.x
        wy_lag = sy - target_w.y
        ang = radians(-target_w.angle)
        inv_s = 1.0 / max(1e-4, scale)
        lx = max(-max_off, min(max_off, (cos(ang) * wx_lag - sin(ang) * wy_lag) * inv_s))
        ly = max(-max_off, min(max_off, (sin(ang) * wx_lag + cos(ang) * wy_lag) * inv_s))
        ang_lag = sa - target_w.angle
        rot_offset = max(-max_rot, min(max_rot, ang_lag * rot_gain - pend_gain * lx))
        return base_joint.attach(lx * off_gain, ly * off_gain, rot_offset)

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
        sway = 0.0 if self.still else sin(tau * (time + self.phase) / 2.5)
        scale_h = self.legs / 139.0
        if self.stance == "deitado":
            torso = Pose(42.0 * scale_h, -22.0 - 0.8 * sway, -85.0)
            head_angle = 10.0 + (0.0 if self.still else 1.5 * sway)
            expr_act = self._action_at("expression", time)
            awake = expr_act is not None and expr_act.name in ("surpreso", "assustado") and expr_act.strength > 0
            blink = 0.0 if awake else 1.0
        elif self.stance == "sentado":
            torso = Pose(0.5 * sway, -self.legs * 0.58 - 0.8 * sway, -0.8 * sway)
            head_angle = 0.0 if self.still else 2.0 * sin(tau * (time + self.phase) / 3.6)
            blink_time = (time + self.phase) % 3.15 - 1.05
            blink = 0.0 if self.still else ease(1 - abs(blink_time) / 0.11)
        else:
            torso = Pose(0.9 * sway, -self.legs - 1.9 * sway, -1.5 * sway)
            head_angle = 0.0 if self.still else 3 * sin(tau * (time + self.phase) / 3.6)
            blink_time = (time + self.phase) % 3.15 - 1.05
            blink = 0.0 if self.still else ease(1 - abs(blink_time) / 0.11)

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
        if "head_angle" in self.gaze_tracks:
            head_angle += self.gaze_tracks["head_angle"].at(time)
        shield = self.shield_amount(time)
        side = -1 if self.shield_hand == "left_hand" else 1
        if self.view == "back":
            side = -side
        if shield:
            # Weight shifts over the shield-side foot with a slight knee flex; hips stay level.
            torso = Pose(torso.x + side * 4 * shield, torso.y + 5 * shield, torso.angle + side * 2 * shield)
            head_angle -= side * 6 * shield

        seat = self.width + 3
        if self.view == "profile":
            seat = self.width * 0.14
            pick_shoulder = -self.width * 0.12 if self.guitar else -self.width * 0.10
            left = (4 + 2 * sway, -12.0)
            right = (-5 - 2 * sway, -14.0)
        elif self.view == "three_quarter":
            seat = self.width * 0.86 + 2
            pick_shoulder = -seat - 2 if self.guitar else -seat * 0.88
            left = (10 + 2 * sway, 10.0)
            right = (-11 + 2 * sway, -12.0)
        elif self.view == "back":
            pick_shoulder = seat + 3 if self.guitar else seat
            left = (-14 - 2 * sway, -12.0)
            right = (13 - 2 * sway, 13.0)
        else:
            pick_shoulder = -seat - 3 if self.guitar else -seat
            left = (13 + 2 * sway, 13.0)
            right = (-14 + 2 * sway, -12.0)
        left_sx = pick_shoulder
        right_sx = -seat if self.view == "back" else seat
        shoulder_y = -self.torso + 19
        if self.stance == "guard":
            if self.view == "profile":
                left = self._reach(26, shoulder_y + self.upper * 1.25, left_sx, shoulder_y, bend=-1)
                right = self._reach(30, shoulder_y + self.upper * 1.35, right_sx, shoulder_y, bend=-1)
            elif self.view == "back":
                left = self._reach(seat + 9, shoulder_y + self.upper * 1.62, left_sx, shoulder_y, bend=1)
                right = self._reach(-seat - 19, shoulder_y + self.upper * 1.60, right_sx, shoulder_y, bend=-1)
            else:
                left = self._reach(-seat - 9, shoulder_y + self.upper * 1.62, left_sx, shoulder_y, bend=-1)
                right = self._reach(seat + 19, shoulder_y + self.upper * 1.60, right_sx, shoulder_y, bend=1)
        elif self.stance == "sentado":
            if self.view == "profile":
                left = self._reach(32, -8, left_sx, shoulder_y, bend=-1)
                right = self._reach(38, -6, right_sx, shoulder_y, bend=-1)
            elif self.view == "back":
                left = self._reach(seat * 0.72, shoulder_y + self.upper * 1.12, left_sx, shoulder_y, bend=1)
                right = self._reach(-seat * 0.72, shoulder_y + self.upper * 1.12, right_sx, shoulder_y, bend=-1)
            else:
                # Mirror of the back view: elbows flare outward, hands rest on the thighs.
                left = self._reach(-seat * 0.68, shoulder_y + self.upper * 1.15, left_sx, shoulder_y, bend=-1)
                right = self._reach(seat * 0.68, shoulder_y + self.upper * 1.15, right_sx, shoulder_y, bend=1)
        elif self.stance == "deitado":
            left = (5.0, -5.0)
            right = (11.0, -9.0)
        if self.guitar:
            # The picking elbow sits outside the jacket, with the forearm crossing the guitar.
            stroke = sin(tau * strum) * ease((1 - strum) / 0.25) * strum_strength
            if self.view == "profile":
                # Far arm (left) holds the forward neck; near arm (right) strums strings on the body.
                left = self._reach(68, -62, left_sx, shoulder_y, bend=-1)
                right = self._reach(
                    24 + 3 * stroke, -14 + 6 * stroke,
                    right_sx, shoulder_y, bend=-1, hand_reach=PICK_REACH,
                )
            elif self.view == "three_quarter":
                left = self._reach(
                    10 + 3 * stroke, -16 + 6 * stroke,
                    left_sx, shoulder_y, bend=-1, hand_reach=PICK_REACH,
                )
                right = self._reach(86, -66, right_sx, shoulder_y, bend=-1)
            elif self.view == "back":
                left = self._reach(
                    -STRINGS[0] - 3 * stroke, STRINGS[1] + 6 * stroke,
                    left_sx, shoulder_y, bend=1, hand_reach=PICK_REACH,
                )
                right = self._reach(-103, -71, right_sx, shoulder_y, bend=1)
            else:
                left = self._reach(
                    STRINGS[0] + 3 * stroke, STRINGS[1] + 6 * stroke,
                    left_sx, shoulder_y, bend=-1, hand_reach=PICK_REACH,
                )
                right = self._reach(103, -71, right_sx, shoulder_y, bend=-1)

        if name:
            blend = ease(progress / 0.25) * ease((1 - progress) / 0.25)
            k = blend * gesture_strength
            if name == "maos_rosto":
                # Wrists beside the jaw, elbows out: the palms rise over the cheeks.
                face_x = 33
                jaw_y = -self.torso - 24
                if self.view == "back":
                    left = tuple(r + (g - r) * k for r, g in zip(
                        left, self._reach(face_x, jaw_y, left_sx, shoulder_y, bend=-1)))
                    right = tuple(r + (g - r) * k for r, g in zip(
                        right, self._reach(-face_x, jaw_y, right_sx, shoulder_y, bend=1)))
                    head_angle += 4 * k
                else:
                    left = tuple(r + (g - r) * k for r, g in zip(
                        left, self._reach(-face_x, jaw_y, left_sx, shoulder_y, bend=1)))
                    right = tuple(r + (g - r) * k for r, g in zip(
                        right, self._reach(face_x, jaw_y, right_sx, shoulder_y, bend=-1)))
                    head_angle -= 4 * k
            elif name == "mao_queixo":
                # Elbow low, forearm up: the wrist sits under the chin so the fist props it.
                if self.view == "back":
                    right = tuple(r + (g - r) * k for r, g in zip(
                        right, self._reach(-22, -self.torso - 12, right_sx, shoulder_y, bend=-1)))
                    head_angle -= 7 * k
                else:
                    chin_x = 27 if self.view == "profile" else 14 if self.view == "three_quarter" else 12
                    chin_y = -self.torso + (6 if self.view == "profile" else 16)
                    right = tuple(r + (g - r) * k for r, g in zip(
                        right, self._reach(chin_x, chin_y, right_sx, shoulder_y, bend=-1 if self.view == "profile" else 1)))
                    head_angle += (-5 if self.view == "profile" else 7) * k
            elif name == "encolher_ombros":
                if self.view == "back":
                    left = tuple(r + (g - r) * blend * gesture_strength for r, g in zip(left, (-38, -95)))
                    right = tuple(r + (g - r) * blend * gesture_strength for r, g in zip(right, (38, 95)))
                    head_angle -= 5 * blend * gesture_strength
                else:
                    left = tuple(r + (g - r) * blend * gesture_strength for r, g in zip(left, (38, 95)))
                    right = tuple(r + (g - r) * blend * gesture_strength for r, g in zip(right, (-38, -95)))
                    head_angle += 5 * blend * gesture_strength
            else:
                if self.view == "profile":
                    target = (
                        self._reach(58, -self.torso - 28 + 14 * sin(tau * progress * 3.7), right_sx, shoulder_y, bend=-1)
                        if name == "acenar"
                        else self._reach(92, shoulder_y + 4, right_sx, shoulder_y, bend=-1)
                    )
                elif self.view == "back":
                    target = (76, 82 - 22 * sin(tau * progress * 3.7)) if name == "acenar" else (91, 5)
                else:
                    target = (-76, -82 + 22 * sin(tau * progress * 3.7)) if name == "acenar" else (-91, -5)
                right = tuple(rest + (goal - rest) * blend * gesture_strength for rest, goal in zip(right, target))
                head_angle += (-6 if self.view == "profile" else -8 if self.view == "back" else 8) * blend * gesture_strength
            gesture = ease((blend * gesture_strength - 0.25) / 0.55) if name in ("acenar", "apontar", "maos_rosto") else 0.0
        if guitar:
            head_angle += 17 * sin(strum * pi) ** 2 * strum_strength
        walk = self._action_at("walk", time)
        if walk and walk.strength and not name and not self.guitar:
            is_run = walk.name == "correr"
            period = 0.48 if is_run else 0.8
            amp = (36 if self.view == "profile" else 34) if is_run else (22 if self.view == "profile" else 19)
            phase_arg = tau * (time - walk.time + walk.offset) / period
            if self.view == "profile":
                # Contralateral arm swing: left leg strikes forward at phase=0 while left arm swings back (+angle).
                swing = amp * walk.strength * cos(phase_arg)
                elbow_bend = -22.0 if is_run else -14.0
                left = (4 + swing, -10.0 + elbow_bend * walk.strength)
                right = (-4 - swing, -10.0 + elbow_bend * walk.strength)
            elif self.view == "back":
                swing = amp * walk.strength * sin(phase_arg)
                left = (left[0] - swing, left[1] - (25 * walk.strength if is_run else 0))
                right = (right[0] + swing, right[1] + (25 * walk.strength if is_run else 0))
            else:
                swing = amp * walk.strength * sin(phase_arg)
                left = (left[0] + swing, left[1] + (25 * walk.strength if is_run else 0))
                right = (right[0] - swing, right[1] - (25 * walk.strength if is_run else 0))
        if walk and walk.strength:
            torso = Pose(torso.x, torso.y + self._walk_hip_bob(time, walk), torso.angle)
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
            if self.view == "back":
                left = (left[0] - 45 * sin(pi * jp), left[1])
                right = (right[0] + 45 * sin(pi * jp), right[1])
            else:
                left = (left[0] + 45 * sin(pi * jp), left[1])
                right = (right[0] - 45 * sin(pi * jp), right[1])

        if shield:
            is_left_slot = self.shield_hand == "left_hand"
            rest = left if is_left_slot else right
            sx = left_sx if is_left_slot else right_sx
            arm = Pose(sx, shoulder_y, rest[0]).attach(0, self.upper, rest[1]).attach(0, self.lower)
            if self.view == "profile":
                target_x = 34.0
                target_y = shoulder_y + self.upper * 0.25
                bend = -1
            else:
                target_x = side * (seat + 17)
                target_y = shoulder_y + self.upper * 0.42
                bend = side
            raised = self._reach(arm.x + (target_x - arm.x) * shield, arm.y + (target_y - arm.y) * shield,
                                 sx, shoulder_y, bend=bend)
            if is_left_slot:
                left = raised
            else:
                right = raised

        joints = {
            "root": Pose(),
            "torso": torso,
            "head": torso.attach(0, -self.torso - 8, head_angle),
            "guitar": torso,
        }
        gx = self.gaze_tracks["gaze_x"].at(time) if "gaze_x" in self.gaze_tracks else 0.0
        gy = self.gaze_tracks["gaze_y"].at(time) if "gaze_y" in self.gaze_tracks else 0.0
        gx = max(-2.6, min(2.6, gx))
        gy = max(-1.4, min(1.4, gy))
        joints["pupils"] = joints["head"].attach(gx, gy)
        for s_name, offset, pair in (("left", left_sx, left), ("right", right_sx, right)):
            shoulder = torso.attach(offset, shoulder_y, pair[0])
            elbow = shoulder.attach(0, self.upper, pair[1])
            joints[f"{s_name}_arm"] = shoulder
            joints[f"{s_name}_forearm"] = elbow
            joints[f"{s_name}_hand"] = elbow.attach(0, self.lower)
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
        mouth_x = 9 if self.view == "three_quarter" else 21 if self.view == "profile" else 0
        joints["mouth"] = joints["head"].attach(mouth_x, -11)
        sweat = self._action_at("sweat", time)
        if sweat and sweat.strength:
            cycle = ((time - sweat.time) % 2.6) / 2.6
            sx = self.face_width * (0.46 if self.view == "profile" else 0.42 if self.view == "three_quarter" else 0.56)
            if self.view == "three_quarter":
                sx += 9.0
            sy = -36.0 + 44.0 * ease(min(1.0, cycle / 0.88))
            joints["sweat_drop"] = joints["head"].attach(sx, sy)
        else:
            joints["sweat_drop"] = joints["head"].attach(0, -28)
        return joints, blink, name, gesture, mouth

    def _reach(self, x, y, shoulder_x, shoulder_y, bend, hand_reach=0):
        dx, dy = x - shoulder_x, y - shoulder_y
        lower = self.lower + hand_reach
        return planar_angles(atan2(-dx, dy), hypot(dx, dy), self.upper, lower, bend, margin=0.01)

    def _walk_hip_bob(self, time, action):
        """Subtle double-frequency vertical pelvic bob: highest over mid-stance, lowest at double-support."""
        if action is None or not action.strength or self.view == "front":
            return 0.0
        is_run = action.name == "correr"
        period = 0.48 if is_run else 0.8
        scale_h = self.legs / 139.0
        elapsed = time - (action.time - action.offset)
        phase = (elapsed / period) % 1.0
        crest = 0.5 * (1.0 + cos(2.0 * tau * (phase - 0.025)))
        if self.view == "profile":
            lo = -1.5
            span = (4.5 if is_run else 3.0) * scale_h
        else:
            lo = -0.8
            span = (3.2 if is_run else 2.2) * scale_h
        return (lo + span * crest) * action.strength

    def walking_joints(self, time, action, root, sample_root):
        """Place the supported foot in world space and solve each leg back to the hip."""
        is_run = action.name == "correr"
        period = 0.48 if is_run else 0.8
        half_leg = leg_segment(self.legs)
        scale_h = self.legs / 139.0
        hip_bob = self._walk_hip_bob(time, action)
        if self.view == "profile":
            elapsed = time - (action.time - action.offset)
            stride = (32.0 if is_run else 26.0) * scale_h * action.strength
            lift_amp = (22.0 if is_run else 8.5) * scale_h * action.strength
            stance_frac = 0.40 if is_run else 0.55
            joints = {}
            for name, hip_x, phase_offset in (("left", -2.5, 0.0), ("right", 2.5, 0.5)):
                phase = (elapsed / period + phase_offset) % 1.0
                hip = Pose(hip_x, -self.legs + 4 + hip_bob)
                if phase < stance_frac:
                    u = phase / stance_frac
                    fx = hip_x + stride * (1.0 - 2.0 * u)
                    if u < 0.16:
                        k = ease(u / 0.16)
                        fy = -10.0 - 3.5 * scale_h * (1.0 - k) * action.strength
                        foot_angle = -18.0 * (1.0 - k) * action.strength
                    elif u < 0.72:
                        fy = -10.0
                        foot_angle = 0.0
                    else:
                        k = ease((u - 0.72) / 0.28)
                        fy = -10.0 - 6.0 * scale_h * k * action.strength
                        foot_angle = 20.0 * k * action.strength
                else:
                    v = (phase - stance_frac) / (1.0 - stance_frac)
                    fx = hip_x + stride * (-1.0 + 2.0 * ease(v))
                    fy_base = -10.0 - (6.0 * (1.0 - v) + 3.5 * v) * scale_h * action.strength
                    fy = fy_base - lift_amp * sin(pi * v)
                    foot_angle = (
                        -18.0 * ease((v - 0.35) / 0.65) + 20.0 * (1.0 - ease(v / 0.55))
                    ) * action.strength
                dx, dy = fx - hip.x, fy - hip.y
                thigh_angle, shin_rel = planar_angles(atan2(-dx, dy), hypot(dx, dy), half_leg, half_leg, bend=1, margin=0.01)
                thigh = Pose(hip.x, hip.y, thigh_angle)
                knee = thigh.attach(0, half_leg)
                shin = Pose(knee.x, knee.y, thigh_angle + shin_rel)
                joints[f"{name}_thigh"] = thigh
                joints[f"{name}_shin"] = shin
                joints[f"{name}_foot"] = Pose(fx, fy, foot_angle)
            return joints

        source_start = action.time - action.offset
        source_end = source_start + (action.source_duration or action.duration)
        elapsed = time - source_start
        heading = Pose(root["x"], root["y"], root["rotation"])
        spread = HIP_SPREAD * (0.72 if self.view == "three_quarter" else 1.0)
        leg_sides = (("left", 1, 0), ("right", -1, 0.5)) if self.view == "back" else (("left", -1, 0), ("right", 1, 0.5))
        lift_vert = (20.0 if is_run else (20.0 if self.view == "front" else 13.0)) * scale_h * action.strength
        stride_3q = (9.5 if is_run else 7.0) * scale_h * action.strength if self.view == "three_quarter" else 0.0
        feet = {}
        for name, side, phase_offset in leg_sides:
            phase = elapsed / period + phase_offset
            step_start = source_start + (int(phase) - phase_offset) * period
            phase %= 1
            targets = []
            for moment in (step_start + period * 0.25, step_start + period * 1.25):
                sample = sample_root(min(source_end, max(source_start, moment)))
                target = Pose(sample["x"], sample["y"], sample["rotation"]).attach(
                    side * self.width * spread * sample["scale"], -10 * sample["scale"])
                targets.append(target)
            swing = max(0, (phase - 0.5) * 2)
            blend = ease(swing)
            x = targets[0].x + (targets[1].x - targets[0].x) * blend
            y = targets[0].y + (targets[1].y - targets[0].y) * blend
            angle = radians(-heading.angle % 360)
            dx, dy = (x - heading.x) / root["scale"], (y - heading.y) / root["scale"]
            x = cos(angle) * dx - sin(angle) * dy
            if stride_3q:
                if phase < 0.55:
                    u = phase / 0.55
                    x += stride_3q * (1.0 - 2.0 * u)
                else:
                    v = (phase - 0.55) / 0.45
                    x += stride_3q * (-1.0 + 2.0 * ease(v))
            y = sin(angle) * dx + cos(angle) * dy - lift_vert * sin(pi * swing)
            foot_angle = 0.0
            if self.view == "three_quarter":
                if phase < 0.55:
                    u = phase / 0.55
                    if u < 0.16:
                        foot_angle = -10.0 * (1.0 - ease(u / 0.16)) * action.strength
                    elif u >= 0.72:
                        foot_angle = 12.0 * ease((u - 0.72) / 0.28) * action.strength
                else:
                    v = (phase - 0.55) / 0.45
                    foot_angle = (-10.0 * ease((v - 0.35) / 0.65) + 12.0 * (1.0 - ease(v / 0.55))) * action.strength
            feet[name] = [side, x, y, swing, foot_angle]
        # A front-facing body side-steps: the swinging foot is kept a stance apart from the
        # planted one, so the legs never cross and the supporting foot never slides.
        gap = self.width * spread * (0.45 if self.view == "three_quarter" else 1.0)
        if self.view == "back":
            left, right = feet["left"], feet["right"]
            if left[1] - right[1] < gap:
                if right[3] > left[3]:
                    right[1] = left[1] - gap
                else:
                    left[1] = right[1] + gap
        else:
            left, right = feet["left"], feet["right"]
            if right[1] - left[1] < gap:
                if left[3] > right[3]:
                    left[1] = right[1] - gap
                else:
                    right[1] = left[1] + gap
        joints = {}
        for name, (side, x, y, _, foot_angle) in feet.items():
            # The knee flexes toward the camera (foreshortening) instead of bowing sideways.
            hip = Pose(side * self.width * spread, -self.legs + 4 + hip_bob)
            leg = frontal_leg(name, side, hip, Pose(x, y), half_leg)
            if foot_angle:
                leg[f"{name}_foot"] = Pose(x, y, foot_angle)
            joints.update(leg)
        return joints

    def braced_legs(self, torso):
        """Keep the ankles planted under the hips and foreshorten the legs when the hips drop."""
        segment = leg_segment(self.legs)
        joints = {}
        if self.view == "profile":
            for name, hx, fx in (("left", -4.0, -5.0), ("right", 4.0, 6.0)):
                hip = torso.attach(hx, 4)
                foot = Pose(fx, -10)
                dx, dy = foot.x - hip.x, foot.y - hip.y
                thigh_angle, shin_rel = planar_angles(atan2(-dx, dy), hypot(dx, dy), segment, segment, bend=1, margin=0.01)
                thigh = Pose(hip.x, hip.y, thigh_angle)
                knee = thigh.attach(0, segment)
                joints[f"{name}_thigh"] = thigh
                joints[f"{name}_shin"] = Pose(knee.x, knee.y, thigh_angle + shin_rel)
                joints[f"{name}_foot"] = Pose(foot.x, foot.y, 0)
            return joints
        spread = HIP_SPREAD * (0.72 if self.view == "three_quarter" else 1.0)
        for name, side in (("left", 1), ("right", -1)) if self.view == "back" else (("left", -1), ("right", 1)):
            hip = torso.attach(side * self.width * spread, 4)
            foot = Pose(side * self.width * spread, -10)
            joints.update(frontal_leg(name, side, hip, foot, segment))
        return joints

    def seated_profile_legs(self, torso):
        """Profile sitting: thighs extend forward along +x, shins drop vertically to planted feet."""
        segment = leg_segment(self.legs)
        joints = {}
        for name, hx in (("left", -3.0), ("right", 4.0)):
            hip = torso.attach(hx, 4)
            knee_x = hip.x + segment * 0.90
            knee_y = hip.y + 5.0
            thigh_angle = degrees(atan2(-(knee_x - hip.x), knee_y - hip.y))
            thigh = Pose(hip.x, hip.y, thigh_angle)
            knee = thigh.attach(0, segment)
            foot = Pose(knee.x + 2.0, -10.0, 0.0)
            shin_angle = degrees(atan2(-(foot.x - knee.x), foot.y - knee.y))
            a = radians(shin_angle)
            shin = Pose(foot.x + segment * sin(a), foot.y - segment * cos(a), shin_angle)
            joints[f"{name}_thigh"] = thigh
            joints[f"{name}_shin"] = shin
            joints[f"{name}_foot"] = foot
        return joints

    def lying_legs(self, torso):
        """Lying down: legs extend rightward (+x) from hips with a relaxed knee bend."""
        segment = leg_segment(self.legs)
        joints = {}
        for name, hy, thigh_ang, shin_ang in (
            ("left", -3.0, -104.0, -68.0),
            ("right", 3.0, -100.0, -72.0),
        ):
            hip = torso.attach(0, 4)
            thigh = Pose(hip.x, hip.y + hy, thigh_ang)
            knee = thigh.attach(0, segment)
            shin = Pose(knee.x, knee.y, shin_ang)
            foot = shin.attach(0, segment)
            joints[f"{name}_thigh"] = thigh
            joints[f"{name}_shin"] = shin
            joints[f"{name}_foot"] = Pose(foot.x, foot.y, -80.0)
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
        seated_sprite = (
            self.stance == "sentado"
            and self.view != "profile"
            and not walking
            and not bool(self.actions.get("shield"))
        )
        articulated_legs = (
            walking
            or bool(self.actions.get("shield"))
            or self.stance == "deitado"
            or (self.stance == "sentado" and self.view == "profile")
        )
        if not walking:
            if self.stance == "deitado":
                joints.update(self.lying_legs(joints["torso"]))
            elif self.stance == "sentado" and self.view == "profile":
                joints.update(self.seated_profile_legs(joints["torso"]))
            elif bool(self.actions.get("shield")):
                joints.update(self.braced_legs(joints["torso"]))
        if self.secondary_motion:
            if any(p.joint == "cloak" for p in self.parts):
                joints["cloak"] = self._secondary_pose(time, joints["torso"], "cloak", sample_root)
            for role in ("hair_back", "hood_back", "hood_front", "hair_front"):
                if any(p.joint == role for p in self.parts):
                    joints[role] = self._secondary_pose(time, joints["head"], role, sample_root)
        else:
            joints.setdefault("cloak", joints["torso"])
            for role in ("hair_back", "hood_back", "hood_front", "hair_front"):
                joints.setdefault(role, joints["head"])
        focus = self.shield_amount(time)
        orientation = Pose(root["x"], root["y"], root["rotation"])

        def transform(joint):
            return orientation.attach(joint.x * root["scale"], joint.y * root["scale"], joint.angle)

        expr_act = self._action_at("expression", time)
        expr_name = expr_act.name if expr_act and expr_act.strength else ""
        expr_strength = expr_act.strength if expr_act else 0.0
        sweat_act = self._action_at("sweat", time)
        sweat_opacity = 0.0
        if sweat_act and sweat_act.strength:
            cycle = ((time - sweat_act.time) % 2.6) / 2.6
            sweat_opacity = min(1.0, sweat_act.strength) * ease(cycle / 0.14) * ease((1.0 - cycle) / 0.15)
        for part in self.parts:
            opacity, scale = root["opacity"], root["scale"]
            if (
                (part.visibility == "walking" and not articulated_legs)
                or (part.visibility == "seated" and not seated_sprite)
                or (part.visibility == "standing" and (articulated_legs or seated_sprite))
            ):
                continue
            if part.visibility == "sweat":
                opacity *= sweat_opacity
            elif part.visibility.startswith("expr:"):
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
                opacity *= 0 if self.view == "back" else (1 if name == "mao_queixo" else 0)
            elif part.visibility == "back_forearm_front":
                opacity *= 0 if name in ("mao_queixo", "maos_rosto") else 1
            elif part.visibility == "back_forearm_behind":
                opacity *= 1 if name in ("mao_queixo", "maos_rosto") else 0
            elif part.visibility == "hands_on_face":
                opacity *= 0 if self.view == "back" else (gesture if name == "maos_rosto" else 0)
            elif part.visibility in ("acenar", "apontar"):
                opacity *= gesture if name == part.visibility else 0
            elif part.visibility == "smile":
                opacity *= (1 - focus) * (1 - expr_strength) * (1 - ease(mouth / 0.25))
            elif part.visibility == "speaking":
                opacity *= ease(mouth / 0.25)
                scale *= 0.45 + 0.55 * mouth
            if opacity == 0:
                continue
            where = transform(joints[part.joint])
            yield part.layer, {**root, "x": where.x, "y": where.y, "rotation": where.angle,
                               "opacity": opacity, "scale": scale}

    def local_anchor(self, time, name):
        joints, *_ = self.pose(time)
        guitar_pos = (
            (24, -14) if self.view == "profile"
            else (10, -16) if self.view == "three_quarter"
            else (-STRINGS[0], STRINGS[1]) if self.view == "back"
            else STRINGS
        )
        return {
            "root": joints["root"],
            "head": joints["head"].attach(0, -45),
            "hand": joints["right_hand"].attach(0, 13),
            **{slot: joints[slot].attach(0, 13) for slot in HAND_SLOTS},
            "guitar": joints["guitar"].attach(*guitar_pos),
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
    height = _number(style.get("height", 1), f"{style_label}.height", 0.55, 1.3)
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
    view = _choice(style, "view", "front", VIEWS, style_label)
    ground_shadow = style.get("ground_shadow", True)
    if type(ground_shadow) is not bool:
        raise SceneError(f"{style_label}.ground_shadow deve ser booleano.")

    stance = _choice(data, "pose", "idle", ("idle", "guard", "sentado", "deitado"), label)
    still = data.get("still", style.get("still", False))
    if type(still) is not bool:
        raise SceneError(f"{label}.still deve ser booleano.")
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
    gaze_bounds = {
        "gaze_x": (-5.0, 5.0),
        "gaze_y": (-4.0, 4.0),
        "head_angle": (-45.0, 45.0),
        "motion_x": (-1e5, 1e5),
        "motion_y": (-1e5, 1e5),
    }
    gaze_tracks = {
        k: _track(data[k], f"{label}.{k}", duration, gaze_bounds[k])
        for k in gaze_bounds
        if k in data
    }
    secondary_motion = data.get("secondary_motion", style.get("secondary_motion", True))
    if type(secondary_motion) is not bool:
        raise SceneError(f"{label}.secondary_motion deve ser booleano.")
    if still:
        secondary_motion = False
    phase = _number(data.get("idle_offset", 0), f"{label}.idle_offset", 0, 60)
    width = {"slim": 32, "regular": 40, "broad": 48}[build]
    torso_length, leg_length = 102 * height, 139 * height
    upper_length, lower_length = 48 * height, 44 * height
    face_width = {"oval": 39, "round": 44, "square": 42}[face]
    face_art, eye_art, closed_art, glasses, smile, speaking, pupils_art, hair_front_art, earrings_art = art.head(
        hairstyle, face, skin, hair, eyes, lips, accessories, body, view=view, separate_layers=True
    )
    neck = 14 if body == "masculine" else 11 if body == "feminine" else 12
    thickness = 12 + (width - 32) / 8
    hand_color = "#f2efe9" if outfit == "clown" else skin
    upper = art.arm(upper_length, thickness, skin if outfit == "dress" else clothes, accent)
    forearm = art.arm(lower_length, thickness - 2, skin)
    hand = art.hand(hand_color, view=view)
    torso = art.torso(width, torso_length, outfit, clothes, skin, accent, neck, view=view)
    if outfit == "clown":
        upper = art.arm(upper_length, thickness, clothes)
        forearm = art.arm(lower_length, thickness - 1, clothes, "#f2efe9")
    elif outfit == "pajamas":
        upper = art.arm(upper_length, thickness, clothes)
        forearm = art.arm(lower_length, thickness - 1, clothes, "#fffdf7")
    elif outfit == "plate_armor":
        upper = art.armor_arm(upper_length, thickness, clothes, accent, shoulder=True)
        forearm = art.armor_arm(lower_length, thickness - 2, clothes, accent)
        torso = art.breastplate(width * (0.65 if view == "profile" else 0.88 if view == "three_quarter" else 1.0),
                                torso_length, clothes, accent, view=view)
    elif outfit == "robe":
        # Long sleeves to the wrist with an accent cuff; the skirt reaches the ankles.
        upper = art.arm(upper_length, thickness, clothes)
        forearm = art.arm(lower_length, thickness - 1, clothes, accent)
        torso = art.torso(width, torso_length, "dress", clothes, skin, accent, neck, view=view)[:6] + fantasy.robe_trim(
            width, torso_length, accent, view=view)
    elif outfit == "ranger":
        forearm = art.arm(lower_length, thickness - 2, "#6b4a35", accent)
        torso = art.torso(width, torso_length, "tee", clothes, skin, accent, neck, view=view)[:6] + fantasy.ranger_trim(
            width * (0.62 if view == "profile" else 0.86 if view == "three_quarter" else 1.0), torso_length, accent,
            view=view)
    if "elf_ears" in accessories:
        if view == "profile":
            face_art = face_art + fantasy.elf_ears(face_width, skin, view=view)
        elif view == "back":
            face_art = fantasy.elf_ears(face_width, skin, view=view) + face_art
        elif view == "three_quarter":
            face_art = fantasy.elf_ears(face_width, skin, view=view) + face_art[2:]
        else:
            face_art = fantasy.elf_ears(face_width, skin, view=view) + face_art[4:]
    chin = {"oval": 17, "round": 24, "square": 31}[face]
    if "beard" in accessories or "long_beard" in accessories:
        face_art = face_art + fantasy.beard(face_width, hair, chin, long="long_beard" in accessories, view=view)
    hair_behind = art.hair_back(hairstyle, face_width, hair, view=view)
    hair_behind_joint = "hair_back"
    hood_front_art = []
    wizard_hat_art = []
    if "hood" in accessories:
        hair_behind = fantasy.hood_back(face_width, cloak_color, view=view)
        hair_behind_joint = "hood_back"
        hood_front_art = fantasy.hood_front(face_width, cloak_color, accent, view=view)
    if "wizard_hat" in accessories:
        wizard_hat_art = fantasy.wizard_hat(face_width, clothes, accent, view=view)
    grip = art.grip(hand_color, view=view) if equipment else []
    weapons_by_slot: dict[str, list] = {}
    shields_by_slot: dict[str, list] = {}
    for slot, item in equipment.items():
        if view == "back":
            outward = 1 if slot == "left_hand" else -1
        else:
            outward = -1 if slot == "left_hand" else 1
        artwork = {
            "sword": lambda: art.sword(accent, view=view, side=outward),
            "sun_shield": lambda: art.sun_shield(clothes, accent, view=view, side=outward),
            # Long enough to rest on the ground from a relaxed hand.
            "staff": lambda: fantasy.staff(leg_length * 0.98, accent, view=view),
            "bow": lambda: fantasy.bow(outward, view=view),
            "axe": lambda: fantasy.axe(outward, accent, view=view),
        }[item]()
        if item == "sun_shield":
            shields_by_slot[slot] = artwork
        else:
            weapons_by_slot[slot] = artwork
    weapons = [(f"{slot}_item", shapes, "always") for slot, shapes in weapons_by_slot.items()]
    shields = [(f"{slot}_item", shapes, "always") for slot, shapes in shields_by_slot.items()]
    shield_hand = next((slot for slot in HAND_SLOTS if equipment.get(slot) == "sun_shield"), None)
    brows, focused_brows, focused_eyes, focused_mouth = art.shield_expression(face_width, hair, eyes, body, view=view)
    left_hand_layer = (
        grip if "left_hand" in equipment
        else art.picking_hand(skin, accent) if ("guitar" in accessories and view != "profile")
        else hand
    )
    right_hand_layers = [
        ("right_hand",
         grip if "right_hand" in equipment
         else art.picking_hand(skin, accent) if ("guitar" in accessories and view == "profile")
         else hand,
         "always" if ("right_hand" in equipment or ("guitar" in accessories and view == "profile")) else "neutral_hand"),
        *(("right_hand", art.gesture_hand(hand_color, gesture), gesture)
          for gesture in ("acenar", "apontar") if "right_hand" not in equipment),
    ]
    seated_art = (
        art.seated_legs(width, leg_length, outfit, pants, skin, accent, view=view)
        if view != "profile"
        else []
    )
    sweat_shapes = art.sweat_drop() if view != "back" else []
    if view == "profile":
        far_arm = [
            ("left_arm", upper, "always"),
            ("left_forearm", forearm, "always"),
            *((("left_hand_item", weapons_by_slot["left_hand"], "always"),) if "left_hand" in weapons_by_slot else ()),
            ("left_hand", left_hand_layer, "always"),
            *((("left_hand_item", shields_by_slot["left_hand"], "always"),) if "left_hand" in shields_by_slot else ()),
        ]
        near_arm = [
            ("right_arm", upper, "always"),
            ("right_forearm", forearm, "always"),
            *((("right_hand_item", weapons_by_slot["right_hand"], "always"),) if "right_hand" in weapons_by_slot else ()),
            *right_hand_layers,
            *((("right_hand_item", shields_by_slot["right_hand"], "always"),) if "right_hand" in shields_by_slot else ()),
        ]
        specifications = [
            ("root", art.legs(width, leg_length, outfit, pants, skin, accent, view=view), "standing"),
            ("root", seated_art, "seated"),
            (hair_behind_joint, hair_behind, "always"),
            *far_arm,
            ("torso", torso, "always"),
            ("guitar", art.guitar(view=view) if "guitar" in accessories else [], "always"),
            *near_arm,
            ("head", face_art, "always"),
            ("hair_front", hair_front_art, "always"),
            ("head", earrings_art, "always"),
            ("head", brows, "eyebrows"),
            ("head", focused_brows if shield_hand else [], "focused_brows"),
            ("head", focused_eyes if shield_hand else [], "focused_eyes"),
            ("head", focused_mouth if shield_hand else [], "focused_mouth"),
            ("head", smile, "smile"),
            ("mouth", speaking, "speaking"),
            ("head", eye_art, "open"),
            ("pupils", pupils_art, "open"),
            ("head", closed_art, "closed"),
            *[("head", shapes, f"expr:{ename}:{slot}")
              for ename, slots in art.extra_expressions(face_width, hair, eyes, body, view=view).items()
              for slot, shapes in slots.items()],
            ("sweat_drop", sweat_shapes, "sweat"),
            ("head", list(glasses), "always"),
            ("hood_front", hood_front_art, "always"),
            ("head", wizard_hat_art, "always"),
            *((slot, hand, "hands_on_face") for slot in HAND_SLOTS if slot not in equipment),
        ]
    elif view == "back":
        guitar_back_arm_layers = [
            ("left_arm", upper, "always"),
            ("left_forearm", forearm, "always"),
            ("left_hand", left_hand_layer, "always"),
            ("right_arm", upper, "always"),
            ("right_forearm", forearm, "always"),
            *right_hand_layers,
        ]
        specifications = [
            ("root", art.legs(width, leg_length, outfit, pants, skin, accent, view=view), "standing"),
            ("root", seated_art, "seated"),
            ("guitar", art.guitar(view=view) if "guitar" in accessories else [], "always"),
            *(guitar_back_arm_layers if "guitar" in accessories else [
                ("left_arm", upper, "always"),
                ("right_arm", upper, "always"),
                ("left_forearm", forearm, "back_forearm_behind"),
                ("right_forearm", forearm, "back_forearm_behind"),
                ("left_hand", left_hand_layer, "back_forearm_behind"),
                ("right_hand", grip if "right_hand" in equipment else hand, "back_forearm_behind"),
            ]),
            ("torso", torso, "always"),
            ("torso", art.guitar_strap(width, torso_length) if "guitar" in accessories else [], "always"),
            *(([] if "guitar" in accessories else [
                *shields,
                ("left_forearm", forearm, "back_forearm_front"),
                ("right_forearm", forearm, "back_forearm_front"),
                *weapons,
                ("left_hand", left_hand_layer, "back_forearm_front"),
                *[(joint, shp, "back_forearm_front" if vis == "neutral_hand" else vis)
                  for joint, shp, vis in right_hand_layers],
            ])),
            ("head", face_art, "always"),
            (hair_behind_joint, hair_behind, "always"),
            ("head", list(glasses), "always"),
            ("hood_front", hood_front_art, "always"),
            ("head", wizard_hat_art, "always"),
        ]
    else:
        far_arm = [
            ("left_arm", upper, "always"),
            ("left_forearm", forearm, "always"),
        ]
        specifications = [
            ("root", art.legs(width, leg_length, outfit, pants, skin, accent, view=view), "standing"),
            ("root", seated_art, "seated"),
            (hair_behind_joint, hair_behind, "always"),
            *far_arm,
            ("right_arm", upper, "always"),
            ("torso", torso, "always"),
            # In "mao_queixo" the upper arm crosses the chest, so it is drawn over the torso.
            ("right_arm", upper, "chin_arm"),
            ("guitar", art.guitar(view=view) if "guitar" in accessories else [], "always"),
            ("right_forearm", forearm, "always"),
            *weapons,
            ("left_hand", left_hand_layer, "always"),
            *right_hand_layers,
            *shields,
            ("head", face_art, "always"),
            ("hair_front", hair_front_art, "always"),
            ("head", earrings_art, "always"),
            ("head", brows, "eyebrows"),
            ("head", focused_brows if shield_hand else [], "focused_brows"),
            ("head", focused_eyes if shield_hand else [], "focused_eyes"),
            ("head", focused_mouth if shield_hand else [], "focused_mouth"),
            ("head", smile, "smile"),
            ("mouth", speaking, "speaking"),
            ("head", eye_art, "open"),
            ("pupils", pupils_art, "open"),
            ("head", closed_art, "closed"),
            *[("head", shapes, f"expr:{ename}:{slot}")
              for ename, slots in art.extra_expressions(face_width, hair, eyes, body, view=view).items()
              for slot, shapes in slots.items()],
            ("sweat_drop", sweat_shapes, "sweat"),
            ("head", list(glasses), "always"),
            ("hood_front", hood_front_art, "always"),
            ("head", wizard_hat_art, "always"),
            # Palms over the cheeks: copies of the hands drawn in front of the face during "maos_rosto".
            *((slot, hand, "hands_on_face") for slot in HAND_SLOTS if slot not in equipment),
        ]
    if outfit == "robe":
        # The skirt hangs from the waist in front of the legs and behind the torso.
        specifications.insert(specifications.index(("torso", torso, "always")),
                              ("torso", fantasy.robe_skirt(width, leg_length, clothes, accent, view=view), "always"))
    if outfit == "ranger":
        cloak_shape = ("cloak", fantasy.cloak(width, torso_length, leg_length, cloak_color, view=view), "always")
        if view == "back":
            # In back view the cloak drapes over the back of the torso, behind arms/weapons/head.
            insert_at = specifications.index(("torso", torso, "always")) + 1
            specifications.insert(insert_at, cloak_shape)
        else:
            specifications.insert(0, cloak_shape)
    leg_color = skin if outfit == "dress" else clothes if outfit == "pajamas" else pants
    half_leg = leg_segment(leg_length)
    thigh = art.arm(half_leg, 12 + width * 0.11, leg_color)
    shin = art.arm(half_leg, 10 + width * 0.09, leg_color)
    shoes = {side: art.shoe(1 if (side == "left" and view == "back") else -1 if (side == "right" and view == "back") else (-1 if side == "left" else 1), accent, view=view)
             for side in ("left", "right")}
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
        upper_length, lower_length, phase, "guitar" in accessories, stance=stance, shield_hand=shield_hand, view=view,
        gaze_tracks=gaze_tracks, secondary_motion=secondary_motion, still=still, face_width=face_width,
    )
