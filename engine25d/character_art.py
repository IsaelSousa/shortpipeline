"""Geometry for the configurable cartoon rig, relative to each joint."""
import math


def ellipse(fill, box):
    return {"type": "ellipse", "fill": fill, "box": list(box)}


def contour(fill, start, *segments, weight=None):
    points = [list(start)]
    for segment in segments:
        if len(segment) == 2:
            points.append(list(segment))
            continue
        x0, y0 = points[-1]
        x1, y1, x2, y2, x3, y3 = segment
        for i in range(1, 11):
            t = i / 10
            u = 1 - t
            points.append([
                u**3 * x0 + 3 * u**2 * t * x1 + 3 * u * t**2 * x2 + t**3 * x3,
                u**3 * y0 + 3 * u**2 * t * y1 + 3 * u * t**2 * y2 + t**3 * y3,
            ])
    shape = {"type": "polygon", "fill": fill, "points": points}
    if weight is not None:
        shape.update(type="line", weight=weight)
    return shape


def sprite_data(shapes):
    """Pack artwork in a small surface while retaining its local joint origin."""
    points = [
        point for shape in shapes
        for point in (shape["points"] if "points" in shape else [shape["box"][:2], shape["box"][2:]])
    ]
    padding = math.ceil(max(shape.get("weight", 0) for shape in shapes) / 2) + 3
    left = math.floor(min(x for x, _ in points)) - padding
    top = math.floor(min(y for _, y in points)) - padding
    right = math.ceil(max(x for x, _ in points)) + padding
    bottom = math.ceil(max(y for _, y in points)) + padding
    shifted = []
    for shape in shapes:
        shape = dict(shape)
        if "points" in shape:
            shape["points"] = [[x - left, y - top] for x, y in shape["points"]]
        else:
            x0, y0, x1, y1 = shape["box"]
            shape["box"] = [x0 - left, y0 - top, x1 - left, y1 - top]
        shifted.append(shape)
    return {"width": right - left, "height": bottom - top, "shapes": shifted}, (-left, -top)


def scaled(data, pivot, k):
    """Same artwork rasterized k times denser (paired with Layer.density = k)."""
    shapes = []
    for shape in data["shapes"]:
        shape = dict(shape)
        if "points" in shape:
            shape["points"] = [[x * k, y * k] for x, y in shape["points"]]
        else:
            shape["box"] = [v * k for v in shape["box"]]
        if "weight" in shape:
            shape["weight"] = shape["weight"] * k
        shapes.append(shape)
    return {"width": data["width"] * k, "height": data["height"] * k, "shapes": shapes}, (pivot[0] * k, pivot[1] * k)


def mix(a, b, t):
    """Blend two #rrggbb colors (t=0 gives a)."""
    a = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join("%02x" % round(x + (y - x) * t) for x, y in zip(a, b))


def natural_lips(skin):
    """Unpainted lips: the skin a shade darker and slightly warmer."""
    return mix(mix(skin, "#000000", 0.28), "#b5484a", 0.22)


INK = "#292135"
SHOE = "#352743"
GOLD = "#ffd38b"


def shoe(side, accent, x=0, y=0):
    """Front-view shoe centred on the ankle, toe turned slightly outward to its own side."""
    def m(*points):
        return [tuple(v * side + x if i % 2 == 0 else v + y for i, v in enumerate(point)) for point in points]
    return [
        contour(INK, *m((-12, -10), (11, -10), (14, -3), (20, 1), (21, 11), (-14, 11), (-15, 2))),
        contour(SHOE, *m((-9, -8), (9, -8), (12, -1), (17, 3), (18, 8), (-11, 8), (-12, 2))),
        contour(accent, *m((2, 0), (10, 2)), weight=2),
    ]


def ground_shadow(width):
    """Soft contact shadow under the feet so the character stands on the floor."""
    w = width * 1.45
    return [ellipse("#0000001c", (-w - 10, 1, w + 10, 19)), ellipse("#00000030", (-w, 4, w, 16)),
            ellipse("#00000026", (-w * 0.6, 6, w * 0.6, 14))]


def legs(width, length, outfit, pants, skin, accent, hip_spread=0.44):
    """Standing legs: straight columns from hip to ankle, ankles directly under the hips."""
    art = []
    leg_color = skin if outfit == "dress" else pants
    for side in (-1, 1):
        hip = side * width * hip_spread
        top = 12 + width * 0.12
        ankle = 10 + width * 0.09
        art.extend([
            contour(INK, (hip - top, -length - 11), (hip + top, -length - 11),
                    (hip + ankle, -16), (hip - ankle, -16)),
            contour(leg_color, (hip - top + 3, -length - 10), (hip + top - 3, -length - 10),
                    (hip + ankle - 3, -14), (hip - ankle + 3, -14)),
            contour("#ffffff34", (hip - top + 6, -length * 0.57),
                    (hip - ankle + 5, -23), weight=2.3),
            *shoe(side, accent, hip, -10),
        ])
    return art


