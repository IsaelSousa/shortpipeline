"""Fantasy wardrobe for the configurable rig: robes, cloaks, hoods, hats, beards and hand equipment.

Every piece is drawn relative to the joint it rides on, using the same conventions as
``character_art``: the head origin is the neck, the torso origin is the hips, and hand
equipment is centred on the handle so the fist closes around it.
"""
from .character_art import GOLD, INK, contour, ellipse

WOOD = "#7a5235"
WOOD_DARK = "#4a3124"
STEEL = "#b9c6d3"


def _mirror(side, *points):
    """Mirror x for every coordinate pair of each point (plain or bezier)."""
    return [tuple(v * side if i % 2 == 0 else v for i, v in enumerate(point)) for point in points]


# --- Robes -----------------------------------------------------------------------------------------

def robe_trim(width, length, accent):
    """V collar and rune belt drawn over a dress torso to turn it into a mage's robe."""
    w, h = width, length
    return [
        contour(accent, (-20, -h + 6), (-6, -h + 40), (0, -h + 46), weight=3.2),
        contour(accent, (20, -h + 6), (6, -h + 40), (0, -h + 46), weight=3.2),
        contour(INK, (-w * 0.80, -24), (w * 0.80, -24), (w * 0.82, -12), (-w * 0.82, -12)),
        contour(accent, (-w * 0.78, -22), (w * 0.78, -22), (w * 0.79, -14), (-w * 0.79, -14)),
        contour(INK, (0, -30), (8, -18), (0, -6), (-8, -18)),
        contour("#9ff3ff", (0, -26), (5, -18), (0, -10), (-5, -18)),
        contour("#ffffff9a", (-1, -24), (-1, -16), weight=1.4),
    ]


def robe_skirt(width, legs, cloth, accent):
    """Floor-length skirt hanging from the waist; the shoes peek out below the hem."""
    w, bottom = width, legs - 16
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

def ranger_trim(width, length, accent):
    """Leather jerkin details: laced collar, belt with pouch and a quiver strap across the chest."""
    w, h = width, length
    leather = "#5a3b2a"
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


def cloak(width, length, legs, color):
    """Cloak hanging from the shoulders behind the body, down to mid-shin."""
    w, h = width, length
    bottom = legs * 0.70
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

def elf_ears(w, skin):
    """Pointed ears replacing the round ones; tips sweep up and out, roots stay at cheek height."""
    art = []
    for side in (-1, 1):
        art.append(contour(INK, *_mirror(side, (w - 6, -36), (w + 26, -66), (w + 12, -24), (w + 4, -8), (w - 6, -12))))
        art.append(contour(skin, *_mirror(side, (w - 3, -33), (w + 20, -58), (w + 9, -24), (w + 2, -11), (w - 4, -14))))
        art.append(contour("#5a33404a", *_mirror(side, (w + 2, -30), (w + 13, -48), (w + 5, -22)), weight=1.6))
    return art


def wizard_hat(w, color, accent):
    """Wide-brimmed pointed hat; the cone bends back behind the head like soft felt."""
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


def hood_back(w, color):
    """Hood fabric behind the head, with a soft point resting on the back."""
    return [
        contour(INK, (-w - 16, -30), (-w - 22, -122, w + 22, -122, w + 16, -30),
                (w + 18, 0), (w + 4, 22), (-w - 4, 22), (-w - 18, 0)),
        contour(color, (-w - 12, -30), (-w - 17, -117, w + 17, -117, w + 12, -30),
                (w + 14, -2), (w + 1, 18), (-w - 1, 18), (-w - 14, -2)),
        # Dark hollow inside the hood: reads as cloth around the head, not as hair.
        contour("#0b0812c8", (-w - 3, -30), (-w - 5, -98, w + 5, -98, w + 3, -30),
                (w + 3, -14, w - 2, -2, w * 0.45, 6), (-w * 0.45, 6), (-w + 2, -2, -w - 3, -14, -w - 3, -30)),
    ]


def hood_front(w, color, lining):
    """Hood rim framing the face: covers the hair and the top of the ears, leaves the face clear."""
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


