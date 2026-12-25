"""Fantasy wardrobe for the configurable rig: robes, cloaks, hoods, hats, beards and hand equipment.

Every piece is drawn relative to the joint it rides on, using the same conventions as
``character_art``: the head origin is the neck, the torso origin is the hips, and hand
equipment is centred on the handle so the fist closes around it.
"""
from .character_art import GOLD, INK, contour, ellipse, mix

WOOD = "#7a5235"
WOOD_DARK = "#4a3124"
STEEL = "#b9c6d3"


def _mirror(side, *points):
    """Mirror x for every coordinate pair of each point (plain or bezier)."""
    return [tuple(v * side if i % 2 == 0 else v for i, v in enumerate(point)) for point in points]


# --- Robes -----------------------------------------------------------------------------------------

def robe_trim(width, length, accent, view="front"):
    """V collar and rune belt drawn over a dress torso to turn it into a mage's robe."""
    if view == "back":
        w, h = width, length
        return [
            contour(accent, (-20, -h + 4), (0, -h + 12), (20, -h + 4), weight=3.2),
            contour(INK, (-w * 0.80, -24), (w * 0.80, -24), (w * 0.82, -12), (-w * 0.82, -12)),
            contour(accent, (-w * 0.78, -22), (w * 0.78, -22), (w * 0.79, -14), (-w * 0.79, -14)),
            contour("#00000038", (-8, -22), (8, -22), (8, -14), (-8, -14)),
        ]
    w_scale = 0.58 if view == "profile" else 0.86 if view == "three_quarter" else 1.0
    w, h = width * w_scale, length
    shift = 4 if view == "profile" else 2 if view == "three_quarter" else 0
    return [
        contour(accent, (-20 * w_scale + shift, -h + 6), (-6 * w_scale + shift, -h + 40), (shift, -h + 46), weight=3.2),
        contour(accent, (20 * w_scale + shift, -h + 6), (6 * w_scale + shift, -h + 40), (shift, -h + 46), weight=3.2),
        contour(INK, (-w * 0.80, -24), (w * 0.80, -24), (w * 0.82, -12), (-w * 0.82, -12)),
        contour(accent, (-w * 0.78, -22), (w * 0.78, -22), (w * 0.79, -14), (-w * 0.79, -14)),
        contour(INK, (shift, -30), (8 + shift, -18), (shift, -6), (-8 + shift, -18)),
        contour("#9ff3ff", (shift, -26), (5 + shift, -18), (shift, -10), (-5 + shift, -18)),
        contour("#ffffff9a", (-1 + shift, -24), (-1 + shift, -16), weight=1.4),
    ]


def robe_skirt(width, legs, cloth, accent, view="front"):
    """Floor-length skirt hanging from the waist; the shoes peek out below the hem."""
    w_scale = 0.65 if view == "profile" else 0.88 if view == "three_quarter" else 1.0
    w, bottom = width * w_scale, legs - 16
    top = -22
    return [
        contour(INK, (-w * 0.86, top), (w * 0.86, top),
                (w * 1.02, bottom * 0.45, w * 1.30, bottom * 0.8, w * 1.36, bottom + 4),
                (w * 0.5, bottom + 12, -w * 0.5, bottom + 12, -w * 1.36, bottom + 4),
                (-w * 1.30, bottom * 0.8, -w * 1.02, bottom * 0.45, -w * 0.86, top)),
        contour(cloth, (-w * 0.82, top + 2), (w * 0.82, top + 2),
                (w * 0.98, bottom * 0.45, w * 1.26, bottom * 0.8, w * 1.31, bottom),
                (w * 0.5, bottom + 8, -w * 0.5, bottom + 8, -w * 1.31, bottom),
                (-w * 1.26, bottom * 0.8, -w * 0.98, bottom * 0.45, -w * 0.82, top + 2)),
        # Folds follow gravity: straight from the belt, opening toward the hem.
        *[contour("#00000030", (x * w * 0.3, top + 10), (x * w * 0.62, bottom + 2), weight=2.4)
          for x in (-1.4, -0.4, 0.6, 1.6)],
        contour("#ffffff30", (-w * 0.7, top + 8), (-w * 1.08, bottom - 4), weight=3),
        contour(accent, (-w * 1.30, bottom - 4), (-w * 0.5, bottom + 4, w * 0.5, bottom + 4, w * 1.30, bottom - 4),
                weight=3.2),
    ]


# --- Ranger ---------------------------------------------------------------------------------------