def torso(width, height, outfit, clothes, skin, accent, neck=12):
    w, h = width, height
    n = neck
    hem = 38 if outfit == "dress" else 11
    hem_w = w * (1.08 if outfit == "dress" else 0.92)
    art = [
        contour(INK, (-w - 7, -h + 20), (-w - 5, -h + 3, -18, -h - 1, -11, -h - 8),
                (11, -h - 8), (18, -h - 1, w + 5, -h + 3, w + 7, -h + 20),
                (w * 0.8, -25), (hem_w + 5, hem), (w * 0.6, hem + 13, -w * 0.6, hem + 13, -hem_w - 5, hem),
                (-w * 0.8, -25), (-w - 7, -h + 20)),
        contour(clothes, (-w - 3, -h + 20), (-w, -h + 5, -18, -h + 4, -11, -h - 5),
                (11, -h - 5), (18, -h + 4, w, -h + 5, w + 3, -h + 20),
                (w * 0.72, -25), (hem_w + 1, hem - 3),
                (w * 0.6, hem + 8, -w * 0.6, hem + 8, -hem_w - 1, hem - 3), (-w * 0.72, -25)),
        contour("#ffffff35", (-w + 8, -h + 20), (-w * 0.65, -h + 31),
                (-w * 0.70, -33), weight=2.5),
        contour("#00000032", (w * 0.68, -h + 26), (w * 0.54, -35),
                (hem_w - 2, hem - 4), (11, hem + 2), (w * 0.21, -30)),
        contour(skin, (-n, -h - 20), (n, -h - 20), (n + 1, -h - 3), (n + 10, -h + 6),
                (12, -h + 19, -12, -h + 19, -n - 10, -h + 6), (-n - 1, -h - 3)),
        contour("#00000026", (-n, -h - 20), (n, -h - 20), (n + 0.5, -h - 12), (0, -h - 8), (-n - 0.5, -h - 12)),
    ]
    if outfit == "jacket":
        art.extend([
            contour(INK, (-22, -h + 7), (0, -h + 22), (22, -h + 7),
                    (10, -h + 37), (11, hem + 2), (-13, hem + 2), (-8, -h + 38)),
            contour(accent, (-23, -h + 11), (-14, -h + 38), (-5, -22), weight=2.1),
            contour(accent, (24, -h + 11), (14, -h + 38), (7, -25), weight=2.1),
            *[ellipse(GOLD, (18, y, 23, y + 5)) for y in (-48, -35, -22)],
        ])
    elif outfit == "dress":
        art.extend([
            contour(accent, (-w * 0.78, -15), (0, -8), (w * 0.78, -15), weight=4),
            ellipse(GOLD, (-4, -14, 4, -6)),
            contour("#ffffff52", (-hem_w + 8, hem - 6), (-8, hem + 3, 17, hem + 2, hem_w - 7, hem - 6), weight=2),
        ])
    else:
        art.extend([
            contour(accent, (-18, -h + 27), (13, -h + 27),
                    (4, -h + 43), (13, -h + 43), (-15, -h + 66), (-8, -h + 47), (-18, -h + 47)),
            contour("#ffffff52", (-w * 0.70, hem - 2), (0, hem + 6, w * 0.4, hem + 1, w * 0.70, hem - 2), weight=2),
        ])
    return art


def arm(length, thickness, fill, accent=None):
    r = thickness
    # Straight sides keep the upper arm and forearm attached when bent.
    art = [
        contour(INK, (-r, 0), (-r, -r * 1.35, r, -r * 1.35, r, 0),
                (r * 0.8, length), (r * 0.8, length + r, -r * 0.8, length + r, -r * 0.8, length)),
        contour(fill, (-r + 2, 0), (-r + 2, -r, r - 2, -r, r - 2, 0),
                (r * 0.8 - 2, length), (r * 0.8 - 2, length + r * 0.7,
                                      -r * 0.8 + 2, length + r * 0.7, -r * 0.8 + 2, length)),
        contour("#ffffff37", (-r * 0.38, 2), (-r * 0.33, length * 0.67), weight=2),
    ]
    if accent:
        art.append(contour(accent, (-r * 0.8 + 2, length - 8), (r * 0.8 - 2, length - 8), weight=2))
    return art


