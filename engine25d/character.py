"""Configurable character art, joint hierarchy and reusable animation clips."""
from bisect import bisect_right
from dataclasses import dataclass, field
from math import atan2, cos, degrees, floor, hypot, pi, radians, sin, tau

from . import character_art as art
from . import character_fantasy as fantasy
from .kinematics import planar_angles
from .scene import Layer, SceneError, Track, _asset_path, _color, _image_layer, _json_object, _number, _object, _shape_image, _track, _transform_tracks

ACTION_DURATIONS = {
    "acenar": 1.5, "apontar": 1.35, "tapa_orelha": 1.1, "guitarra": 0.38, "falar": 1.6, "andar": 1.6, "levantar_escudo": 1.8,
    "maos_rosto": 1.5, "mao_queixo": 1.8, "encolher_ombros": 1.3, "alcancar": 2.0, "correr": 1.2, "pular": 0.9,
    "apoiar": 2.0, "olhar_cima": 1.4, "olhar_lado": 1.4, "cabecear": 1.8, "suando": 3.0,
    "puxar": 1.6, "ser_puxado": 1.4, "cair": 1.4, "agarrar": 1.6, "ajoelhar": 1.8,
    "levantar_objeto": 2.0, "abrir_porta": 1.6, "pegar_objeto": 1.5,
    "agachar": 2.0, "segurar_perna": 2.2, "erguer_celular": 2.2, "despejar_po": 2.0, "mexer_copo": 2.0, "amarrar_tenis": 2.4,
    "levantar": 1.6, "segurar_corrimao": 2.0,
    "surpreso": 1.6, "assustado": 1.6, "triste": 1.8, "bravo": 1.6, "pensativo": 1.8, "aliviado": 1.6, "dormir": 4.0,
}
ACTION_CHANNELS = {
    "acenar": "gesture", "apontar": "gesture", "tapa_orelha": "gesture", "maos_rosto": "gesture", "mao_queixo": "gesture",
    "encolher_ombros": "gesture", "alcancar": "gesture", "apoiar": "gesture", "guitarra": "guitar", "falar": "speech",
    "puxar": "gesture", "ser_puxado": "gesture", "cair": "gesture", "agarrar": "gesture",
    "ajoelhar": "gesture", "levantar_objeto": "gesture", "abrir_porta": "gesture", "pegar_objeto": "gesture",
    "agachar": "gesture", "segurar_perna": "gesture", "erguer_celular": "gesture",
    "despejar_po": "gesture", "mexer_copo": "gesture", "amarrar_tenis": "gesture", "segurar_corrimao": "gesture",
    "andar": "walk", "correr": "walk", "pular": "jump", "levantar_escudo": "shield", "levantar": "stand",
    "olhar_cima": "head", "olhar_lado": "head", "cabecear": "head", "suando": "sweat",
    "surpreso": "expression", "assustado": "expression", "triste": "expression",
    "bravo": "expression", "pensativo": "expression", "aliviado": "expression", "dormir": "sleep",
}
PHYSICAL_LEG_ACTIONS = frozenset({
    "apoiar", "puxar", "ser_puxado", "cair", "agarrar",
    "ajoelhar", "levantar_objeto", "abrir_porta", "pegar_objeto",
    "agachar", "segurar_perna", "amarrar_tenis", "segurar_corrimao",
})
ANCHORS = {"root", "head", "hand", "left_hand", "right_hand", "guitar"}
STYLE_OPTIONS = {
    "build": ("slim", "regular", "broad"), "face": ("oval", "round", "square"),
    "hair": (
        "short", "bob", "long", "spiky", "curly", "ponytail", "bun", "bald", "clown_tufts",
        "pixie", "messy_bun", "wavy_side", "braids",
    ),
    "outfit": (
        "jacket", "dress", "tee", "plate_armor", "robe", "ranger", "clown", "pajamas", "hoodie",
        "sweater", "vest", "tank", "nightgown",
    ),
}
STYLE_DEFAULTS = {"build": "regular", "face": "oval", "hair": "short", "outfit": "jacket"}
PANTS_STYLES = ("straight", "jeans", "cargo", "wide", "jogger")
SHOE_STYLES = ("classic", "sneakers", "boots", "slippers")
BODIES = ("masculine", "feminine", "neutral")
VIEWS = ("front", "three_quarter", "profile", "back")
# Character sprites are rasterized at this density so they stay crisp at scale 2+.
SPRITE_DENSITY = 2
ACCESSORIES = (
    "earrings", "aviators", "glasses", "freckles", "age_lines", "tired", "tired_heavy", "exhausted",
    "guitar", "wizard_hat", "hood", "beard", "long_beard", "elf_ears", "clown_makeup", "flat_cap", "wide_hat", "moustache", "headset", "mole", "stubble", "messy_hair",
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
    "shoes": art.SHOE,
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
    shoulder_width: float | None = None
    head_scale: float = 1.0

    def _mouth_at(self, time):
        talking, speech_progress, speech_strength = self._active("speech", time)
        mouth = max((track.at(time) for track in self.speech), default=0)
        if talking:
            pulse = abs(sin(tau * speech_progress * 3.4))
            mouth = max(mouth, min(1, pulse * speech_strength
                                  * ease(speech_progress / 0.1) * ease((1 - speech_progress) / 0.1)))
        return mouth

    def _stand_amount(self, time):
        """Return (stand_k, stand_push) for standing up smoothly from seated stance."""
        if self.stance != "sentado":
            return 0.0, 0.0
        actions = self.actions.get("stand", ())
        if not actions:
            return 0.0, 0.0
        action = None
        for a in actions:
            if a.time <= time:
                action = a
        if action is None:
            return 0.0, 0.0
        if time >= action.time + action.duration:
            return min(1.0, action.strength), 0.0
        u = (time - action.time) / max(1e-6, action.duration)
        k = ease(u) * min(1.0, action.strength)
        push = sin(pi * u) * ease(u / 0.2) * ease((1.0 - u) / 0.2) * min(1.0, action.strength)
        return k, push

    def _effective_stance(self, time):
        if self.stance == "sentado":
            stand_k, _ = self._stand_amount(time)
            if stand_k >= 0.98:
                return "idle"
        return self.stance

    def _stance_torso_head(self, time, sway):
        """Base (torso, head_angle) for the character's resting stance."""
        if self.stance == "deitado":
            scale_h = self.legs / 139.0
            return Pose(42.0 * scale_h, -22.0 - 0.8 * sway, -85.0), 10.0 + (0.0 if self.still else 1.5 * sway)
        if self.stance == "sentado":
            stand_k, stand_push = self._stand_amount(time)
            if stand_k > 0.0:
                seat_y = -self.legs * 0.58 - 0.8 * sway
                idle_y = -self.legs - 1.9 * sway
                ty = seat_y + (idle_y - seat_y) * stand_k + 6.0 * stand_push
                tx = (0.5 + 0.4 * stand_k) * sway
                lean = (-8.0 if self.view == "back" else 16.0 if self.view == "profile" else 6.0 if self.view == "three_quarter" else 0.0) * stand_push
                torso = Pose(tx, ty, -(0.8 + 0.7 * stand_k) * sway + lean)
                head_angle = (0.0 if self.still else (2.0 + 1.0 * stand_k) * sin(tau * (time + self.phase) / 3.6)) - lean * 0.5
                return torso, head_angle
            torso = Pose(0.5 * sway, -self.legs * 0.58 - 0.8 * sway, -0.8 * sway)
            head_angle = 0.0 if self.still else 2.0 * sin(tau * (time + self.phase) / 3.6)
            return torso, head_angle
        if self.stance == "agachado":
            x_shift = -8.0 if self.view == "profile" else -4.0 if self.view == "three_quarter" else 0.0
            lean = 26.0 if self.view == "profile" else 13.0 if self.view == "three_quarter" else -13.0 if self.view == "back" else 0.0
            torso = Pose(x_shift + 0.5 * sway, -self.legs * 0.44 - 0.9 * sway, lean - 0.8 * sway)
            head_angle = (-lean * 0.55) + (0.0 if self.still else 1.6 * sin(tau * (time + self.phase) / 3.6))
            return torso, head_angle
        torso = Pose(0.9 * sway, -self.legs - 1.9 * sway, -1.5 * sway)
        head_angle = 0.0 if self.still else 3 * sin(tau * (time + self.phase) / 3.6)
        return torso, head_angle

    def _gesture_blend(self, time, name, progress, gesture_strength):
        """Return (torso_k, left_k, right_k, has_prev, has_next) with smooth action handoffs."""
        action = self._action_at("gesture", time)
        actions = self.actions.get("gesture", ())
        has_prev = False
        has_next = False
        if action is not None and action in actions:
            idx = actions.index(action)
            if name == "despejar_po" and idx + 1 < len(actions):
                nxt = actions[idx + 1]
                if nxt.name == "mexer_copo" and nxt.time - (action.time + action.duration) <= 0.12:
                    has_next = True
            elif name == "mexer_copo" and idx > 0:
                prv = actions[idx - 1]
                if prv.name == "despejar_po" and action.time - (prv.time + prv.duration) <= 0.12:
                    has_prev = True
            elif name == "agachar" and idx + 1 < len(actions):
                nxt = actions[idx + 1]
                if nxt.name == "levantar_objeto" and nxt.time - (action.time + action.duration) <= 0.12:
                    has_next = True
            elif name == "levantar_objeto" and idx > 0:
                prv = actions[idx - 1]
                if prv.name == "agachar" and action.time - (prv.time + prv.duration) <= 0.12:
                    has_prev = True
        in_win = 0.10 if name in ("despejar_po", "mexer_copo") else 0.04 if name == "segurar_corrimao" else 0.25
        out_win = 0.12 if name in ("despejar_po", "mexer_copo") else 0.04 if name == "segurar_corrimao" else 0.25
        b_in = 1.0 if has_prev else ease(progress / in_win)
        b_out = 1.0 if has_next else ease((1 - progress) / out_win)
        k = b_in * b_out * gesture_strength
        return k, k, k, has_prev, has_next

    def _gesture_torso_head(self, torso, head_angle, name, progress, gesture_strength, k_override=None, *, time=0.0, has_prev=False, has_next=False):
        """Apply gesture torso/head motion shared by `_driver_poses_at` and `pose`."""
        if not name:
            return torso, head_angle
        blend = ease(progress / 0.25) * ease((1 - progress) / 0.25)
        k = k_override if k_override is not None else blend * gesture_strength
        eff_stance = self._effective_stance(time) if time is not None else self.stance
        if name == "maos_rosto":
            head_angle += 4 * k if self.view == "back" else -4 * k
        elif name == "apoiar":
            lean = self._brace_lean(k)
            torso = torso.attach(0, 0, lean)
            head_angle -= lean * .6
        elif name == "puxar":
            lean = (12 if self.view == "back" else -12) * k
            torso = Pose(torso.x, torso.y + 8 * k, torso.angle).attach(0, 0, lean)
            head_angle -= lean * 0.5
        elif name == "ser_puxado":
            lean = (-15 if self.view == "back" else 15) * k
            torso = Pose(torso.x + (10 if self.view != "back" else -10) * k, torso.y + 10 * k, torso.angle).attach(0, 0, lean)
            head_angle -= lean * 0.6
        elif name == "cair":
            drop = 0.56 * self.legs * ease(min(1.0, progress / 0.55)) * gesture_strength
            lean = (-18 if self.view == "back" else 22 if self.view == "profile" else 14) * k
            torso = Pose(torso.x, torso.y + drop, torso.angle).attach(0, 0, lean)
            head_angle -= lean * 0.4
        elif name == "ajoelhar":
            drop = 0.44 * self.legs * k
            lean = (-6 if self.view == "back" else 8) * k
            torso = Pose(torso.x, torso.y + drop, torso.angle).attach(0, 0, lean)
            head_angle -= lean * 0.5
        elif name == "agachar":
            base_frac = 0.44 if self.stance == "agachado" else 1.0
            target_frac = 0.40
            if has_next and progress > 0.65:
                u = ease((progress - 0.65) / 0.35)
                target_frac = 0.40 + (0.36 - 0.40) * u
            drop = max(0.0, base_frac - target_frac) * self.legs * k
            x_shift = (-10.0 if self.view == "profile" else -5.0 if self.view == "three_quarter" else 0.0) * k
            lean = (-16 if self.view == "back" else 34 if self.view == "profile" else 14 if self.view == "three_quarter" else 0) * k
            torso = Pose(torso.x + x_shift, torso.y + drop, torso.angle).attach(0, 0, lean)
            head_angle += (-16.0 if self.view == "profile" else -6.0 if self.view == "three_quarter" else 8.0 if self.view == "back" else 4.0) * k
        elif name == "segurar_perna":
            if eff_stance == "sentado":
                lean = (-6 if self.view == "back" else 8 if self.view == "profile" else 4) * k
                torso = Pose(torso.x, torso.y + 4 * k, torso.angle).attach(0, 0, lean)
                head_angle += (-8 if self.view == "back" else 12) * k
            else:
                lean = (-8 if self.view == "back" else 10) * k
                torso = Pose(torso.x, torso.y + 10 * k, torso.angle).attach(0, 0, lean)
                head_angle += (-6 if self.view == "back" else 12) * k
        elif name == "erguer_celular":
            head_angle += (-6 if self.view == "back" else 8 if self.view == "profile" else 5) * k
        elif name in ("despejar_po", "mexer_copo"):
            lean = (-4 if self.view == "back" else 5 if self.view == "profile" else 2) * k
            torso = torso.attach(0, 0, lean)
            head_angle += (-6 if self.view == "back" else 7) * k
        elif name == "amarrar_tenis":
            if eff_stance == "sentado":
                if self.view == "profile":
                    torso = Pose(torso.x + 8 * k, torso.y + 24 * k, torso.angle).attach(0, 0, 46.0 * k)
                    head_angle += 14.0 * k
                elif self.view == "three_quarter":
                    torso = Pose(torso.x + 3 * k, torso.y + 22 * k, torso.angle).attach(0, 0, 16.0 * k)
                    head_angle += 14.0 * k
                elif self.view == "back":
                    torso = Pose(torso.x, torso.y + 18 * k, torso.angle).attach(0, 0, -14.0 * k)
                    head_angle -= 10.0 * k
                else:
                    torso = Pose(torso.x, torso.y + 24 * k, torso.angle)
                    head_angle += 12.0 * k
            else:
                base_frac = 0.44 if self.stance == "agachado" else 1.0
                drop = max(0.0, base_frac - 0.42) * self.legs * k
                lean = (-16 if self.view == "back" else 42 if self.view == "profile" else 18 if self.view == "three_quarter" else 0) * k
                torso = Pose(torso.x, torso.y + drop, torso.angle).attach(0, 0, lean)
                head_angle += (-10 if self.view == "back" else 14) * k
        elif name == "levantar_objeto":
            lift_k = ease(min(1.0, progress / 0.72)) if has_prev else ease(max(0.0, (progress - 0.15) / 0.65))
            start_drop = 0.64 if has_prev else 0.36
            drop = (start_drop - (start_drop - (0.0 if has_prev else 0.12)) * lift_k) * self.legs * k
            lean_base = -10 if self.view == "back" else (14 - 8 * lift_k) if self.view == "profile" else (7 - 4 * lift_k) if self.view == "three_quarter" else 0.0
            lean = lean_base * k
            torso = Pose(torso.x, torso.y + drop, torso.angle).attach(0, 0, lean)
            head_angle -= lean * 0.5
        elif name == "segurar_corrimao":
            lean = (-4 if self.view == "back" else 4 if self.view == "profile" else 0) * k
            torso = torso.attach(0, 0, lean)
            head_angle += (-4 if self.view == "back" else 5) * k
        elif name == "pegar_objeto":
            dip = sin(pi * max(0.0, min(1.0, progress)))
            drop = 0.28 * self.legs * dip * gesture_strength
            lean = (-10 if self.view == "back" else 16) * dip * gesture_strength
            torso = Pose(torso.x, torso.y + drop, torso.angle).attach(0, 0, lean)
            head_angle -= lean * 0.4
        elif name in ("agarrar", "abrir_porta"):
            lean = (-7 if self.view == "back" else 7) * k
            torso = torso.attach(0, 0, lean)
            head_angle -= lean * 0.4
        elif name == "mao_queixo":
            head_angle += (-7 if self.view == "back" else -5 if self.view == "profile" else 7) * k
        elif name == "encolher_ombros":
            head_angle += (-5 if self.view == "back" else 5) * blend * gesture_strength
        else:
            head_angle += (-6 if self.view == "profile" else -8 if self.view == "back" else 8) * blend * gesture_strength
        return torso, head_angle

    def _driver_poses_at(self, time, sample_root=None):
        """Fast torso and head world poses at `time` (skips arm/leg IK) for deterministic secondary motion."""
        root = sample_root(time) if sample_root is not None else {k: tr.at(time) for k, tr in self.tracks.items()}
        sway = 0.0 if self.still else sin(tau * (time + self.phase) / 2.5)
        torso, head_angle = self._stance_torso_head(time, sway)
        mouth = self._mouth_at(time)
        head_angle += 3 * mouth
        sleep = self._action_at("sleep", time)
        if sleep and sleep.strength:
            # Eyes shut and the head resting on the neighbour's shoulder; a sleeper does not bob around.
            doze = min(1.0, sleep.strength) * ease((sleep.time + sleep.duration - time) / 0.25)
            head_angle = head_angle * (1 - doze) + 15.0 * doze
        shield = self.shield_amount(time)
        side = -1 if self.shield_hand == "left_hand" else 1
        if self.view == "back":
            side = -side
        if shield:
            torso = Pose(torso.x + side * 4 * shield, torso.y + 5 * shield, torso.angle + side * 2 * shield)
            head_angle -= side * 6 * shield
        name, progress, gesture_strength = self._active("gesture", time)
        guitar, strum, strum_strength = self._active("guitar", time)
        gk = None
        has_prev = False
        has_next = False
        if name in ("despejar_po", "mexer_copo", "agachar", "levantar_objeto", "segurar_corrimao"):
            gk, _, _, has_prev, has_next = self._gesture_blend(time, name, progress, gesture_strength)
        torso, head_angle = self._gesture_torso_head(
            torso, head_angle, name, progress, gesture_strength,
            k_override=gk, time=time, has_prev=has_prev, has_next=has_next,
        )
        if guitar:
            head_angle += 17 * sin(strum * pi) ** 2 * strum_strength
        walk = self._action_at("walk", time)
        if walk and walk.strength:
            torso = Pose(torso.x, torso.y + self._walk_hip_bob(time, walk), torso.angle)
            if walk.name == "correr":
                run_lean = 14.0 if self.view == "profile" else 7.0 if self.view == "three_quarter" else 0.0
                torso = torso.attach(0, 0, run_lean * walk.strength)
                head_angle -= run_lean * 0.55 * walk.strength
        head_act = self._action_at("head", time)
        if head_act and head_act.strength:
            hp = max(0.0, min(1.0, (time - head_act.time) / head_act.duration))
            if head_act.name == "cabecear":
                nod = (ease(hp / 0.72) if hp < 0.72 else (1.0 - ease((hp - 0.72) / 0.22))) * head_act.strength
                head_angle += 24.0 * nod
            else:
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
        torso, head_angle = self._stance_torso_head(time, sway)
        if self.stance == "deitado":
            expr_act = self._action_at("expression", time)
            awake = expr_act is not None and expr_act.strength > 0
            blink = 0.0 if awake else 1.0
        else:
            blink_time = (time + self.phase) % 3.15 - 1.05
            blink = 0.0 if self.still else ease(1 - abs(blink_time) / 0.11)

        name, progress, gesture_strength = self._active("gesture", time)
        guitar, strum, strum_strength = self._active("guitar", time)
        talking, speech_progress, speech_strength = self._active("speech", time)
        gesture = 0
        cheek_contact = 0.0
        brace_palm = 0.0
        mouth = max((track.at(time) for track in self.speech), default=0)
        if talking:
            pulse = abs(sin(tau * speech_progress * 3.4))
            mouth = max(mouth, min(1, pulse * speech_strength
                                  * ease(speech_progress / 0.1) * ease((1 - speech_progress) / 0.1)))
        head_angle += 3 * mouth
        sleep = self._action_at("sleep", time)
        if sleep and sleep.strength:
            # Eyes shut and the head resting on the neighbour's shoulder; a sleeper does not bob around.
            doze = min(1.0, sleep.strength) * ease((sleep.time + sleep.duration - time) / 0.25)
            blink = max(blink, doze)
            head_angle = head_angle * (1 - doze) + 15.0 * doze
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

        seat_base = self.shoulder_width if self.shoulder_width is not None else self.width
        seat = seat_base + 3
        if self.view == "profile":
            seat = seat_base * 0.14
            pick_shoulder = -seat_base * 0.12 if self.guitar else -seat_base * 0.10
            left = (4 + 2 * sway, -12.0)
            right = (-5 - 2 * sway, -14.0)
        elif self.view == "three_quarter":
            seat = seat_base * 0.86 + 2
            pick_shoulder = -seat - 2 if self.guitar else -seat * 0.88
            left = (10 + 2 * sway, 10.0)
            right = (-11 + 2 * sway, -12.0)
        elif self.view == "back":
            pick_shoulder = seat + 3 if self.guitar else seat
            left = (-7 - 1.5 * sway, -4.0)
            right = (7 - 1.5 * sway, 4.0)
        else:
            pick_shoulder = -seat - 3 if self.guitar else -seat
            left = (13 + 2 * sway, 13.0)
            right = (-14 + 2 * sway, -12.0)
        left_sx = pick_shoulder
        right_sx = -seat if self.view == "back" else seat
        shoulder_y = -self.torso + 19
        if self.view == "profile":
            # The far hand rests behind the near one; a little apart, it pokes out below the hem like bare skin.
            near = Pose(right_sx, shoulder_y, right[0]).attach(0, self.upper, right[1]).attach(0, self.lower)
            left = self._reach(near.x, near.y, left_sx, shoulder_y, bend=-1)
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
            stand_k, stand_push = self._stand_amount(time)
            idle_left, idle_right = left, right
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
            if stand_k > 0.0:
                left = self._blend_arm(left, idle_left, stand_k)
                right = self._blend_arm(right, idle_right, stand_k)
                if stand_push > 0.0 and self.view != "profile":
                    sign_b = 1 if self.view == "back" else -1
                    p_l = self._reach(sign_b * seat * 0.62, shoulder_y + self.upper * 1.35, left_sx, shoulder_y, bend=sign_b)
                    p_r = self._reach(-sign_b * seat * 0.62, shoulder_y + self.upper * 1.35, right_sx, shoulder_y, bend=-sign_b)
                    left = self._blend_arm(left, p_l, stand_push * 0.55)
                    right = self._blend_arm(right, p_r, stand_push * 0.55)
        elif self.stance == "agachado":
            if self.view == "profile":
                left = self._reach(38, shoulder_y + 62, left_sx, shoulder_y, bend=-1)
                right = self._reach(44, shoulder_y + 66, right_sx, shoulder_y, bend=-1)
            elif self.view == "back":
                left = self._reach(seat * 0.75, shoulder_y + 64, left_sx, shoulder_y, bend=1)
                right = self._reach(-seat * 0.75, shoulder_y + 64, right_sx, shoulder_y, bend=-1)
            else:
                left = self._reach(-seat * 0.75, shoulder_y + 64, left_sx, shoulder_y, bend=-1)
                right = self._reach(seat * 0.75, shoulder_y + 64, right_sx, shoulder_y, bend=1)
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
                # Keep the elbows outside the chest as the wrists rise. In profile
                # only the near arm comes forward; the far arm remains behind the torso.
                jaw_y = -self.torso - 20 * self.head_scale
                cheek = 32 * self.head_scale
                cheek_contact = k
                if self.view == "back":
                    left = self._blend_arm(left, self._reach(cheek, jaw_y, left_sx, shoulder_y, bend=-1), k)
                    right = self._blend_arm(right, self._reach(-cheek, jaw_y, right_sx, shoulder_y, bend=1), k)
                    head_angle += 4 * k
                elif self.view == "profile":
                    right = self._blend_arm(right, self._reach(cheek + 9, jaw_y, right_sx, shoulder_y, bend=-1), k)
                    head_angle -= 4 * k
                else:
                    left = self._blend_arm(left, self._reach(-cheek, jaw_y, left_sx, shoulder_y, bend=1), k)
                    right = self._blend_arm(right, self._reach(cheek, jaw_y, right_sx, shoulder_y, bend=-1), k)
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
            elif name == "apoiar":
                lean = self._brace_lean(k)
                torso = torso.attach(0, 0, lean)
                head_angle -= lean * .6
                outward = -1 if self.view == "back" else 1
                # Reach out from the supporting shoulder, with the palm almost upright.
                goal = self._reach(right_sx + outward * (self.upper + self.lower) * .86,
                                   shoulder_y + self.lower * .38, right_sx, shoulder_y, bend=-outward)
                right = self._blend_arm(right, goal, k)
                brace_palm = -outward * 48 * k
            elif name == "alcancar":
                # Arm forward and down, hand at counter height.
                if self.view == "profile":
                    goal = self._reach(78, shoulder_y + 58, right_sx, shoulder_y, bend=-1)
                elif self.view == "back":
                    goal = (22, 16)
                else:
                    goal = (-46, -14)
                right = tuple(r + (g - r) * k for r, g in zip(right, goal))
                head_angle += (10 if self.view == "profile" else 4) * k
            elif name == "puxar":
                lean = (12 if self.view == "back" else -12) * k
                torso = Pose(torso.x, torso.y + 8 * k, torso.angle).attach(0, 0, lean)
                head_angle -= lean * 0.5
                pull_phase = sin(pi * min(1.0, progress))
                if self.view == "profile":
                    tx = 80 - 24 * pull_phase
                    ty = shoulder_y + 22
                    left = self._blend_arm(left, self._reach(tx - 6, ty - 4, left_sx, shoulder_y, bend=-1), k)
                    right = self._blend_arm(right, self._reach(tx, ty, right_sx, shoulder_y, bend=-1), k)
                elif self.view == "back":
                    tx, ty = 20, shoulder_y + 20 - 10 * pull_phase
                    left = self._blend_arm(left, self._reach(tx + 12, ty, left_sx, shoulder_y, bend=1), k)
                    right = self._blend_arm(right, self._reach(-tx - 12, ty, right_sx, shoulder_y, bend=-1), k)
                else:
                    tx, ty = 32, shoulder_y + 26 - 10 * pull_phase
                    left = self._blend_arm(left, self._reach(-tx, ty, left_sx, shoulder_y, bend=-1), k)
                    right = self._blend_arm(right, self._reach(tx, ty, right_sx, shoulder_y, bend=1), k)
            elif name == "ser_puxado":
                lean = (-15 if self.view == "back" else 15) * k
                torso = Pose(torso.x + (10 if self.view != "back" else -10) * k, torso.y + 10 * k, torso.angle).attach(0, 0, lean)
                head_angle -= lean * 0.6
                if self.view == "profile":
                    left = self._blend_arm(left, self._reach(64, shoulder_y + 18, left_sx, shoulder_y, bend=-1), k)
                    right = self._blend_arm(right, self._reach(58, shoulder_y - 10, right_sx, shoulder_y, bend=-1), k)
                elif self.view == "back":
                    left = self._blend_arm(left, self._reach(seat + 28, shoulder_y + 12, left_sx, shoulder_y, bend=1), k)
                    right = self._blend_arm(right, self._reach(-seat - 28, shoulder_y + 20, right_sx, shoulder_y, bend=-1), k)
                else:
                    left = self._blend_arm(left, self._reach(-seat - 28, shoulder_y + 12, left_sx, shoulder_y, bend=-1), k)
                    right = self._blend_arm(right, self._reach(seat + 28, shoulder_y + 20, right_sx, shoulder_y, bend=1), k)
            elif name == "cair":
                drop = 0.56 * self.legs * ease(min(1.0, progress / 0.55)) * gesture_strength
                lean = (-18 if self.view == "back" else 22 if self.view == "profile" else 14) * k
                torso = Pose(torso.x, torso.y + drop, torso.angle).attach(0, 0, lean)
                head_angle -= lean * 0.4
                fall_y = max(shoulder_y + 42, -torso.y - 16)
                if self.view == "profile":
                    left = self._blend_arm(left, self._reach(62, fall_y, left_sx, shoulder_y, bend=-1), k)
                    right = self._blend_arm(right, self._reach(68, fall_y, right_sx, shoulder_y, bend=-1), k)
                elif self.view == "back":
                    left = self._blend_arm(left, self._reach(seat + 22, fall_y, left_sx, shoulder_y, bend=1), k)
                    right = self._blend_arm(right, self._reach(-seat - 22, fall_y, right_sx, shoulder_y, bend=-1), k)
                else:
                    left = self._blend_arm(left, self._reach(-seat - 22, fall_y, left_sx, shoulder_y, bend=-1), k)
                    right = self._blend_arm(right, self._reach(seat + 22, fall_y, right_sx, shoulder_y, bend=1), k)
            elif name == "ajoelhar":
                drop = 0.44 * self.legs * k
                lean = (-6 if self.view == "back" else 8) * k
                torso = Pose(torso.x, torso.y + drop, torso.angle).attach(0, 0, lean)
                head_angle -= lean * 0.5
                if self.view == "profile":
                    right = self._blend_arm(right, self._reach(46, shoulder_y + 52, right_sx, shoulder_y, bend=-1), k)
                    left = self._blend_arm(left, self._reach(42, shoulder_y + 50, left_sx, shoulder_y, bend=-1), k)
                elif self.view == "back":
                    right = self._blend_arm(right, self._reach(-seat * 0.75, shoulder_y + 54, right_sx, shoulder_y, bend=-1), k)
                    left = self._blend_arm(left, self._reach(seat * 0.75, shoulder_y + 54, left_sx, shoulder_y, bend=1), k)
                else:
                    right = self._blend_arm(right, self._reach(seat * 0.75, shoulder_y + 54, right_sx, shoulder_y, bend=1), k)
                    left = self._blend_arm(left, self._reach(-seat * 0.75, shoulder_y + 54, left_sx, shoulder_y, bend=-1), k)
            elif name == "agachar":
                gk, left_k, right_k, _, has_next_lift = self._gesture_blend(time, name, progress, gesture_strength)
                torso, head_angle = self._gesture_torso_head(
                    torso, head_angle, name, progress, gesture_strength,
                    k_override=gk, time=time, has_next=has_next_lift,
                )
                if self.view == "profile":
                    right = self._blend_arm(right, self._reach(50, shoulder_y + 84, right_sx, shoulder_y, bend=-1), right_k)
                    left = self._blend_arm(left, self._reach(40, shoulder_y + 64, left_sx, shoulder_y, bend=-1), left_k)
                elif self.view == "back":
                    r_x, l_x = -seat * 0.55, seat * 0.78
                    r_y, l_y = shoulder_y + 86, shoulder_y + 62
                    if has_next_lift and progress > 0.65:
                        u = ease((progress - 0.65) / 0.35)
                        r_x, l_x = r_x + (-30.0 - r_x) * u, l_x + (30.0 - l_x) * u
                        r_y = l_y = shoulder_y + 82
                    right = self._blend_arm(right, self._reach(r_x, r_y, right_sx, shoulder_y, bend=-1), right_k)
                    left = self._blend_arm(left, self._reach(l_x, l_y, left_sx, shoulder_y, bend=1), left_k)
                elif self.view == "three_quarter":
                    r_x, l_x = seat * 0.65, -seat * 0.75
                    r_y, l_y = shoulder_y + 84, shoulder_y + 62
                    if has_next_lift and progress > 0.65:
                        u = ease((progress - 0.65) / 0.35)
                        r_x, l_x = r_x + (30.0 - r_x) * u, l_x + (-30.0 - l_x) * u
                        r_y, l_y = r_y + (shoulder_y + 82 - r_y) * u, l_y + (shoulder_y + 82 - l_y) * u
                    right = self._blend_arm(right, self._reach(r_x, r_y, right_sx, shoulder_y, bend=1), right_k)
                    left = self._blend_arm(left, self._reach(l_x, l_y, left_sx, shoulder_y, bend=-1), left_k)
                else:
                    r_x, l_x = seat * 0.55, -seat * 0.78
                    r_y, l_y = shoulder_y + 86, shoulder_y + 62
                    if has_next_lift and progress > 0.65:
                        u = ease((progress - 0.65) / 0.35)
                        r_x, l_x = r_x + (30.0 - r_x) * u, l_x + (-30.0 - l_x) * u
                        r_y, l_y = r_y + (shoulder_y + 82 - r_y) * u, l_y + (shoulder_y + 82 - l_y) * u
                    right = self._blend_arm(right, self._reach(r_x, r_y, right_sx, shoulder_y, bend=1), right_k)
                    left = self._blend_arm(left, self._reach(l_x, l_y, left_sx, shoulder_y, bend=-1), left_k)
            elif name == "segurar_perna":
                torso, head_angle = self._gesture_torso_head(torso, head_angle, name, progress, gesture_strength, time=time)
                pull = 3.0 * sin(tau * progress * 2.5)
                if self.view == "profile":
                    left = self._blend_arm(left, self._reach(32, -5 + pull, left_sx, shoulder_y, bend=-1), k)
                    right = self._blend_arm(right, self._reach(40, -3 + pull, right_sx, shoulder_y, bend=-1), k)
                elif self.view == "back":
                    left = self._blend_arm(left, self._reach(-16, -2 + pull, left_sx, shoulder_y, bend=1), k)
                    right = self._blend_arm(right, self._reach(-34, 0 + pull, right_sx, shoulder_y, bend=-1), k)
                elif self.view == "three_quarter":
                    left = self._blend_arm(left, self._reach(24, -1 + pull, left_sx, shoulder_y, bend=-1), k)
                    right = self._blend_arm(right, self._reach(42, 1 + pull, right_sx, shoulder_y, bend=1), k)
                else:
                    left = self._blend_arm(left, self._reach(16, -1 + pull, left_sx, shoulder_y, bend=-1), k)
                    right = self._blend_arm(right, self._reach(34, 1 + pull, right_sx, shoulder_y, bend=1), k)
            elif name == "erguer_celular":
                torso, head_angle = self._gesture_torso_head(torso, head_angle, name, progress, gesture_strength)
                if self.view == "profile":
                    right = self._blend_arm(right, self._reach(52, -self.torso + 2, right_sx, shoulder_y, bend=-1), k)
                elif self.view == "back":
                    right = self._blend_arm(right, self._reach(-seat * 0.65, shoulder_y + 10, right_sx, shoulder_y, bend=-1), k)
                else:
                    right = self._blend_arm(right, self._reach(seat * 0.65, shoulder_y + 10, right_sx, shoulder_y, bend=1), k)
            elif name == "despejar_po":
                gk, left_k, right_k, _, has_next_stir = self._gesture_blend(time, name, progress, gesture_strength)
                torso, head_angle = self._gesture_torso_head(torso, head_angle, name, progress, gesture_strength, k_override=gk)
                pour = 0.5 - 0.5 * cos(tau * progress * 2.0)
                if self.view == "profile":
                    left = self._blend_arm(left, self._reach(66, shoulder_y + 42, left_sx, shoulder_y, bend=-1), left_k)
                    r_goal = self._reach(50 + 10 * pour, shoulder_y + 8 + 10 * pour, right_sx, shoulder_y, bend=-1)
                    if has_next_stir and progress > 0.72:
                        swap = ease((progress - 0.72) / 0.28)
                        r_mid = self._reach(68, shoulder_y + 22, right_sx, shoulder_y, bend=-1)
                        r_goal = (r_goal[0] + (r_mid[0] - r_goal[0]) * swap, r_goal[1] + (r_mid[1] - r_goal[1]) * swap)
                    right = self._blend_arm(right, r_goal, right_k)
                elif self.view == "back":
                    left = self._blend_arm(left, self._reach(16, shoulder_y + 48, left_sx, shoulder_y, bend=1), left_k)
                    r_goal = self._reach(-14 + 10 * pour, shoulder_y + 16 + 8 * pour, right_sx, shoulder_y, bend=-1)
                    if has_next_stir and progress > 0.72:
                        swap = ease((progress - 0.72) / 0.28)
                        r_mid = self._reach(-2, shoulder_y + 24, right_sx, shoulder_y, bend=-1)
                        r_goal = (r_goal[0] + (r_mid[0] - r_goal[0]) * swap, r_goal[1] + (r_mid[1] - r_goal[1]) * swap)
                    right = self._blend_arm(right, r_goal, right_k)
                else:
                    left = self._blend_arm(left, self._reach(-16, shoulder_y + 48, left_sx, shoulder_y, bend=-1), left_k)
                    r_goal = self._reach(14 - 10 * pour, shoulder_y + 16 + 8 * pour, right_sx, shoulder_y, bend=1)
                    if has_next_stir and progress > 0.72:
                        swap = ease((progress - 0.72) / 0.28)
                        r_mid = self._reach(1, shoulder_y + 24, right_sx, shoulder_y, bend=1)
                        r_goal = (r_goal[0] + (r_mid[0] - r_goal[0]) * swap, r_goal[1] + (r_mid[1] - r_goal[1]) * swap)
                    right = self._blend_arm(right, r_goal, right_k)
            elif name == "mexer_copo":
                gk, left_k, right_k, has_prev_pour, _ = self._gesture_blend(time, name, progress, gesture_strength)
                torso, head_angle = self._gesture_torso_head(torso, head_angle, name, progress, gesture_strength, k_override=gk)
                stir_x = 9.0 * cos(tau * progress * 4.0)
                stir_y = 4.5 * sin(tau * progress * 4.0)
                if self.view == "profile":
                    left = self._blend_arm(left, self._reach(66, shoulder_y + 42, left_sx, shoulder_y, bend=-1), left_k)
                    r_goal = self._reach(60 + stir_x * 0.8, shoulder_y + 22 + stir_y, right_sx, shoulder_y, bend=-1)
                    if has_prev_pour and progress < 0.16:
                        swap = ease(progress / 0.16)
                        r_mid = self._reach(68, shoulder_y + 22, right_sx, shoulder_y, bend=-1)
                        r_goal = (r_mid[0] + (r_goal[0] - r_mid[0]) * swap, r_mid[1] + (r_goal[1] - r_mid[1]) * swap)
                    right = self._blend_arm(right, r_goal, right_k)
                elif self.view == "back":
                    left = self._blend_arm(left, self._reach(16, shoulder_y + 48, left_sx, shoulder_y, bend=1), left_k)
                    r_goal = self._reach(8 - stir_x, shoulder_y + 24 + stir_y, right_sx, shoulder_y, bend=-1)
                    if has_prev_pour and progress < 0.16:
                        swap = ease(progress / 0.16)
                        r_mid = self._reach(-2, shoulder_y + 24, right_sx, shoulder_y, bend=-1)
                        r_goal = (r_mid[0] + (r_goal[0] - r_mid[0]) * swap, r_mid[1] + (r_goal[1] - r_mid[1]) * swap)
                    right = self._blend_arm(right, r_goal, right_k)
                else:
                    left = self._blend_arm(left, self._reach(-16, shoulder_y + 48, left_sx, shoulder_y, bend=-1), left_k)
                    r_goal = self._reach(-8 + stir_x, shoulder_y + 24 + stir_y, right_sx, shoulder_y, bend=1)
                    if has_prev_pour and progress < 0.16:
                        swap = ease(progress / 0.16)
                        r_mid = self._reach(1, shoulder_y + 24, right_sx, shoulder_y, bend=1)
                        r_goal = (r_mid[0] + (r_goal[0] - r_mid[0]) * swap, r_mid[1] + (r_goal[1] - r_mid[1]) * swap)
                    right = self._blend_arm(right, r_goal, right_k)
            elif name == "amarrar_tenis":
                eff_stance = self._effective_stance(time)
                torso, head_angle = self._gesture_torso_head(torso, head_angle, name, progress, gesture_strength, time=time)
                tie_x = 4.5 * sin(tau * progress * 3.5)
                tie_y = 2.0 * cos(tau * progress * 3.5)
                if self.view == "profile":
                    if eff_stance == "sentado":
                        segment = leg_segment(self.legs)
                        hip_x = torso.x + 4.0 * cos(radians(torso.angle)) - 4.0 * sin(radians(torso.angle))
                        lace_x = hip_x + segment * 0.90 + 2.0 - 6.0 * k + 8.0
                        lace_y = -21.0
                        left = self._blend_arm(left, self._reach_root(lace_x - 3.0 - tie_x, lace_y - 1.0 + tie_y, torso, left_sx, shoulder_y, bend=-1), k)
                        right = self._blend_arm(right, self._reach_root(lace_x + 2.0 + tie_x, lace_y + tie_y, torso, right_sx, shoulder_y, bend=-1), k)
                    else:
                        left = self._blend_arm(left, self._reach_root(12.0 - tie_x, -22.0 + tie_y, torso, left_sx, shoulder_y, bend=-1), k)
                        right = self._blend_arm(right, self._reach_root(18.0 + tie_x, -20.0 + tie_y, torso, right_sx, shoulder_y, bend=-1), k)
                elif self.view == "back":
                    lx, rx = (-10, -26) if eff_stance == "sentado" else (-8, -24)
                    left = self._blend_arm(left, self._reach(lx + tie_x, shoulder_y + 86, left_sx, shoulder_y, bend=1), k)
                    right = self._blend_arm(right, self._reach(rx - tie_x, shoulder_y + 84, right_sx, shoulder_y, bend=-1), k)
                elif self.view == "three_quarter":
                    lx, rx = (22, 38) if eff_stance == "sentado" else (12, 28)
                    ty = shoulder_y + (94 if eff_stance == "sentado" else 86)
                    left = self._blend_arm(left, self._reach(lx - tie_x, ty, left_sx, shoulder_y, bend=-1), k)
                    right = self._blend_arm(right, self._reach(rx + tie_x, ty - 2, right_sx, shoulder_y, bend=1), k)
                else:
                    lx, rx = (10, 26) if eff_stance == "sentado" else (8, 24)
                    left = self._blend_arm(left, self._reach(lx - tie_x, shoulder_y + 88, left_sx, shoulder_y, bend=-1), k)
                    right = self._blend_arm(right, self._reach(rx + tie_x, shoulder_y + 86, right_sx, shoulder_y, bend=1), k)
            elif name == "levantar_objeto":
                gk, left_k, right_k, has_prev_squat, _ = self._gesture_blend(time, name, progress, gesture_strength)
                torso, head_angle = self._gesture_torso_head(
                    torso, head_angle, name, progress, gesture_strength,
                    k_override=gk, time=time, has_prev=has_prev_squat,
                )
                lift_k = ease(min(1.0, progress / 0.72)) if has_prev_squat else ease(max(0.0, (progress - 0.15) / 0.65))
                grip_y = shoulder_y + (82 if has_prev_squat else 68) - (58 if has_prev_squat else 44) * lift_k
                if self.view == "profile":
                    left = self._blend_arm(left, self._reach(64, grip_y - 4, left_sx, shoulder_y, bend=-1), left_k)
                    right = self._blend_arm(right, self._reach(68, grip_y, right_sx, shoulder_y, bend=-1), right_k)
                elif self.view == "back":
                    left = self._blend_arm(left, self._reach(30, grip_y, left_sx, shoulder_y, bend=1), left_k)
                    right = self._blend_arm(right, self._reach(-30, grip_y, right_sx, shoulder_y, bend=-1), right_k)
                else:
                    left = self._blend_arm(left, self._reach(-30, grip_y, left_sx, shoulder_y, bend=-1), left_k)
                    right = self._blend_arm(right, self._reach(30, grip_y, right_sx, shoulder_y, bend=1), right_k)
            elif name == "segurar_corrimao":
                gk, left_k, right_k, _, _ = self._gesture_blend(time, name, progress, gesture_strength)
                torso, head_angle = self._gesture_torso_head(torso, head_angle, name, progress, gesture_strength, k_override=gk, time=time)
                if self.view == "profile":
                    left = self._blend_arm(left, self._reach(52, shoulder_y + 68, left_sx, shoulder_y, bend=-1), left_k)
                    right = self._blend_arm(right, self._reach(60, shoulder_y + 64, right_sx, shoulder_y, bend=-1), right_k)
                elif self.view == "back":
                    left = self._blend_arm(left, self._reach(22, shoulder_y + 78, left_sx, shoulder_y, bend=1), left_k)
                    right = self._blend_arm(right, self._reach(-22, shoulder_y + 56, right_sx, shoulder_y, bend=-1), right_k)
                elif self.view == "three_quarter":
                    left = self._blend_arm(left, self._reach(-14, shoulder_y + 76, left_sx, shoulder_y, bend=-1), left_k)
                    right = self._blend_arm(right, self._reach(24, shoulder_y + 58, right_sx, shoulder_y, bend=1), right_k)
                else:
                    left = self._blend_arm(left, self._reach(-22, shoulder_y + 78, left_sx, shoulder_y, bend=-1), left_k)
                    right = self._blend_arm(right, self._reach(22, shoulder_y + 56, right_sx, shoulder_y, bend=1), right_k)
            elif name == "pegar_objeto":
                dip = sin(pi * max(0.0, min(1.0, progress)))
                drop = 0.28 * self.legs * dip * gesture_strength
                lean = (-10 if self.view == "back" else 16) * dip * gesture_strength
                torso = Pose(torso.x, torso.y + drop, torso.angle).attach(0, 0, lean)
                head_angle -= lean * 0.4
                grip_y = shoulder_y + 30 + 44 * dip
                if self.view == "profile":
                    right = self._blend_arm(right, self._reach(72, grip_y, right_sx, shoulder_y, bend=-1), k)
                elif self.view == "back":
                    right = self._blend_arm(right, self._reach(-34, grip_y, right_sx, shoulder_y, bend=-1), k)
                else:
                    right = self._blend_arm(right, self._reach(34, grip_y, right_sx, shoulder_y, bend=1), k)
            elif name in ("agarrar", "abrir_porta"):
                lean = (-7 if self.view == "back" else 7) * k
                torso = torso.attach(0, 0, lean)
                head_angle -= lean * 0.4
                arc = 18 * sin(pi * progress) if name == "abrir_porta" else 0.0
                if self.view == "profile":
                    right = self._blend_arm(right, self._reach(76 - arc, shoulder_y + 26, right_sx, shoulder_y, bend=-1), k)
                    if name == "agarrar":
                        left = self._blend_arm(left, self._reach(70, shoulder_y + 22, left_sx, shoulder_y, bend=-1), k)
                elif self.view == "back":
                    right = self._blend_arm(right, self._reach(-36 + arc * 0.5, shoulder_y + 28, right_sx, shoulder_y, bend=-1), k)
                    if name == "agarrar":
                        left = self._blend_arm(left, self._reach(30, shoulder_y + 28, left_sx, shoulder_y, bend=1), k)
                else:
                    right = self._blend_arm(right, self._reach(36 - arc * 0.5, shoulder_y + 28, right_sx, shoulder_y, bend=1), k)
                    if name == "agarrar":
                        left = self._blend_arm(left, self._reach(-30, shoulder_y + 28, left_sx, shoulder_y, bend=-1), k)
            elif name == "tapa_orelha":
                # Hand swings outward and up directly to the side of the ear (no crossing the chest).
                ear_x = (16 if self.view == "profile" else -38 if self.view == "back" else 38) * self.head_scale
                ear_y = -self.torso - 32 * self.head_scale
                if progress < 0.35:
                    slap_k = ease(progress / 0.35) * 0.65
                elif progress < 0.52:
                    slap_k = 0.65 + 0.35 * ease((progress - 0.35) / 0.17)
                elif progress < 0.68:
                    slap_k = 1.0
                else:
                    slap_k = 1.0 - ease((progress - 0.68) / 0.32)
                slap_k *= gesture_strength
                bend_s = 1 if self.view == "back" else -1
                rest_h = Pose(right_sx, shoulder_y, right[0]).attach(0, self.upper, right[1]).attach(0, self.lower)
                arc_out = (-1 if self.view == "back" else 1) * 34.0 * sin(pi * min(1.0, slap_k))
                hx = rest_h.x + (ear_x - rest_h.x) * slap_k + arc_out
                hy = rest_h.y + (ear_y - rest_h.y) * slap_k
                right = self._reach(hx, hy, right_sx, shoulder_y, bend=bend_s)
                head_angle += (-6 if self.view == "back" else 5) * slap_k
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
            gesture = ease((blend * gesture_strength - 0.25) / 0.55) if name in ("acenar", "apontar", "tapa_orelha", "apoiar") else 0.0
        if guitar:
            head_angle += 17 * sin(strum * pi) ** 2 * strum_strength
        walk = self._action_at("walk", time)
        if walk and walk.strength and not name and not self.guitar:
            is_run = walk.name == "correr"
            period = 0.44 if is_run else 0.8
            amp = (38 if self.view == "profile" else 34) if is_run else (22 if self.view == "profile" else 19)
            phase_arg = tau * (time - walk.time + walk.offset) / period
            if self.view == "profile":
                # Contralateral arm swing: left leg strikes forward at phase=0 while left arm swings back (+angle).
                swing = amp * walk.strength * cos(phase_arg)
                elbow_bend = -68.0 if is_run else -14.0
                left = (4 + swing, -10.0 + elbow_bend * walk.strength)
                right = (-4 - swing, -10.0 + elbow_bend * walk.strength)
            elif self.view == "back":
                swing = (18 if is_run else 10) * walk.strength * sin(phase_arg)
                elbow_swing = 26 * walk.strength if is_run else 0
                left = (left[0] - swing, left[1] - elbow_swing)
                right = (right[0] + swing, right[1] + elbow_swing)
            else:
                swing = (18 if is_run else 10) * walk.strength * sin(phase_arg)
                elbow_swing = 26 * walk.strength if is_run else 0
                left = (left[0] + swing, left[1] + elbow_swing)
                right = (right[0] - swing, right[1] - elbow_swing)
        if walk and walk.strength:
            torso = Pose(torso.x, torso.y + self._walk_hip_bob(time, walk), torso.angle)
            if walk.name == "correr":
                run_lean = 14.0 if self.view == "profile" else 7.0 if self.view == "three_quarter" else 0.0
                torso = torso.attach(0, 0, run_lean * walk.strength)
                head_angle -= run_lean * 0.55 * walk.strength
        head_act = self._action_at("head", time)
        if head_act and head_act.strength:
            hp = max(0.0, min(1.0, (time - head_act.time) / head_act.duration))
            if head_act.name == "cabecear":
                nod = (ease(hp / 0.72) if hp < 0.72 else (1.0 - ease((hp - 0.72) / 0.22))) * head_act.strength
                head_angle += 24.0 * nod
            else:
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
        joints["pupils"] = joints["head"].attach(gx * self.head_scale, gy * self.head_scale)
        for s_name, offset, pair in (("left", left_sx, left), ("right", right_sx, right)):
            shoulder = torso.attach(offset, shoulder_y, pair[0])
            elbow = shoulder.attach(0, self.upper, pair[1])
            joints[f"{s_name}_arm"] = shoulder
            joints[f"{s_name}_forearm"] = elbow
            # Tip the palm toward the temple as it reaches the cheek. Leave hands
            # on a guitar and the occluded profile arm in their original pose.
            palm_turn = 0.0
            if not self.guitar and (self.view != "profile" or s_name == "right"):
                side = -1 if s_name == "left" else 1
                if self.view == "back":
                    side = -side
                palm_turn = side * WRIST_RANGE * cheek_contact
            if s_name == "right":
                palm_turn += brace_palm
            joints[f"{s_name}_hand"] = elbow.attach(0, self.lower, palm_turn)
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
        joints["mouth"] = joints["head"].attach(mouth_x * self.head_scale, -11 * self.head_scale)
        sweat = self._action_at("sweat", time)
        if sweat and sweat.strength:
            cycle = ((time - sweat.time) % 2.6) / 2.6
            sx = self.face_width * (0.46 if self.view == "profile" else 0.42 if self.view == "three_quarter" else 0.56)
            if self.view == "three_quarter":
                sx += 9.0
            sy = -36.0 + 44.0 * ease(min(1.0, cycle / 0.88))
            joints["sweat_drop"] = joints["head"].attach(sx * self.head_scale, sy * self.head_scale)
        else:
            joints["sweat_drop"] = joints["head"].attach(0, -28 * self.head_scale)
        return joints, blink, name, gesture, mouth

    def _brace_lean(self, amount):
        return (-16 if self.view == "back" else 16) * amount

    @staticmethod
    def _blend_arm(rest, goal, amount):
        # IK can represent the same orientation on either side of ±180°.
        # Blend the short arc so a lifted arm never rotates through the trunk.
        a, b = rest
        shoulder, elbow = goal
        delta = (shoulder - a + 180) % 360 - 180
        return a + amount * delta, b + amount * (elbow - b)

    def _reach(self, x, y, shoulder_x, shoulder_y, bend, hand_reach=0):
        dx, dy = x - shoulder_x, y - shoulder_y
        lower = self.lower + hand_reach
        return planar_angles(atan2(-dx, dy), hypot(dx, dy), self.upper, lower, bend, margin=0.01)

    def _reach_root(self, gx, gy, torso, shoulder_x, shoulder_y, bend, hand_reach=0):
        a = radians(torso.angle)
        ca, sa = cos(a), sin(a)
        dx, dy = gx - torso.x, gy - torso.y
        return self._reach(dx * ca + dy * sa, -dx * sa + dy * ca, shoulder_x, shoulder_y, bend, hand_reach=hand_reach)

    def _walk_hip_bob(self, time, action):
        """Subtle double-frequency vertical pelvic bob: highest over mid-stance, lowest at double-support."""
        if action is None or not action.strength or self.view == "front":
            return 0.0
        is_run = action.name == "correr"
        period = 0.44 if is_run else 0.8
        scale_h = self.legs / 139.0
        elapsed = time - (action.time - action.offset)
        phase = (elapsed / period) % 1.0
        crest = 0.5 * (1.0 + cos(2.0 * tau * (phase - 0.025)))
        if self.view == "profile":
            lo = -3.0 if is_run else -1.5
            span = (8.5 if is_run else 3.0) * scale_h
        else:
            lo = -1.6 if is_run else -0.8
            span = (5.5 if is_run else 2.2) * scale_h
        return (lo + span * crest) * action.strength

    def walking_joints(self, time, action, root, sample_root):
        """Place the supported foot in world space and solve each leg back to the hip."""
        is_run = action.name == "correr"
        period = 0.44 if is_run else 0.8
        half_leg = leg_segment(self.legs)
        scale_h = self.legs / 139.0
        hip_bob = self._walk_hip_bob(time, action)
        if self.view == "profile":
            elapsed = time - (action.time - action.offset)
            stride = (36.0 if is_run else 26.0) * scale_h * action.strength
            lift_amp = (28.0 if is_run else 8.5) * scale_h * action.strength
            stance_frac = 0.34 if is_run else 0.55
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

    def braced_legs(self, torso, *, lift_right=0.0):
        """Keep the ankles planted under the hips and foreshorten the legs when the hips drop."""
        segment = leg_segment(self.legs)
        joints = {}
        if self.view == "profile":
            for name, hx, fx in (("left", -4.0, -5.0), ("right", 4.0, 6.0)):
                hip = torso.attach(hx, 4)
                if name == "right" and lift_right > 0.0:
                    thigh_angle = -108.0 * lift_right
                    thigh = Pose(hip.x, hip.y, thigh_angle)
                    knee = thigh.attach(0, segment)
                    shin_angle = -18.0 * lift_right
                    shin = Pose(knee.x, knee.y, shin_angle)
                    foot = shin.attach(0, segment)
                    joints[f"{name}_thigh"] = thigh
                    joints[f"{name}_shin"] = shin
                    joints[f"{name}_foot"] = Pose(foot.x, foot.y, -15.0 * lift_right)
                    continue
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

    def seated_profile_legs(self, torso, *, lift_right=0.0, tie_right=0.0):
        """Profile sitting: thighs extend forward along +x, shins drop vertically to planted feet."""
        segment = leg_segment(self.legs)
        joints = {}
        for name, hx in (("left", -3.0), ("right", 4.0)):
            hip = torso.attach(hx, 4)
            if name == "right" and lift_right > 0.0:
                knee_x = hip.x + segment * (0.90 - 0.05 * lift_right)
                knee_y = hip.y + 5.0 - segment * 0.44 * lift_right
                thigh_angle = degrees(atan2(-(knee_x - hip.x), knee_y - hip.y))
                thigh = Pose(hip.x, hip.y, thigh_angle)
                knee = thigh.attach(0, segment)
                rest_foot = Pose(knee.x + 2.0, -10.0, 0.0)
                rest_shin_angle = degrees(atan2(-(rest_foot.x - knee.x), rest_foot.y - knee.y))
                shin_angle = rest_shin_angle * (1.0 - lift_right) + (-26.0) * lift_right
                shin = Pose(knee.x, knee.y, shin_angle)
                foot = shin.attach(0, segment)
                if lift_right < 0.99:
                    fx = rest_foot.x * (1.0 - lift_right) + foot.x * lift_right
                    fy = rest_foot.y * (1.0 - lift_right) + foot.y * lift_right
                    foot = Pose(fx, fy, -14.0 * lift_right)
                else:
                    foot = Pose(foot.x, foot.y, -14.0 * lift_right)
                joints[f"{name}_thigh"] = thigh
                joints[f"{name}_shin"] = shin
                joints[f"{name}_foot"] = foot
                continue
            knee_x = hip.x + segment * 0.90
            knee_y = hip.y + 5.0 - (2.0 * tie_right if name == "right" else 0.0)
            thigh_angle = degrees(atan2(-(knee_x - hip.x), knee_y - hip.y))
            thigh = Pose(hip.x, hip.y, thigh_angle)
            knee = thigh.attach(0, segment)
            foot_x = knee.x + 2.0 - (6.0 * tie_right if name == "right" else 0.0)
            foot_y = -10.0
            foot = Pose(foot_x, foot_y, 0.0)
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
        _, g_prog, g_str = self._active("gesture", time)
        gesture_k = ease(g_prog / 0.25) * ease((1 - g_prog) / 0.25) * g_str if name else 0.0
        walk = self._action_at("walk", time)
        walking = walk is not None and walk.strength and root["scale"]
        if walking:
            if sample_root is None:
                def sample_root(moment):
                    return {key: track.at(moment) for key, track in self.tracks.items()}
            joints.update(self.walking_joints(time, walk, root, sample_root))
        has_shield = bool(self.actions.get("shield"))
        stand_k, _ = self._stand_amount(time)
        eff_stance = self._effective_stance(time)
        standing_transition = self.stance == "sentado" and 0.02 < stand_k < 0.98
        squat_sprite = (
            not walking
            and self.view != "profile"
            and not has_shield
            and (
                eff_stance == "agachado"
                or (
                    eff_stance in ("idle", "guard")
                    and gesture_k >= 0.30
                    and (
                        name in ("agachar", "amarrar_tenis")
                        or (name == "levantar_objeto" and joints["torso"].y > -0.68 * self.legs)
                    )
                )
            )
        )
        seated_hold_sprite = (
            not walking
            and eff_stance == "sentado"
            and not standing_transition
            and self.view != "profile"
            and not has_shield
            and name == "segurar_perna"
            and gesture_k >= 0.25
        )
        seated_tie_sprite = (
            not walking
            and eff_stance == "sentado"
            and not standing_transition
            and self.view != "profile"
            and not has_shield
            and name == "amarrar_tenis"
            and gesture_k >= 0.25
        )
        seated_sprite = (
            not walking
            and eff_stance == "sentado"
            and not standing_transition
            and self.view != "profile"
            and not has_shield
            and not seated_hold_sprite
            and not seated_tie_sprite
        )
        support = eff_stance in ("idle", "guard") and any(
            action.name in PHYSICAL_LEG_ACTIONS for action in self.actions.get("gesture", ())
        )
        articulated_legs = (
            standing_transition
            or (support and not squat_sprite)
            or walking
            or has_shield
            or eff_stance == "deitado"
            or (eff_stance in ("sentado", "agachado") and self.view == "profile")
        )
        if not walking:
            if eff_stance == "deitado":
                joints.update(self.lying_legs(joints["torso"]))
            elif standing_transition:
                joints.update(self.braced_legs(joints["torso"]))
            elif eff_stance == "sentado" and self.view == "profile":
                joints.update(
                    self.seated_profile_legs(
                        joints["torso"],
                        lift_right=gesture_k if name == "segurar_perna" else 0.0,
                        tie_right=gesture_k if name == "amarrar_tenis" else 0.0,
                    )
                )
            elif (support and not squat_sprite) or has_shield or (eff_stance == "agachado" and self.view == "profile"):
                joints.update(
                    self.braced_legs(
                        joints["torso"],
                        lift_right=gesture_k if name == "segurar_perna" else 0.0,
                    )
                )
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
        head_joints = {"head", "pupils", "mouth", "hair_front", "hair_back", "hood_front", "hood_back", "sweat_drop"}
        parts = self.parts
        if name in (
            "maos_rosto", "apoiar", "segurar_perna", "erguer_celular", "despejar_po", "mexer_copo",
            "amarrar_tenis", "agachar", "levantar_objeto", "segurar_corrimao",
        ) and self.view != "back":
            # Composite complete chains in front. Moving just the palms across the
            # face leaves them detached when the arms are occluded by the torso.
            if name in (
                "maos_rosto", "segurar_perna", "despejar_po", "mexer_copo",
                "amarrar_tenis", "agachar", "levantar_objeto", "segurar_corrimao",
            ) and self.view != "profile":
                near_sides = ("left", "right")
            else:
                near_sides = ("right",)
            front_joints = {f"{side}_{joint}" for side in near_sides for joint in ("arm", "forearm", "hand", "hand_item")}
            promoted = tuple(part for part in parts if part.joint in front_joints)
            parts = tuple(part for part in parts if part.joint not in front_joints) + promoted
        for part in parts:
            opacity, scale = root["opacity"], root["scale"]
            if (
                (part.visibility == "walking" and not articulated_legs)
                or (part.visibility == "seated" and not seated_sprite)
                or (part.visibility == "seated_hold_leg" and not seated_hold_sprite)
                or (part.visibility == "seated_tie_leg" and not seated_tie_sprite)
                or (part.visibility == "squat" and not squat_sprite)
                or (
                    part.visibility == "standing"
                    and (articulated_legs or seated_sprite or seated_hold_sprite or seated_tie_sprite or squat_sprite)
                )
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
            elif part.visibility in ("acenar", "apontar"):
                opacity *= gesture if (name == part.visibility or (part.visibility == "acenar" and name in ("tapa_orelha", "apoiar"))) else 0
            elif part.visibility == "smile":
                opacity *= (1 - focus) * (1 - expr_strength) * (1 - ease(mouth / 0.25))
            elif part.visibility == "speaking":
                opacity *= ease(mouth / 0.25)
                scale *= 0.45 + 0.55 * mouth
            if opacity == 0:
                continue
            if part.joint in head_joints:
                scale *= self.head_scale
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
            "head": joints["head"].attach(0, -45 * self.head_scale),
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
    pants_style = _choice(style, "pants_style", "straight", PANTS_STYLES, style_label)
    shoe_style = _choice(style, "shoe_style", "classic", SHOE_STYLES, style_label)
    height = _number(style.get("height", 1), f"{style_label}.height", 0.55, 1.3)
    proportions = _object(style.get("proportions", {}), f"{style_label}.proportions")
    leg_ratio = _number(proportions.get("leg_ratio", 1.0), f"{style_label}.proportions.leg_ratio", 0.88, 1.12)
    shoulder_scale = _number(proportions.get("shoulder_scale", 1.0), f"{style_label}.proportions.shoulder_scale", 0.84, 1.18)
    waist_scale = _number(proportions.get("waist_scale", 1.0), f"{style_label}.proportions.waist_scale", 0.78, 1.18)
    hip_scale = _number(proportions.get("hip_scale", 1.0), f"{style_label}.proportions.hip_scale", 0.84, 1.18)
    arm_scale = _number(proportions.get("arm_scale", 1.0), f"{style_label}.proportions.arm_scale", 0.85, 1.18)
    head_scale = _number(proportions.get("head_scale", 1.0), f"{style_label}.proportions.head_scale", 0.72, 1.15)
    accessories = style.get("accessories", [])
    if not isinstance(accessories, list) or any(item not in ACCESSORIES for item in accessories):
        raise SceneError(f"{style_label}.accessories aceita {', '.join(ACCESSORIES)}.")
    if "beard" in accessories or "long_beard" in accessories:
        inferred = "masculine"
    elif outfit in ("dress", "nightgown") or "earrings" in accessories or hairstyle in ("long", "bob", "pixie", "messy_bun", "braids"):
        inferred = "feminine"
    else:
        inferred = "neutral"
    body = _choice(style, "body", inferred, BODIES, style_label)
    view = _choice(style, "view", "front", VIEWS, style_label)
    ground_shadow = style.get("ground_shadow", True)
    if type(ground_shadow) is not bool:
        raise SceneError(f"{style_label}.ground_shadow deve ser booleano.")

    stance = _choice(data, "pose", "idle", ("idle", "guard", "sentado", "deitado", "agachado"), label)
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
    skin, hair, clothes, pants, accent, eyes, lips, cloak_color, shoes_color = palette.values()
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
    base_total = 241.0 * height
    leg_length = 139.0 * height * leg_ratio
    torso_length = base_total - leg_length
    upper_length, lower_length = 48 * height, 44 * height
    body_sh = 1.06 if body == "masculine" else 0.91 if body == "feminine" else 1.0
    body_wa = 0.80 if body == "masculine" else 0.69 if body == "feminine" else 0.80
    body_hp = 0.88 if body == "masculine" else 0.96 if body == "feminine" else 0.92
    shoulder_width = width * body_sh * shoulder_scale
    waist_width = width * body_wa * waist_scale
    hip_width = width * body_hp * hip_scale
    face_width = {"oval": 39, "round": 44, "square": 42}[face]
    face_art, eye_art, closed_art, glasses, smile, speaking, pupils_art, hair_front_art, earrings_art = art.head(
        hairstyle, face, skin, hair, eyes, lips, accessories, body, view=view, separate_layers=True
    )
    neck = 14 if body == "masculine" else 11 if body == "feminine" else 12
    thickness = (12 + (width - 32) / 8) * arm_scale
    hand_color = "#f2efe9" if outfit == "clown" else skin
    upper = art.arm(
        upper_length,
        thickness,
        skin if outfit in ("dress", "tank", "nightgown") else clothes,
        None if outfit in ("tank", "nightgown") else accent,
    )
    forearm = art.arm(lower_length, thickness - 2, skin)
    hand = art.hand(hand_color, view=view)
    torso = art.torso(
        width, torso_length, outfit, clothes, skin, accent, neck, view=view,
        body=body, shoulder_width=shoulder_width, waist_width=waist_width, hip_width=hip_width,
    )
    if outfit == "jacket":
        upper = art.arm(upper_length, thickness, clothes)
        forearm = art.arm(lower_length, thickness - 1, clothes, accent)
    elif outfit == "clown":
        upper = art.arm(upper_length, thickness, clothes)
        forearm = art.arm(lower_length, thickness - 1, clothes, "#f2efe9")
    elif outfit == "pajamas":
        upper = art.arm(upper_length, thickness, clothes)
        forearm = art.arm(lower_length, thickness - 1, clothes, "#fffdf7")
    elif outfit == "hoodie":
        upper = art.arm(upper_length, thickness + 1, clothes)
        forearm = art.arm(lower_length, thickness, clothes, accent)
    elif outfit == "sweater":
        rib_cuff = art.mix(clothes, "#000000", 0.16)
        upper = art.arm(upper_length, thickness + 0.5, clothes)
        forearm = art.arm(lower_length, thickness - 0.5, clothes, rib_cuff)
    elif outfit == "vest":
        shirt_cuff = art.mix(accent, "#000000", 0.14)
        upper = art.arm(upper_length, thickness, accent)
        forearm = art.arm(lower_length, thickness - 1, accent, shirt_cuff)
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
            # Over the hair, on the same layer as the ear it replaces.
            earrings_art = fantasy.elf_ears(face_width, skin, view=view) + earrings_art
        elif view == "back":
            face_art = fantasy.elf_ears(face_width, skin, view=view) + face_art
        elif view == "three_quarter":
            face_art = fantasy.elf_ears(face_width, skin, view=view) + face_art[2:]
        else:
            face_art = fantasy.elf_ears(face_width, skin, view=view) + face_art[4:]
    chin = {"oval": 17, "round": 24, "square": 31}[face]
    if "beard" in accessories or "long_beard" in accessories:
        face_art = face_art + fantasy.beard(face_width, hair, chin, long="long_beard" in accessories, view=view)
    if "stubble" in accessories:
        face_art = face_art + art.stubble(face_width, hair, chin, view=view)
    if "moustache" in accessories:
        face_art = face_art + art.moustache(face_width, hair, view=view)
    if "mole" in accessories:
        face_art = face_art + art.mole(face_width, view=view)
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
    if "flat_cap" in accessories:
        wizard_hat_art = wizard_hat_art + art.flat_cap(face_width, clothes, accent, view=view)
    if "wide_hat" in accessories:
        wizard_hat_art = wizard_hat_art + art.wide_hat(face_width, clothes, accent, view=view)
    if "messy_hair" in accessories:
        wizard_hat_art = wizard_hat_art + art.messy_tufts(face_width, hair, view=view)
    if "headset" in accessories:
        wizard_hat_art = wizard_hat_art + art.headset(face_width, accent, view=view)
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
    leg_art_kw = dict(
        pants_style=pants_style, shoe_color=shoes_color, shoe_style=shoe_style, hip_scale=hip_scale,
    )
    seated_art = (
        art.seated_legs(width, leg_length, outfit, pants, skin, accent, view=view, **leg_art_kw)
        if view != "profile" else []
    )
    seated_hold_art = (
        art.seated_hold_legs(width, leg_length, outfit, pants, skin, accent, view=view, **leg_art_kw)
        if view != "profile" else []
    )
    seated_tie_art = (
        art.seated_tie_legs(width, leg_length, outfit, pants, skin, accent, view=view, **leg_art_kw)
        if view != "profile" else []
    )
    squat_art = (
        art.squat_legs(width, leg_length, outfit, pants, skin, accent, view=view, **leg_art_kw)
        if view != "profile" else []
    )
    standing_art = art.legs(
        width, leg_length, outfit, pants, skin, accent, view=view, **leg_art_kw,
    )
    root_leg_layers = [
        ("root", standing_art, "standing"),
        ("root", seated_art, "seated"),
        ("root", seated_hold_art, "seated_hold_leg"),
        ("root", seated_tie_art, "seated_tie_leg"),
        ("root", squat_art, "squat"),
    ]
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
            *root_leg_layers,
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
            *root_leg_layers,
            ("guitar", art.guitar(view=view) if "guitar" in accessories else [], "always"),
            *(guitar_back_arm_layers if "guitar" in accessories else [
                ("left_forearm", forearm, "back_forearm_behind"),
                ("right_forearm", forearm, "back_forearm_behind"),
                ("left_hand", left_hand_layer, "back_forearm_behind"),
                ("right_hand", grip if "right_hand" in equipment else hand, "back_forearm_behind"),
            ]),
            ("torso", torso, "always"),
            ("torso", art.guitar_strap(width, torso_length) if "guitar" in accessories else [], "always"),
            *(([] if "guitar" in accessories else [
                ("left_arm", upper, "always"),
                ("right_arm", upper, "always"),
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
            *root_leg_layers,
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
    sleeveless_dress = outfit in ("dress", "nightgown")
    leg_color = skin if sleeveless_dress else clothes if outfit == "pajamas" else pants
    half_leg = leg_segment(leg_length)
    leg_mult = hip_scale * (1.10 if not sleeveless_dress and pants_style == "wide" else 1.06 if not sleeveless_dress and pants_style == "cargo" else 1.0)
    shin_mult = hip_scale * (1.12 if not sleeveless_dress and pants_style == "wide" else 0.85 if not sleeveless_dress and pants_style == "jogger" else 1.0)
    thigh = art.arm(half_leg, (12 + width * 0.11) * leg_mult, leg_color)
    shin = art.arm(half_leg, (10 + width * 0.09) * shin_mult, leg_color)
    shoes = {
        side: art.shoe(
            1 if (side == "left" and view == "back") else -1 if (side == "right" and view == "back") else (-1 if side == "left" else 1),
            accent, view=view, color=shoes_color, style=shoe_style,
        )
        for side in ("left", "right")
    }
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
        shoulder_width=shoulder_width, head_scale=head_scale,
    )