def ranger_trim(width, length, accent, view="front"):
    """Leather jerkin details: laced collar, belt with pouch and a quiver strap across the chest/back."""
    w, h = width, length
    leather = "#5a3b2a"
    if view == "back":
        return [
            # Diagonal quiver strap across the back
            contour(INK, (w * 0.90, -h + 20), (-w * 0.85, -26), (-w * 0.85, -16), (w * 0.90, -h + 32)),
            contour(leather, (w * 0.87, -h + 23), (-w * 0.82, -23), (-w * 0.82, -18), (w * 0.87, -h + 29)),
            *[ellipse(GOLD, (x - 2, y - 2, x + 2, y + 2)) for x, y in ((w * 0.3, -h + 42), (-w * 0.3, -h + 64))],
            contour(INK, (-w * 0.84, -18), (w * 0.84, -18), (w * 0.86, -6), (-w * 0.86, -6)),
            contour(leather, (-w * 0.81, -16), (w * 0.81, -16), (w * 0.83, -8), (-w * 0.83, -8)),
            contour(INK, (-w * 0.65, -9), (-w * 0.32, -9), (-w * 0.34, 10), (-w * 0.63, 10)),
            contour(leather, (-w * 0.62, -7), (-w * 0.35, -7), (-w * 0.37, 7), (-w * 0.60, 7)),
            contour(accent, (-14, -h + 4), (0, -h + 10), (14, -h + 4), weight=2.2),
        ]
    return [
        contour(INK, (-w * 0.95, -h + 22), (w * 0.85, -26), (w * 0.85, -16), (-w * 0.95, -h + 34)),
        contour(leather, (-w * 0.92, -h + 25), (w * 0.82, -23), (w * 0.82, -18), (-w * 0.92, -h + 31)),
        *[ellipse(GOLD, (x - 2, y - 2, x + 2, y + 2)) for x, y in ((-w * 0.3, -h + 44), (w * 0.3, -h + 64))],
        contour(INK, (-w * 0.84, -18), (w * 0.84, -18), (w * 0.86, -6), (-w * 0.86, -6)),
        contour(leather, (-w * 0.81, -16), (w * 0.81, -16), (w * 0.83, -8), (-w * 0.83, -8)),
        contour(INK, (-7, -17), (7, -17), (7, -7), (-7, -7)),
        contour(accent, (-4, -15), (4, -15), (4, -9), (-4, -9)),
        contour(INK, (w * 0.35, -9), (w * 0.70, -9), (w * 0.68, 10), (w * 0.37, 10)),
        contour(leather, (w * 0.38, -7), (w * 0.67, -7), (w * 0.65, 7), (w * 0.40, 7)),
        contour(accent, (-12, -h + 8), (0, -h + 20), (12, -h + 8), weight=2.2),
    ]