def hand(skin):
    return [
        contour(INK, (-7,-5), (5,-5), (9,-2,10,1,11,4), (12,9,9,11,7,11),
                (7,15,6,18,2,19), (-2,20,-6,18,-7,16), (-9,12,-9,2,-7,-5)),
        contour(skin, (-5,-3), (4,-3), (8,0,8,2,9,5), (9,7,8,9,6,8),
                (6,13,5,17,2,17), (-2,18,-5,16,-5,14), (-7,9,-7,2,-5,-3)),
        contour("#36234160", (6,6), (2,4,-2,6,-2,9), weight=1.15),
        contour("#36234148", (-5,13), (-2,13), (2,12), weight=1.05),
        contour("#ffffff50", (-4,0), (-5,4), (-4,8), weight=1.4),
    ]


def gesture_hand(skin, gesture):
    start = (-8, -6)
    if gesture == "acenar":
        outline = ((7, -6), (10, 0), (16, 5), (16, 10), (12, 11), (8, 7),
                   (11, 20), (8, 23), (5, 22), (3, 15), (3, 26), (-2, 27),
                   (-4, 16), (-6, 24), (-10, 24), (-11, 13), (-15, 17),
                   (-19, 16), (-14, 5), (-10, -1), start)
    else:
        outline = ((6, -6), (12, 0), (12, 9), (7, 14), (1, 14), (0, 27),
                   (-3, 30), (-7, 28), (-7, 10), (-11, 10), (-11, 1), start)
    return [contour(skin, start, *outline), contour(INK, start, *outline, weight=2.4)]


def picking_hand(skin, accent):
    start = (-7, -5)
    outline = ((6, -5), (9, -1, 10, 2, 8, 6), (7, 9, 3, 10, 0, 7),
               (-4, 11, -9, 8, -9, 3), start)
    return [
        contour(skin, start, *outline),
        contour(INK, start, *outline, weight=2.2),
        contour(accent, (-2, 6), (4, 6), (1, 11)),
        contour("#ffffff6b", (-5, 1), (-2, -1, 3, -1, 5, 1), weight=1.4),
    ]


def hair_back(style, w, hair):
    if style == "ponytail":
        # Tail tied high at the back, swinging down past one shoulder.
        tail = ((w - 6, -86), (w + 30, -84, w + 34, -40, w + 22, 14), (w + 14, 30, w + 4, 6, w + 10, -20),
                (w + 14, -50, w + 2, -66, w - 14, -72))
        return [contour(INK, (w - 10, -90), *tail, (w - 10, -90)),
                contour(hair, (w - 7, -86), (w + 26, -82, w + 29, -40, w + 19, 10), (w + 13, 22, w + 7, 4, w + 12, -20),
                        (w + 15, -50, w + 3, -64, w - 12, -70)),
                contour("#ffffff38", (w + 8, -76), (w + 22, -58, w + 22, -30, w + 17, -6), weight=2.5),
                ellipse(INK, (w - 14, -94, w + 4, -74)), ellipse(hair, (w - 11, -91, w + 1, -77))]
    if style not in ("bob", "long"):
        return []
    end = 28 if style == "bob" else 57
    return [
        contour(INK, (-w - 6, -42), (-w - 9, -89, w + 13, -92, w + 8, -35),
                (w + 5, -6, w + 16, end - 10, w + 11, end),
                (w * 0.58, end - 5), (0, end + 1), (-w * 0.64, end - 8), (-w - 13, end - 1),
                (-w - 16, end - 8, -w - 4, -12, -w - 6, -42)),
        contour(hair, (-w - 3, -41), (-w - 5, -84, w + 9, -84, w + 4, -33),
                (w + 2, -6, w + 12, end - 12, w + 7, end - 4),
                (w * 0.59, end - 9), (0, end - 3), (-w * 0.64, end - 12), (-w - 9, end - 5),
                (-w - 12, end - 9, -w - 1, -12, -w - 3, -41)),
        contour("#ffffff42", (w - 4, -39), (w - 7, -17, w + 1, 3, w + 2, end - 12), weight=3),
    ]