def beard(w, color, chin, *, long=False):
    """Beard grows from the jaw line (cheeks to chin) and leaves the mouth visible."""
    tip = 92 if long else 46
    art = [
        contour(INK, (-w + 2, -36), (-w + 2, 0, -w * 0.6, tip * 0.7, 0, tip),
                (w * 0.6, tip * 0.7, w - 2, 0, w - 2, -36),
                (w - 8, -34), (w - 10, -14, 16, -6, 12, -4),
                (-12, -4), (-16, -6, -w + 10, -14, -w + 8, -34)),
        contour(color, (-w + 5, -33), (-w + 5, -1, -w * 0.58, tip * 0.66, 0, tip - 4),
                (w * 0.58, tip * 0.66, w - 5, -1, w - 5, -33),
                (w - 9, -31), (w - 12, -12, 15, -3, 11, -1),
                (-11, -1), (-15, -3, -w + 12, -12, -w + 9, -31)),
        # Mustache sits above the lips and tapers to the corners of the mouth.
        contour(INK, (-20, -10), (-12, -22, 12, -22, 20, -10), (12, -15, -12, -15, -20, -10)),
        contour(color, (-17, -11), (-10, -19, 10, -19, 17, -11), (10, -14, -10, -14, -17, -11)),
        *[contour("#00000026", (x, 6), (x * 0.8, tip * 0.75), weight=2) for x in (-16, 0, 16)],
        contour("#ffffff3a", (-w + 10, -20), (-w + 12, tip * 0.4, -10, tip * 0.75, -4, tip - 8), weight=2.4),
    ]
    if long:
        for x in (-10, 10):
            art.extend([ellipse(INK, (x - 6, tip - 22, x + 6, tip - 12)),
                        ellipse(GOLD, (x - 4, tip - 20, x + 4, tip - 14))])
    return art


# --- Hand equipment (origin = centre of the handle) -----------------------------------------------

def staff(below, crystal):
    """Wooden staff long enough to reach the ground from the fist; crystal held in a forked head."""
    top = 150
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


def bow(side, string="#e9e1cf"):
    """Recurve longbow held at its grip; limbs bow away from the body and the braced string
    sits a hand's width from the grip, on the archer's side."""
    o = side  # outward direction (away from the body)
    brace = -o * 22
    limb = ((0, -12), (o * 10, -44, o * 6, -96, brace, -122))
    low = ((0, 12), (o * 10, 44, o * 6, 96, brace, 122))
    return [
        contour(string, (brace, -122), (brace, 122), weight=1.4),
        contour(INK, *limb, weight=8), contour(INK, *low, weight=8),
        contour(WOOD, *limb, weight=5), contour(WOOD, *low, weight=5),
        contour("#ffffff40", (o * 3, -22), (o * 7, -50, o * 4, -80, -o * 4, -104), weight=1.4),
        contour(INK, (-6, -14), (6, -14), (6, 14), (-6, 14)),
        contour("#6a4a3a", (-4, -12), (4, -12), (4, 12), (-4, 12)),
        ellipse(GOLD, (brace - 3, -125, brace + 3, -119)),
        ellipse(GOLD, (brace - 3, 119, brace + 3, 125)),
    ]


def axe(side, accent):
    """Bearded war axe: the fist holds the haft low, the head points away from the body."""
    o = side
    top = -86
    return [
        contour(INK, (-5, top), (5, top), (6, 26), (-6, 26)),
        contour(WOOD, (-3, top + 2), (3, top + 2), (4, 24), (-4, 24)),
        ellipse(INK, (-7, 22, 7, 34)), ellipse(accent, (-5, 24, 5, 32)),
        contour(INK, *_mirror(o, (2, top + 2), (30, top - 10), (44, top + 8, 46, top + 36, 36, top + 54),
                              (22, top + 40), (2, top + 32))),
        contour(STEEL, *_mirror(o, (4, top + 5), (28, top - 5), (40, top + 10, 41, top + 34, 34, top + 48),
                                (21, top + 36), (4, top + 29))),
        contour("#ffffffa0", *_mirror(o, (31, top - 2), (39, top + 14, 39, top + 32, 34, top + 44)), weight=2),
        contour(INK, *_mirror(o, (-2, top + 4), (-14, top + 10), (-14, top + 24), (-2, top + 28))),
        contour(accent, (-5, top + 34), (5, top + 34), weight=2.6),
    ]