def cloak(width, length, legs, color, view="front"):
    """Cloak hanging from the shoulders behind the body, down to mid-shin."""
    w, h = width, length
    bottom = legs * 0.70
    if view == "profile":
        return [
            contour(INK, (-w * 0.65, -h + 8), (-w * 0.25, -h - 2, w * 0.35, -h + 4, w * 0.40, -h + 18),
                    (w * 0.15, bottom * 0.35, -w * 0.15, bottom * 0.75, -w * 0.20, bottom),
                    (-w * 0.90, bottom + 10), (-w * 1.55, bottom - 4),
                    (-w * 1.45, bottom * 0.65, -w * 1.05, bottom * 0.25, -w * 0.65, -h + 8)),
            contour(color, (-w * 0.60, -h + 10), (-w * 0.22, -h + 1, w * 0.30, -h + 6, w * 0.35, -h + 18),
                    (w * 0.10, bottom * 0.35, -w * 0.20, bottom * 0.75, -w * 0.24, bottom - 2),
                    (-w * 0.88, bottom + 6), (-w * 1.48, bottom - 6),
                    (-w * 1.38, bottom * 0.65, -w * 1.00, bottom * 0.25, -w * 0.60, -h + 10)),
            contour("#00000038", (-w * 0.45, -h + 26), (-w * 0.75, bottom * 0.55), (-w * 0.92, bottom - 6), weight=2.8),
            contour("#ffffff24", (-w * 0.62, -h + 24), (-w * 1.15, bottom * 0.55), (-w * 1.32, bottom - 8), weight=2.6),
        ]
    if view == "three_quarter":
        return [
            contour(INK, (-w - 14, -h + 10), (-w - 8, -h - 4, w * 0.5, -h - 4, w * 0.85, -h + 12),
                    (w * 0.85, bottom * 0.3, w * 0.92, bottom * 0.75, w * 0.95, bottom),
                    (w * 0.2, bottom + 12), (-w * 0.4, bottom + 10), (-w - 34, bottom),
                    (-w - 30, bottom * 0.75, -w - 20, bottom * 0.3, -w - 14, -h + 10)),
            contour(color, (-w - 10, -h + 11), (-w - 4, -h, w * 0.45, -h, w * 0.80, -h + 13),
                    (w * 0.80, bottom * 0.3, w * 0.87, bottom * 0.75, w * 0.90, bottom - 3),
                    (w * 0.2, bottom + 8), (-w * 0.4, bottom + 6), (-w - 29, bottom - 3),
                    (-w - 26, bottom * 0.75, -w - 16, bottom * 0.3, -w - 10, -h + 11)),
            contour("#00000034", (w * 0.55, -h + 30), (w * 0.65, bottom * 0.55), (w * 0.72, bottom - 5), weight=2.6),
            contour("#ffffff26", (-w - 10, -h + 30), (-w - 20, bottom * 0.55), (-w - 25, bottom - 4), weight=2.8),
        ]
    if view == "back":
        return [
            contour(INK, (-w - 12, -h + 10), (-w - 6, -h - 4, w + 6, -h - 4, w + 12, -h + 10),
                    (w + 20, bottom * 0.3, w + 34, bottom * 0.75, w + 38, bottom),
                    (w * 0.4, bottom + 14), (0, bottom + 6), (-w * 0.4, bottom + 14), (-w - 38, bottom),
                    (-w - 34, bottom * 0.75, -w - 20, bottom * 0.3, -w - 12, -h + 10)),
            contour(color, (-w - 8, -h + 11), (-w - 3, -h, w + 3, -h, w + 8, -h + 11),
                    (w + 16, bottom * 0.3, w + 30, bottom * 0.75, w + 33, bottom - 3),
                    (w * 0.4, bottom + 9), (0, bottom + 2), (-w * 0.4, bottom + 9), (-w - 33, bottom - 3),
                    (-w - 30, bottom * 0.75, -w - 16, bottom * 0.3, -w - 8, -h + 11)),
            contour("#00000038", (-w * 0.5, -h + 22), (-w * 0.65, bottom * 0.5), (-w * 0.72, bottom - 4), weight=2.8),
            contour("#00000038", (w * 0.5, -h + 22), (w * 0.65, bottom * 0.5), (w * 0.72, bottom - 4), weight=2.8),
            contour("#00000028", (0, -h + 16), (0, bottom - 2), weight=2.2),
            contour("#ffffff24", (-w - 8, -h + 24), (-w - 18, bottom * 0.5), (-w - 24, bottom - 6), weight=2.8),
        ]
    return [
        contour(INK, (-w - 12, -h + 10), (-w - 6, -h - 4, w + 6, -h - 4, w + 12, -h + 10),
                (w + 20, bottom * 0.3, w + 34, bottom * 0.75, w + 38, bottom),
                (w * 0.4, bottom + 14), (0, bottom + 6), (-w * 0.4, bottom + 14), (-w - 38, bottom),
                (-w - 34, bottom * 0.75, -w - 20, bottom * 0.3, -w - 12, -h + 10)),
        contour(color, (-w - 8, -h + 11), (-w - 3, -h, w + 3, -h, w + 8, -h + 11),
                (w + 16, bottom * 0.3, w + 30, bottom * 0.75, w + 33, bottom - 3),
                (w * 0.4, bottom + 9), (0, bottom + 2), (-w * 0.4, bottom + 9), (-w - 33, bottom - 3),
                (-w - 30, bottom * 0.75, -w - 16, bottom * 0.3, -w - 8, -h + 11)),
        contour("#00000038", (w + 10, -h + 30), (w + 24, bottom * 0.55), (w + 30, bottom - 4), weight=3),
        contour("#ffffff26", (-w - 10, -h + 30), (-w - 22, bottom * 0.55), (-w - 28, bottom - 4), weight=3),
    ]


# --- Head pieces ----------------------------------------------------------------------------------

def elf_ears(w, skin, view="front"):
    """Pointed ears replacing the round ones; tips sweep up and out, roots stay at cheek height."""
    if view == "profile":
        return [
            contour(INK, (-14, -30), (-34, -58), (-20, -22), (-12, -10), (-8, -14)),
            contour(skin, (-13, -28), (-29, -51), (-18, -22), (-11, -12), (-9, -16)),
            contour("#5a33404a", (-14, -26), (-22, -42), (-15, -20), weight=1.6),
        ]
    art = []
    sides = (-1,) if view == "three_quarter" else (-1, 1)
    for side in sides:
        art.append(contour(INK, *_mirror(side, (w - 6, -36), (w + 26, -66), (w + 12, -24), (w + 4, -8), (w - 6, -12))))
        art.append(contour(skin, *_mirror(side, (w - 3, -33), (w + 20, -58), (w + 9, -24), (w + 2, -11), (w - 4, -14))))
        ridge = "#3a213038" if view == "back" else "#5a33404a"
        art.append(contour(ridge, *_mirror(side, (w + 2, -30), (w + 13, -48), (w + 5, -22)), weight=1.6))
    return art