def head(style, face, skin, hair, eyes, lip, accessories, body="neutral"):
    w = {"oval": 39, "round": 44, "square": 42}[face]
    chin = {"oval": 17, "round": 24, "square": 31}[face]
    art = [
        ellipse(INK, (-w - 10, -33, -w + 8, -10)),
        ellipse(INK, (w - 8, -33, w + 10, -10)),
        ellipse(skin, (-w - 8, -31, -w + 7, -12)),
        ellipse(skin, (w - 7, -31, w + 8, -12)),
        contour(INK, (-w, -57), (-w - 4, -89, w + 5, -90, w, -55),
                (w + 3, -31, w + 1, -13, chin, -1), (chin - 8, 14, -chin + 8, 14, -chin, -1),
                (-w - 2, -14, -w - 3, -34, -w, -57)),
        contour(skin, (-w + 3, -57), (-w + 1, -84, w - 5, -85, w - 3, -55),
                (w, -31, w - 2, -15, chin - 2, -2), (chin - 8, 10, -chin + 8, 10, -chin + 2, -2),
                (-w + 1, -15, -w + 1, -33, -w + 3, -57)),
        contour("#33243b49", (11,-75), (35,-69,w-1,-62,w-4,-52),
                (w,-31,w-2,-15,chin-2,-2), (chin-8,10,2,9,-6,6),
                (18,1,23,-18,24,-30), (28,-42,21,-64,11,-75)),
        contour("#fff0d42e", (-w+7,-49), (-w+9,-62,-17,-73,1,-67),
                (-11,-51), (-14,-39,-8,-26,-19,-18),
                (-w+8,-23,-w+6,-36,-w+7,-49)),
        contour("#4a324c58", (-1,-36), (-3,-28,-9,-22,-5,-20),
                (-1,-18,4,-20,6,-24), weight=1.7),
        contour("#fff1c963", (-1,-32), (-2,-28), (-4,-25), weight=1.55),
        contour("#381c3c47", (-7,0), (0,2,4,1,8,-1), weight=1.6),
    ]
    if body == "feminine":
        for s in (-1, 1):  # blush on both cheeks
            art.append(contour("#e0607038", (s*(w-8),-23), (s*(w-9),-27,s*(w-20),-28,s*(w-24),-23),
                               (s*(w-18),-17,s*(w-10),-18,s*(w-8),-23)))
    elif body == "masculine":
        # Defined jaw: a soft shadow along the jaw line and under the lower lip.
        art.append(contour("#2a1b2a2a", (-w+4,-26), (-w+6,-10,-chin-2,0,0,3), (chin+2,0,w-6,-10,w-4,-26), weight=3.2))
        art.append(contour("#2a1b2a30", (-5,-3), (0,-1,5,-3,5,-3), weight=2.2))
    art.extend(front_hair(style, w, hair))
    if "earrings" in accessories:
        art.extend([
            contour(GOLD, (-w - 1, -18), (-w - 14, -13, -w - 9, 4, -w - 2, 1),
                    (-w + 6, 0, -w + 5, -9, -w, -11), weight=3.0),
            contour(GOLD, (w + 1, -18), (w + 14, -13, w + 9, 4, w + 2, 1),
                    (w - 6, 0, w - 5, -9, w, -11), weight=3.0),
        ])
    opened, closed = [], []
    for x in (-w * 0.47, w * 0.47):
        opened.extend([
            contour("#4a304e76", (x-9,-35), (x-4,-41,x+5,-42,x+10,-37), weight=1.6),
            contour(INK, (x-10,-34), (x-6,-39,x+5,-40,x+10,-34),
                    (x+4,-28,x-5,-29,x-10,-34)),
            contour("#ebe0d6", (x-8,-34), (x-5,-37,x+3,-38,x+8,-34),
                    (x+2,-30,x-4,-30,x-8,-34)),
            ellipse(eyes, (x-3,-38,x+4,-30)),
            ellipse(INK, (x-1,-36.5,x+2.5,-30.5)),
            ellipse("#fffdf7", (x-1,-36,x+.6,-34.4)),
        ])
        if body == "feminine":
            out = -1 if x < 0 else 1  # lashes flick at the outer corner
            opened.append(contour(INK, (x+out*9,-35), (x+out*13,-38), (x+out*15,-40), weight=1.9))
            closed.append(contour(INK, (x+out*8,-33), (x+out*12,-34), weight=1.6))
        closed.append(contour(INK, (x-9,-34), (x-3,-30,x+5,-30,x+9,-34), weight=1.9))
    glasses = aviators(w) if "aviators" in accessories else []
    lip_bottom = -6 if body == "feminine" else -9
    smile = [
        contour(lip, (-9,-12), (-4,-13,3,-10,9,-13), (6,lip_bottom,-5,lip_bottom,-9,-12)),
        contour("#422639", (-9,-12), (-2,-11,3,-10,9,-13), weight=1.35),
        contour("#f9d1bc64", (-4,-8), (1,-7,4,-8,5,-8), weight=1.05),
    ]
    speaking = [
        contour(lip, (-14, 0), (-7, -10, 7, -10, 14, -1), (10, 12, -10, 12, -14, 0)),
        contour("#462237", (-11, 0), (-4, -7, 6, -7, 11, 0), (6, 8, -7, 8, -11, 0)),
        contour("#ffeee8", (-8, -2), (-3, -6, 5, -5, 8, -2), (2, 1, -4, 1, -8, -2)),
        ellipse("#f3829f", (-4, 3, 5, 7)),
    ]
    return art, opened, closed, glasses, smile, speaking