def wizard_hat(w, color, accent, view="front"):
    """Wide-brimmed pointed hat; the cone bends back behind the head like soft felt."""
    if view == "back":
        return [
            ellipse(INK, (-w - 34, -96, w + 34, -64)),
            ellipse(color, (-w - 30, -93, w + 30, -68)),
            contour("#00000038", (-w - 22, -82), (0, -88, 0, -88, w + 22, -82), weight=3),
            contour(INK, (-w + 2, -82), (-w + 10, -130, -10, -170, 22, -214),
                    (34, -224), (30, -196, 18, -150, w - 2, -82)),
            contour(color, (-w + 6, -84), (-w + 14, -130, -6, -168, 24, -208),
                    (29, -214), (26, -192, 15, -150, w - 6, -84)),
            contour("#00000028", (4, -98), (12, -138, 8, -172, 22, -206), weight=2.8),
            contour(INK, (-w + 3, -98), (w - 3, -98), (w - 2, -84), (-w + 2, -84)),
            contour(accent, (-w + 5, -96), (w - 5, -96), (w - 4, -86), (-w + 4, -86)),
        ]
    if view == "profile":
        return [
            ellipse(INK, (-w * 1.15, -94, w * 1.15, -66)),
            ellipse(color, (-w * 1.05, -91, w * 1.05, -70)),
            contour(INK, (-w * 0.72, -80), (-w * 0.60, -135, -w * 0.85, -178, -w * 0.35, -218),
                    (-w * 0.10, -224), (w * 0.15, -185, w * 0.35, -140, w * 0.60, -80)),
            contour(color, (-w * 0.62, -82), (-w * 0.50, -134, -w * 0.75, -176, -w * 0.30, -212),
                    (-w * 0.10, -214), (w * 0.10, -182, w * 0.28, -140, w * 0.50, -82)),
            contour(INK, (-w * 0.65, -97), (w * 0.58, -97), (w * 0.56, -84), (-w * 0.62, -84)),
            contour(accent, (-w * 0.61, -95), (w * 0.54, -95), (w * 0.52, -86), (-w * 0.58, -86)),
        ]
    return [
        ellipse(INK, (-w - 34, -96, w + 34, -66)),
        ellipse(color, (-w - 30, -93, w + 30, -70)),
        contour("#00000030", (-w - 26, -78), (0, -70, 0, -70, w + 26, -78), weight=3),
        contour(INK, (-w + 2, -82), (-w + 10, -130, -10, -170, 22, -214),
                (34, -224), (30, -196, 18, -150, w - 2, -82)),
        contour(color, (-w + 6, -84), (-w + 14, -130, -6, -168, 24, -208),
                (29, -214), (26, -192, 15, -150, w - 6, -84)),
        contour("#ffffff2c", (-w + 14, -96), (-w + 22, -130, -8, -160, 18, -200), weight=3),
        contour(INK, (-w + 3, -98), (w - 3, -98), (w - 2, -84), (-w + 2, -84)),
        contour(accent, (-w + 5, -96), (w - 5, -96), (w - 4, -86), (-w + 4, -86)),
        contour(GOLD, (8, -134), (11, -126), (19, -125), (13, -120), (15, -112), (8, -117),
                (1, -112), (3, -120), (-3, -125), (5, -126)),
        ellipse(GOLD, (-14, -156, -9, -151)),
        ellipse(GOLD, (12, -178, 16, -174)),
    ]


def hood_back(w, color, view="front"):
    """Hood fabric behind the head, with a soft point resting on the back."""
    if view == "back":
        return []
    if view == "profile":
        return [
            contour(INK, (-w * 1.12, -34), (-w * 1.25, -116, w * 0.60, -120, w * 0.66, -42),
                    (w * 0.50, -14), (-8, 12), (-w * 1.05, 16), (-w * 1.25, -6)),
            contour(color, (-w * 1.04, -34), (-w * 1.15, -111, w * 0.52, -115, w * 0.58, -42),
                    (w * 0.44, -14), (-8, 8), (-w * 0.96, 12), (-w * 1.15, -6)),
            contour("#0b0812c8", (w * 0.25, -46), (w * 0.62, -92, w * 0.72, -36, w * 0.62, -6), (w * 0.20, 4)),
        ]
    return [
        contour(INK, (-w - 16, -30), (-w - 22, -122, w + 22, -122, w + 16, -30),
                (w + 18, 0), (w + 4, 22), (-w - 4, 22), (-w - 18, 0)),
        contour(color, (-w - 12, -30), (-w - 17, -117, w + 17, -117, w + 12, -30),
                (w + 14, -2), (w + 1, 18), (-w - 1, 18), (-w - 14, -2)),
        # Dark hollow inside the hood: reads as cloth around the head, not as hair.
        contour("#0b0812c8", (-w - 3, -30), (-w - 5, -98, w + 5, -98, w + 3, -30),
                (w + 3, -14, w - 2, -2, w * 0.45, 6), (-w * 0.45, 6), (-w + 2, -2, -w - 3, -14, -w - 3, -30)),
    ]