def shield_expression(width, hair, iris, body="neutral"):
    brows, focused, eyes = [], [], []
    for side in (-1, 1):
        x = side * width * .47
        if body == "masculine":  # thick, straighter brows sitting a little lower
            brows.append(contour(hair, (x-11,-42), (x-5,-45,x+4,-45.5,x+11,-42.5), weight=3.8))
        elif body == "feminine":  # thin arched brows
            brows.append(contour(hair, (x-10,-43), (x-5,-48,x+4,-48.5,x+10,-44), weight=1.9))
        else:
            brows.append(contour(hair, (x-10,-42), (x-5,-46,x+4,-47,x+10,-43), weight=2.6))
        focused.append(contour(hair, (x-10,-43+3*side), (x-5,-46,x+4,-46,x+10,-43-3*side), weight=2.65))
        eyes.extend([
            contour(INK, (x-10,-34), (x-5,-37,x+4,-38,x+10,-34), (x+4,-29,x-4,-29,x-10,-34)),
            contour("#ebe0d6", (x-7,-34), (x-3,-36,x+2,-37,x+8,-34), (x+1,-31,x-3,-31,x-7,-34)),
            ellipse(iris, (x-3,-37,x+4,-31)),
            ellipse(INK, (x-1,-36,x+2,-31)),
            ellipse("#fffdf7", (x-1,-36,x+0.5,-34.5)),
        ])
    mouth = [contour("#432638", (-8,-11), (-3,-12,4,-12,8,-11), weight=1.65)]
    return brows, focused, eyes, mouth


def extra_expressions(width, hair, iris, body="neutral"):
    """Return brows, eyes, and mouth shape lists for each named facial expression."""
    out = {}
    bw = 3.4 if body == "masculine" else 1.9 if body == "feminine" else 2.6

    def _eyes(wide=1.0, droop=0.0, pupil_scale=1.0, look_x=0.0, look_y=0.0):
        res = []
        for side in (-1, 1):
            x = side * width * .47
            top_y = -38 - 4 * (wide - 1.0) + droop * 4
            bot_y = -28 + 3 * (wide - 1.0)
            res.extend([
                contour(INK, (x-10, -34+droop*2), (x-5, top_y, x+4, top_y, x+10, -34+droop*2),
                        (x+4, bot_y, x-4, bot_y, x-10, -34+droop*2)),
                contour("#ebe0d6", (x-7, -34+droop*2), (x-3, top_y+1, x+2, top_y+1, x+8, -34+droop*2),
                        (x+1, bot_y-1, x-3, bot_y-1, x-7, -34+droop*2)),
                ellipse(iris, (x-3.5+look_x, -37+look_y, x+3.5+look_x, -30+look_y)),
                ellipse(INK, (x-1.6*pupil_scale+look_x, -35.5+look_y, x+1.6*pupil_scale+look_x, -31.5+look_y)),
                ellipse("#fffdf7", (x-1.2+look_x, -35.5+look_y, x+0.4+look_x, -34+look_y)),
            ])
        return res

    # surpreso
    out["surpreso"] = {
        "brows": [contour(hair, (s*width*.47-10, -47), (s*width*.47-4, -54, s*width*.47+4, -54, s*width*.47+10, -47), weight=bw)
                  for s in (-1, 1)],
        "eyes": _eyes(wide=1.5, pupil_scale=0.85),
        "mouth": [ellipse("#462237", (-7, -14, 7, -1)), ellipse("#f3829f", (-4, -7, 4, -2))],
    }
    # assustado
    out["assustado"] = {
        "brows": [contour(hair, (s*width*.47-10, -44-3*s), (s*width*.47-4, -51, s*width*.47+4, -51, s*width*.47+10, -44+3*s), weight=bw)
                  for s in (-1, 1)],
        "eyes": _eyes(wide=1.6, pupil_scale=0.65),
        "mouth": [contour("#462237", (-11, -11), (-5, -16, 5, -16, 11, -11), (6, -3, -6, -3, -11, -11))],
    }
    # triste
    out["triste"] = {
        "brows": [contour(hair, (s*width*.47-10, -41-3*s), (s*width*.47-4, -44, s*width*.47+4, -44, s*width*.47+10, -41+3*s), weight=bw)
                  for s in (-1, 1)],
        "eyes": _eyes(wide=0.85, droop=0.9),
        "mouth": [contour("#432638", (-8, -7), (-3, -12, 3, -12, 8, -7), weight=1.8)],
    }
    # bravo
    out["bravo"] = {
        "brows": [contour(hair, (s*width*.47-10, -45+4*s), (s*width*.47-4, -43, s*width*.47+4, -43, s*width*.47+10, -45-4*s), weight=bw+0.5)
                  for s in (-1, 1)],
        "eyes": _eyes(wide=0.8, droop=0.6),
        "mouth": [contour("#432638", (-9, -8), (-3, -12, 3, -12, 9, -8), weight=2.0)],
    }
    # pensativo
    out["pensativo"] = {
        "brows": [
            contour(hair, (-width*.47-10, -43), (-width*.47-4, -45, -width*.47+4, -45, -width*.47+10, -43), weight=bw),
            contour(hair, (width*.47-10, -46), (width*.47-4, -50, width*.47+4, -50, width*.47+10, -46), weight=bw),
        ],
        "eyes": _eyes(wide=0.95, look_x=2.0, look_y=-1.5),
        "mouth": [contour("#432638", (-6, -10), (-2, -10, 3, -11, 7, -11), weight=1.7)],
    }
    # aliviado
    out["aliviado"] = {
        "brows": [contour(hair, (s*width*.47-10, -44), (s*width*.47-4, -48, s*width*.47+4, -48, s*width*.47+10, -44), weight=bw)
                  for s in (-1, 1)],
        "eyes": [contour(INK, (s*width*.47-9, -33), (s*width*.47-3, -38, s*width*.47+3, -38, s*width*.47+9, -33), weight=2.1)
                 for s in (-1, 1)],
        "mouth": [contour("#432638", (-9, -12), (-3, -7, 3, -7, 9, -12), weight=1.8)],
    }
    return out