def hood_front(w, color, lining, view="front"):
    """Hood rim framing the face: covers the hair and the top of the ears, leaves the face clear."""
    if view == "back":
        return [
            contour(INK, (-w - 16, -28), (-w - 22, -124, w + 22, -124, w + 16, -28),
                    (w + 18, 2), (w + 6, 22), (0, 28), (-w - 6, 22), (-w - 18, 2)),
            contour(color, (-w - 12, -28), (-w - 17, -119, w + 17, -119, w + 12, -28),
                    (w + 14, 0), (w + 3, 18), (0, 23), (-w - 3, 18), (-w - 14, 0)),
            contour("#00000038", (0, -116), (0, 20), weight=2.2),
            contour("#00000028", (-w * 0.55, -24), (-w * 0.35, -2), (-w * 0.15, 16), weight=2.2),
            contour("#00000028", (w * 0.55, -24), (w * 0.35, -2), (w * 0.15, 16), weight=2.2),
            contour("#ffffff24", (-w - 7, -42), (-w - 9, -82, -10, -96, 0, -98), weight=2.8),
            contour(lining, (-w - 5, 10), (0, 22), (w + 5, 10), weight=2.4),
        ]
    if view == "profile":
        return [
            contour(INK, (-w * 1.08, -32), (-w * 1.20, -118, w * 0.68, -122, w * 0.76, -46),
                    (w * 0.60, -46), (w * 0.54, -90, -w * 0.85, -88, -w * 0.82, -20),
                    (-w * 0.80, 6), (-w * 1.02, 10), (-w * 1.15, -10)),
            contour(color, (-w * 1.02, -32), (-w * 1.12, -112, w * 0.62, -116, w * 0.70, -46),
                    (w * 0.56, -46), (w * 0.50, -86, -w * 0.80, -84, -w * 0.78, -20),
                    (-w * 0.76, 4), (-w * 0.96, 6), (-w * 1.08, -10)),
            contour(lining, (w * 0.58, -46), (w * 0.52, -88, -10, -88, -18, -20), weight=3.0),
            contour(INK, (w * 0.30, 8), (w * 0.34, 22, w * 0.30, 32, w * 0.32, 42), weight=3.2),
            contour(lining, (w * 0.30, 8), (w * 0.34, 22, w * 0.30, 32, w * 0.32, 42), weight=1.6),
        ]
    outer = [(-w - 16, -24), (-w - 22, -124, w + 22, -124, w + 16, -24)]
    inner = [(w + 2, -26), (w + 4, -96, -w - 4, -96, -w - 2, -26)]
    return [
        contour(INK, *outer, (w + 16, -10), *inner, (-w - 16, -10)),
        contour(color, (-w - 12, -24), (-w - 18, -119, w + 18, -119, w + 12, -24),
                (w + 12, -14), (w + 5, -26), (w + 6, -92, -w - 6, -92, -w - 5, -26), (-w - 12, -14)),
        contour(lining, (w + 3, -28), (w + 4, -92, -w - 4, -92, -w - 3, -28), weight=3.2),
        contour("#ffffff2a", (-w - 8, -40), (-w - 9, -76, -12, -88, 8, -89), weight=3),
        # Cloth folds and the seam running over the top of the hood.
        contour("#00000038", (0, -96), (1, -90, 1, -86, 0, -81), weight=2.4),
        contour("#00000030", (w + 9, -34), (w + 11, -56, w + 8, -74, w - 2, -88), weight=2.4),
        contour("#00000024", (-w - 9, -44), (-w - 11, -64, -w - 6, -80, -w + 4, -90), weight=2.0),
        # Drawstrings hanging from the hood opening.
        contour(INK, (-15, 6), (-17, 18, -14, 28, -16, 40), weight=3.4),
        contour(lining, (-15, 6), (-17, 18, -14, 28, -16, 40), weight=1.8),
        contour(INK, (15, 6), (17, 18, 14, 28, 16, 38), weight=3.4),
        contour(lining, (15, 6), (17, 18, 14, 28, 16, 38), weight=1.8),
    ]


def beard(w, color, chin, *, long=False, view="front"):
    """Beard grows from the jaw line (cheeks to chin) and leaves the mouth visible."""
    if view == "back":
        return []
    tip = 92 if long else 46
    if view == "profile":
        # Follows the jaw from the sideburn to the chin, leaving the lips clear.
        shape = ((-w * 0.06, -34), (w * 0.10, -34), (w * 0.14, -22, w * 0.28, -17, w * 0.44, -18), (w * 0.58, -21, w * 0.72, -20, w * 0.80, -18),
                 (w * 0.88, -15, w * 0.84, -12.5, w * 0.76, -13), (w * 0.64, -14, w * 0.56, -11, w * 0.60, -7), (w * 0.68, -5, w * 0.76, -7, w * 0.80, -3),
                 (w * 0.90, tip * 0.35, w * 0.82, tip * 0.80, w * 0.58, tip), (w * 0.30, tip * 0.85, -w * 0.04, tip * 0.40, -w * 0.10, -4), (-w * 0.12, -16, -w * 0.10, -26, -w * 0.06, -34))
        return [
            contour(INK, *shape, weight=4.5),
            contour(color, *shape),
            contour("#ffffff20", (w * 0.10, -8), (w * 0.22, tip * 0.4, w * 0.36, tip * 0.6, w * 0.50, tip * 0.8), weight=1.8),
        ]
    shift = 9 if view == "three_quarter" else 0
    art = [
        contour(INK, (-w + 2, -36), (-w + 2, 0, -w * 0.5 + shift * 0.5, tip * 0.7, shift * 0.6, tip),
                (w * 0.5 + shift * 0.6, tip * 0.7, w - 2, 0, w - 2, -36),
                (w - 8, -34), (w - 10, -14, 16 + shift, -6, 12 + shift, -4),
                (-12 + shift, -4), (-16 + shift, -6, -w + 10, -14, -w + 8, -34)),
        contour(color, (-w + 5, -33), (-w + 5, -1, -w * 0.48 + shift * 0.5, tip * 0.66, shift * 0.6, tip - 4),
                (w * 0.48 + shift * 0.6, tip * 0.66, w - 5, -1, w - 5, -33),
                (w - 9, -31), (w - 12, -12, 15 + shift, -3, 11 + shift, -1),
                (-11 + shift, -1), (-15 + shift, -3, -w + 12, -12, -w + 9, -31)),
        # Mustache sits above the lips and tapers to the corners of the mouth.
        contour(INK, (-20 + shift, -10), (-12 + shift, -22, 12 + shift, -22, 20 + shift, -10),
                (12 + shift, -15, -12 + shift, -15, -20 + shift, -10)),
        contour(color, (-17 + shift, -11), (-10 + shift, -19, 10 + shift, -19, 17 + shift, -11),
                (10 + shift, -14, -10 + shift, -14, -17 + shift, -11)),
        *[contour("#00000026", (x + shift * 0.5, 6), (x * 0.8 + shift * 0.5, tip * 0.75), weight=2) for x in (-16, 0, 16)],
        contour("#ffffff3a", (-w + 10, -20), (-w + 12, tip * 0.4, -10 + shift * 0.5, tip * 0.75, -4 + shift * 0.5, tip - 8), weight=2.4),
    ]
    if long:
        for x in (-10, 10):
            art.extend([ellipse(INK, (x - 6, tip - 22, x + 6, tip - 12)),
                        ellipse(GOLD, (x - 4, tip - 20, x + 4, tip - 14))])
    return art


# --- Hand equipment (origin = centre of the handle) -----------------------------------------------