def front_hair(style, w, color):
    if style == "bald":
        return []
    if style == "curly":
        puffs = [ellipse(color, (-w - 6 + i * 14, -84 - (i % 2) * 8, -w + 14 + i * 14, -54 - (i % 2) * 8))
                 for i in range(max(4, int((w * 2) // 12)))]
        return puffs
    if style in ("ponytail", "bun"):
        extra = [] if style == "ponytail" else [ellipse(INK, (-19, -111, 19, -75)), ellipse(color, (-16, -108, 16, -78))]
        segments = ((-w - 8, -82, -18, -94, 4, -88), (24, -95, w + 12, -70, w + 4, -36),
                    (w - 4, -34), (w - 6, -54, 18, -64, 0, -62), (-18, -62, -w + 6, -50, -w, -34))
        start = (-w - 3, -43)
        return [*extra, contour(color, start, *segments, start)]
    if style == "spiky":
        segments = ((-w + 1, -73), (-w + 11, -72), (-w + 14, -91), (-12, -81),
                    (1, -101), (11, -83), (34, -91), (32, -77), (w + 10, -65),
                    (w + 7, -40), (w - 9, -51), (20, -67), (-10, -56),
                    (-w + 9, -58), (-w + 3, -36))
    elif style == "short":
        segments = ((-w - 6, -72, -27, -93, 8, -85), (35, -91, w + 18, -63, w + 4, -35),
                    (w - 3, -39), (w - 7, -62), (21, -67), (11, -57), (-11, -61),
                    (-w + 7, -52), (-w + 3, -35))
    else:
        segments = ((-w - 9, -86, -20, -95, 4, -89), (26, -96, w + 14, -72, w + 5, -36),
                    (w - 4, -31), (w - 5, -50, 21, -63, 13, -69),
                    (-4, -57, -22, -49, -w + 9, -50), (-w + 7, -44, -w + 5, -33, -w, -30))
    start = (-w - 3, -43)
    return [
        contour(color, start, *segments, start),
        contour("#ffffff42", (-w + 2, -57), (-w + 10, -76, -8, -80, 8, -78), weight=3),
        contour("#ffffff28", (21, -74), (32, -70, 36, -62, w - 3, -53), weight=2.5),
    ]


def aviators(w):
    art = [
        contour(GOLD, (-9, -37), (0, -43, 3, -43, 9, -37), weight=2.7),
        contour(GOLD, (-8, -33), (0, -36, 4, -36, 8, -33), weight=2.2),
    ]
    for x in (-w * 0.49, w * 0.49):
        start = (x - 17, -41)
        lens = ((x - 9, -44, x + 8, -43, x + 16, -40),
                (x + 21, -27, x + 8, -20, x, -20),
                (x - 11, -20, x - 20, -30, x - 17, -41))
        art.extend([
            contour("#243853", start, *lens),
            contour("#64d9e0", (x - 14, -38), (x + 10, -40), (x - 4, -32), (x - 13, -34)),
            contour(GOLD, start, *lens, weight=2.0),
        ])
    return art


def guitar():
    art = [
        contour(INK, (7, -30), (113, -79), (119, -93), (140, -99), (144, -90),
                (128, -71), (117, -68), (13, -18)),
        contour("#6f4357", (7, -27), (116, -81), (121, -73), (12, -20)),
        contour("#eb6c8d", (121, -89), (137, -95), (140, -90), (126, -76), (120, -77)),
        contour(INK, (-60, -56), (-27, -39), (9, -52), (50, -69), (39, -40), (65, -33),
                (38, -13), (52, 18), (12, 4), (-25, 32), (-25, 10), (-65, 4),
                (-42, -20), (-60, -56)),
        contour("#e7427d", (-54, -49), (-26, -33), (11, -45), (45, -63), (33, -36),
                (57, -31), (31, -12), (45, 12), (12, -2), (-20, 24), (-21, 6),
                (-58, 2), (-35, -20)),
        contour("#ff98b6", (-53, -48), (-27, -28), (16, -42), (-13, -15),
                (-20, 24), (-22, 5), (-57, 2), (-34, -20)),
        contour(INK, (-15, -18), (-8, -23), (2, -10), (-5, -4)),
        contour(INK, (1, -28), (8, -33), (17, -21), (10, -15)),
        ellipse(GOLD, (15, -11, 22, -4)),
        ellipse(GOLD, (27, -18, 34, -11)),
    ]
    for i in range(4):
        art.append(contour("#fff4d5a8", (-22 + i * 2, -7 + i * 1.6),
                           (130 + i * 1.6, -88 + i * 1.6), weight=0.75))
    for i in range(1, 7):
        x, y = 39 + 11 * i, -45 - 5.2 * i
        art.append(contour("#e1bdad82", (x - 1.5, y - 3), (x + 1.5, y + 3), weight=1.15))
    return art


def breastplate(width, length, metal, trim):
    """Model the chest as a curved plate with a raised rim and lower lames."""
    w, h = width, length
    return [
        contour(INK, (-w-4, -h+19), (-w-2, -h+11, -26, -h+4, -19, -h+5),
                (0, -h+12), (19, -h+5), (26, -h+4, w+2, -h+11, w+4, -h+19),
                (w+2, -h+43, w-16, -44, w-9, -28), (w-3, 4), (22, 17),
                (-22, 17), (-w+3, 4), (-w+9, -28), (-w+16, -44, -w-2, -h+43, -w-4, -h+19)),
        contour(metal, (-w+1, -h+19), (-w+2, -h+13, -24, -h+9, -18, -h+9),
                (0, -h+16), (18, -h+9), (24, -h+9, w-2, -h+13, w-1, -h+19),
                (w-2, -h+42, w-18, -43, w-13, -29), (w-7, 3), (20, 13),
                (-20, 13), (-w+7, 3), (-w+13, -29), (-w+18, -43, -w+2, -h+42, -w+1, -h+19)),
        contour("#141c356e", (0, -h+16), (15, -h+14, w-8, -h+13, w-2, -h+21),
                (w-2, -h+43, w-18, -46, w-13, -30), (w-7, 3), (20, 13), (5, 10),
                (17, -14, 14, -44, 0, -h+16)),
        contour("#e7f4ff5c", (-w+7, -h+24), (-w+4, -h+17, -23, -h+14, -17, -h+14),
                (-7, -h+20), (-3, -h+34, -11, -h+63, -25, -45),
                (-w+14, -44), (-w+11, -h+35, -w+8, -h+29, -w+7, -h+24)),
        contour("#f3f8f7a8", (-w+10, -h+24), (-w+3, -h+17, -23, -h+13, -16, -h+16), weight=1.9),
        contour(trim, (-23, -h+10), (0, -h+20), (23, -h+10), weight=2.8),
        *[contour("#172034aa", (-w+13, y), (-15, y+8, 15, y+8, w-13, y), weight=4)
          for y in (-40, -29)],
        *[contour("#c6d8ea75", (-w+14, y+2), (-15, y+10, 15, y+10, w-14, y+2), weight=1.7)
          for y in (-40, -29)],
        contour("#262237", (-w+10, -15), (w-10, -15), (w-7, -6), (-w+7, -6)),
        contour("#746052", (-w+8, -12), (w-8, -12), (w-7, -8), (-w+7, -8)),
        ellipse(INK, (-8,-19,8,-3)), ellipse(trim, (-6,-17,6,-5)),
        contour("#fff1ca", (-3,-14), (3,-14), weight=1.6),
        *[ellipse(trim, (x-2, -h+23, x+2, -h+27)) for x in (-w+8, w-8)],
        contour(INK, (0, -h+27), (10, -h+39), (0, -h+53), (-10, -h+39)),
        contour(trim, (0, -h+30), (7, -h+39), (0, -h+50), (-7, -h+39)),
        contour("#fff1c9", (0, -h+31), (0, -h+43), weight=1.6),
    ]


def armor_arm(length, thickness, metal, trim, *, shoulder=False):
    r = thickness
    shell = arm(length, r, "#303b51")
    if shoulder:
        for y, span in ((10, r+2), (3, r+4), (-4, r+5)):
            shell.extend([
                contour(INK, (-span, y+5), (-span-2,y-6,span+2,y-6,span,y+5),
                        (span-3,y+11), (0,y+15), (-span+3,y+11)),
                contour(metal, (-span+2,y+4), (-span+1,y-4,span-1,y-4,span-2,y+4),
                        (span-4,y+10), (0,y+12), (-span+4,y+10)),
                contour("#e3eef990", (-span+4,y+4), (-span+6,y-1,-3,y-2,1,y-1), weight=2),
                contour(trim, (-span+4,y+9), (0,y+12), (span-4,y+9), weight=1.6),
            ])
        shell.append(ellipse(trim, (-3, 15, 3, 21)))
    else:
        shell.extend([
            contour(INK, (-r+1, 5), (-r+2, length-6), (0,length+4), (r-2,length-6), (r-1,5), (0,1)),
            contour(metal, (-r+3, 7), (-r+4,length-8), (0,length+1), (r-4,length-8), (r-3,7), (0,4)),
            contour("#131d356d", (0,5), (r-3,7), (r-4,length-8), (0,length+1), (2,length*.52)),
            contour("#edf6ff8e", (-r+5,8), (-2,length*.52), (-2,length-7), weight=2.2),
            contour(trim, (-r+4,length-9), (0,length-3), (r-4,length-9), weight=2.1),
            ellipse(trim, (-2,6,2,10)),
        ])
    return shell


def grip(skin):
    return [
        contour(INK, (-9,-4), (7,-4), (11,2), (11,12), (5,18), (-6,18), (-10,12)),
        contour(skin, (-6,-2), (6,-2), (9,3), (9,11), (4,15), (-5,15), (-7,11)),
        contour("#39283e66", (-5,5), (5,5), (7,9), weight=1.5),
        contour("#39283e66", (-5,10), (4,10), weight=1.4),
    ]


def sword(accent):
    # The origin is the centre of the handle, so the fist closes around it:
    # crossguard just above the fist, pommel just below.
    def up(*points):
        return [tuple(v - 16 if i % 2 else v for i, v in enumerate(point)) for point in points]
    return [
        contour(INK, *up((-7,11), (-6,-89), (0,-104), (6,-89), (7,11))),
        contour("#a6bccd", *up((-4,9), (-3,-88), (0,-98), (3,-88), (4,9))),
        contour("#edf4ed", *up((0,-96), (0,8)), weight=2.3),
        contour(INK, *up((-17,2), (17,2), (17,9), (5,13), (5,23), (-5,23), (-5,13), (-17,9))),
        contour(accent, *up((-14,4), (14,4), (14,7), (0,10), (-14,7))),
        contour("#70495b", *up((-3,10), (3,10), (3,21), (-3,21))),
        ellipse(accent, (-5,3,5,12)),
    ]


def sun_shield(metal, trim):
    return [
        contour(INK, (-29,-32), (0,-40), (29,-32), (27,6), (15,29), (0,39), (-15,29), (-27,6)),
        contour(trim, (-26,-30), (0,-37), (26,-30), (24,5), (13,27), (0,35), (-13,27), (-24,5)),
        contour(metal, (-21,-26), (0,-31), (21,-26), (19,4), (10,23), (0,29), (-10,23), (-19,4)),
        contour("#111b385c", (0,-31), (21,-26), (19,4), (10,23), (0,29)),
        contour("#e5efff70", (-22,-26), (0,-32), (17,-27), weight=2.1),
        contour("#503d39", (24,-27), (22,5), (12,27), (0,34), weight=2),
        *[ellipse(INK, (x-2,y-2,x+2,y+2)) for x,y in ((-24,-26),(24,-26),(-21,7),(21,7),(0,33))],
        *[ellipse(trim, (x-1,y-1,x+1,y+1)) for x,y in ((-24,-26),(24,-26),(-21,7),(21,7),(0,33))],
        *[contour(trim, (0,0), (18*math.cos(i*math.pi/4),18*math.sin(i*math.pi/4)), weight=2.7)
          for i in range(8)],
        ellipse(INK, (-10,-10,10,10)),
        ellipse(trim, (-7,-7,7,7)),
        ellipse("#fff4c2", (-5,-5,2,0)),
    ]