def staff(below, crystal, view="front"):
    """Wooden staff long enough to reach the ground from the fist; crystal held in a forked head."""
    top = 150
    if view == "profile":
        return [
            contour(INK, (-4.5, -top), (4.5, -top), (5.5, below), (-5.5, below)),
            contour(WOOD, (-2.5, -top + 2), (2.5, -top + 2), (3.5, below - 2), (-3.5, below - 2)),
            contour("#ffffff30", (1.2, -top + 6), (1.2, below - 8), weight=1.3),
            contour(INK, (-3, -top + 6), (-11, -top - 16), (-8, -top - 36), (-2, -top - 16)),
            contour(INK, (3, -top + 6), (11, -top - 14), (7, -top - 40), (2, -top - 16)),
            contour(WOOD_DARK, (-2, -top + 2), (-9, -top - 16), (-6, -top - 32), (-2, -top - 16)),
            contour(WOOD_DARK, (2, -top + 2), (9, -top - 14), (6, -top - 34), (2, -top - 16)),
            ellipse(crystal[:7] + "40", (-22, -top - 52, 22, -top)),
            contour(INK, (0, -top - 50), (8, -top - 26), (0, -top - 4), (-8, -top - 26)),
            contour(crystal, (0, -top - 45), (5.5, -top - 26), (0, -top - 8), (-5.5, -top - 26)),
            contour("#ffffffb0", (1.5, -top - 38), (3.0, -top - 26), weight=1.6),
            contour(GOLD, (-4.5, -8), (4.5, -8), weight=2.4),
            contour(GOLD, (-4.5, 18), (4.5, 18), weight=2.4),
        ]
    if view == "three_quarter":
        return [
            contour(INK, (-4.8, -top), (4.8, -top), (5.8, below), (-5.8, below)),
            contour(WOOD, (-2.8, -top + 2), (2.8, -top + 2), (3.8, below - 2), (-3.8, below - 2)),
            contour("#ffffff30", (0.8, -top + 6), (0.8, below - 8), weight=1.4),
            contour(INK, (-4, -top + 6), (-11, -top - 14), (-8, -top - 38), (-4, -top - 16)),
            contour(INK, (4, -top + 6), (16, -top - 14), (12, -top - 42), (6, -top - 16)),
            contour(WOOD_DARK, (-3, -top + 2), (-9, -top - 14), (-7, -top - 32), (-4, -top - 16)),
            contour(WOOD_DARK, (3, -top + 2), (13, -top - 14), (10, -top - 36), (5, -top - 16)),
            ellipse(crystal[:7] + "40", (-22, -top - 52, 26, -top)),
            contour(INK, (1, -top - 50), (10, -top - 26), (1, -top - 4), (-9, -top - 26)),
            contour(crystal, (1, -top - 45), (7.5, -top - 26), (1, -top - 8), (-6.5, -top - 26)),
            contour("#ffffffb0", (2, -top - 38), (4, -top - 26), weight=1.7),
            contour(GOLD, (-4.8, -8), (4.8, -8), weight=2.4),
            contour(GOLD, (-4.8, 18), (4.8, 18), weight=2.4),
        ]
    if view == "back":
        return [
            contour(INK, (-5, -top), (5, -top), (6, below), (-6, below)),
            contour(WOOD_DARK, (-3, -top + 2), (3, -top + 2), (4, below - 2), (-4, below - 2)),
            contour("#00000028", (1, -top + 6), (1, below - 8), weight=1.4),
            contour(INK, (-4, -top + 6), (-16, -top - 14), (-12, -top - 40), (-6, -top - 16)),
            contour(INK, (4, -top + 6), (16, -top - 14), (12, -top - 40), (6, -top - 16)),
            contour(WOOD_DARK, (-3, -top + 2), (-13, -top - 14), (-11, -top - 34), (-6, -top - 16)),
            contour(WOOD_DARK, (3, -top + 2), (13, -top - 14), (11, -top - 34), (6, -top - 16)),
            ellipse(crystal[:7] + "30", (-24, -top - 50, 24, -top - 2)),
            contour(INK, (0, -top - 50), (11, -top - 26), (0, -top - 4), (-11, -top - 26)),
            contour(mix(crystal, "#000000", 0.18), (0, -top - 45), (8, -top - 26), (0, -top - 8), (-8, -top - 26)),
            contour(GOLD, (-5, -8), (5, -8), weight=2.4),
            contour(GOLD, (-5, 18), (5, 18), weight=2.4),
        ]
    return [
        contour(INK, (-5, -top), (5, -top), (6, below), (-6, below)),
        contour(WOOD, (-3, -top + 2), (3, -top + 2), (4, below - 2), (-4, below - 2)),
        contour("#ffffff30", (-1, -top + 6), (-1, below - 8), weight=1.4),
        contour(INK, (-4, -top + 6), (-16, -top - 14), (-12, -top - 40), (-6, -top - 16)),
        contour(INK, (4, -top + 6), (16, -top - 14), (12, -top - 40), (6, -top - 16)),
        contour(WOOD_DARK, (-3, -top + 2), (-13, -top - 14), (-11, -top - 34), (-6, -top - 16)),
        contour(WOOD_DARK, (3, -top + 2), (13, -top - 14), (11, -top - 34), (6, -top - 16)),
        ellipse(crystal[:7] + "40", (-26, -top - 52, 26, -top)),
        contour(INK, (0, -top - 50), (11, -top - 26), (0, -top - 4), (-11, -top - 26)),
        contour(crystal, (0, -top - 45), (8, -top - 26), (0, -top - 8), (-8, -top - 26)),
        contour("#ffffffb0", (-2, -top - 38), (-4, -top - 26), weight=1.8),
        contour(GOLD, (-5, -8), (5, -8), weight=2.4),
        contour(GOLD, (-5, 18), (5, 18), weight=2.4),
    ]


def bow(side, string="#e9e1cf", view="front"):
    """Recurve longbow held at its grip; limbs bow away from the body and the braced string
    sits a hand's width from the grip, on the archer's side."""
    if view == "profile":
        # Facing +x: bow limbs curve forward (+x) and string sits behind (-x) toward the archer.
        brace = -18
        limb = ((0, -12), (14, -44, 10, -94, brace, -120))
        low = ((0, 12), (14, 44, 10, 94, brace, 120))
        return [
            contour(string, (brace, -120), (brace, 120), weight=1.4),
            contour(INK, *limb, weight=8), contour(INK, *low, weight=8),
            contour(WOOD, *limb, weight=5), contour(WOOD, *low, weight=5),
            contour("#ffffff40", (4, -22), (10, -50, 7, -80, -2, -102), weight=1.4),
            contour(INK, (-5, -14), (5, -14), (5, 14), (-5, 14)),
            contour("#6a4a3a", (-3, -12), (3, -12), (3, 12), (-3, 12)),
            ellipse(GOLD, (brace - 3, -123, brace + 3, -117)),
            ellipse(GOLD, (brace - 3, 117, brace + 3, 123)),
        ]
    if view == "three_quarter":
        o = 1 if side >= 0 else -1
        # In 3/4, limbs curve outward away from body with foreshortened depth and string on body side.
        brace = -o * 17
        limb = ((0, -12), (o * 8, -44, o * 5, -95, brace, -121))
        low = ((0, 12), (o * 8, 44, o * 5, 95, brace, 121))
        return [
            contour(string, (brace, -121), (brace, 121), weight=1.4),
            contour(INK, *limb, weight=8), contour(INK, *low, weight=8),
            contour(WOOD, *limb, weight=5), contour(WOOD, *low, weight=5),
            contour(INK, (-6, -14), (6, -14), (6, 14), (-6, 14)),
            contour("#6a4a3a", (-4, -12), (4, -12), (4, 12), (-4, 12)),
            ellipse(GOLD, (brace - 3, -124, brace + 3, -118)),
            ellipse(GOLD, (brace - 3, 118, brace + 3, 124)),
        ]
    o = side  # outward direction (away from the body)
    brace = -o * 22
    limb = ((0, -12), (o * 10, -44, o * 6, -96, brace, -122))
    low = ((0, 12), (o * 10, 44, o * 6, 96, brace, 122))
    wood_tone = WOOD_DARK if view == "back" else WOOD
    return [
        contour(string, (brace, -122), (brace, 122), weight=1.4),
        contour(INK, *limb, weight=8), contour(INK, *low, weight=8),
        contour(wood_tone, *limb, weight=5), contour(wood_tone, *low, weight=5),
        contour("#ffffff40", (o * 3, -22), (o * 7, -50, o * 4, -80, -o * 4, -104), weight=1.4),
        contour(INK, (-6, -14), (6, -14), (6, 14), (-6, 14)),
        contour("#6a4a3a", (-4, -12), (4, -12), (4, 12), (-4, 12)),
        ellipse(GOLD, (brace - 3, -125, brace + 3, -119)),
        ellipse(GOLD, (brace - 3, 119, brace + 3, 125)),
    ]


def axe(side, accent, view="front"):
    """Bearded war axe: the fist holds the haft low, the head points away from the body."""
    o = 1 if view == "profile" else side
    top = -86
    if view == "profile":
        return [
            contour(INK, (-4.5, top), (4.5, top), (5.5, 26), (-5.5, 26)),
            contour(WOOD, (-2.5, top + 2), (2.5, top + 2), (3.5, 24), (-3.5, 24)),
            ellipse(INK, (-6, 22, 6, 34)), ellipse(accent, (-4, 24, 4, 32)),
            contour(INK, (2, top + 2), (30, top - 10), (44, top + 8, 46, top + 36, 36, top + 54),
                    (22, top + 40), (2, top + 32)),
            contour(STEEL, (4, top + 5), (28, top - 5), (40, top + 10, 41, top + 34, 34, top + 48),
                    (21, top + 36), (4, top + 29)),
            contour("#ffffffa0", (31, top - 2), (39, top + 14, 39, top + 32, 34, top + 44), weight=2),
            contour(INK, (-2, top + 4), (-14, top + 10), (-14, top + 24), (-2, top + 28)),
            contour(accent, (-4.5, top + 34), (4.5, top + 34), weight=2.6),
        ]
    if view == "three_quarter":
        return [
            contour(INK, (-5, top), (5, top), (6, 26), (-6, 26)),
            contour(WOOD, (-3, top + 2), (3, top + 2), (4, 24), (-4, 24)),
            ellipse(INK, (-7, 22, 7, 34)), ellipse(accent, (-5, 24, 5, 32)),
            contour(INK, *_mirror(o, (2, top + 2), (24, top - 9), (35, top + 8, 36, top + 35, 28, top + 52),
                                  (18, top + 39), (2, top + 32))),
            contour(STEEL, *_mirror(o, (4, top + 5), (22, top - 4), (31, top + 10, 32, top + 33, 26, top + 46),
                                    (17, top + 35), (4, top + 29))),
            contour("#ffffffa0", *_mirror(o, (24, top - 2), (30, top + 14, 30, top + 31, 26, top + 42)), weight=2),
            contour(INK, *_mirror(o, (-2, top + 4), (-11, top + 10), (-11, top + 24), (-2, top + 28))),
            contour(accent, (-5, top + 34), (5, top + 34), weight=2.6),
        ]
    blade_fill = "#8e9fae" if view == "back" else STEEL
    haft_fill = WOOD_DARK if view == "back" else WOOD
    return [
        contour(INK, (-5, top), (5, top), (6, 26), (-6, 26)),
        contour(haft_fill, (-3, top + 2), (3, top + 2), (4, 24), (-4, 24)),
        ellipse(INK, (-7, 22, 7, 34)), ellipse(accent, (-5, 24, 5, 32)),
        contour(INK, *_mirror(o, (2, top + 2), (30, top - 10), (44, top + 8, 46, top + 36, 36, top + 54),
                              (22, top + 40), (2, top + 32))),
        contour(blade_fill, *_mirror(o, (4, top + 5), (28, top - 5), (40, top + 10, 41, top + 34, 34, top + 48),
                                     (21, top + 36), (4, top + 29))),
        contour("#ffffff68" if view == "back" else "#ffffffa0",
                *_mirror(o, (31, top - 2), (39, top + 14, 39, top + 32, 34, top + 44)), weight=2),
        contour(INK, *_mirror(o, (-2, top + 4), (-14, top + 10), (-14, top + 24), (-2, top + 28))),
        contour(accent, (-5, top + 34), (5, top + 34), weight=2.6),
    ]
