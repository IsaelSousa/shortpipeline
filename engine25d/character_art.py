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


def shoe(side, accent, x=0, y=0, view="front"):
    """Shoe centred on the ankle: front view turns toe outward; 3/4 and profile face +x; back shows heel."""
    if view == "back":
        return [
            contour(INK, (x - 12, y - 10), (x + 12, y - 10), (x + 14 + max(0, side) * 2, y + 4),
                    (x + 13 + max(0, side) * 2, y + 11), (x - 13 - max(0, -side) * 2, y + 11),
                    (x - 14 - max(0, -side) * 2, y + 4)),
            contour(SHOE, (x - 9, y - 8), (x + 9, y - 8), (x + 11 + max(0, side) * 2, y + 3),
                    (x + 10 + max(0, side) * 2, y + 8), (x - 10 - max(0, -side) * 2, y + 8),
                    (x - 11 - max(0, -side) * 2, y + 3)),
            contour("#1a1324", (x - 10, y + 5), (x + 10, y + 5), weight=2.2),
            contour(accent, (x - 4, y - 5), (x + 4, y - 5), weight=2.0),
            contour("#00000044", (x, y - 7), (x, y + 4), weight=1.5),
        ]
    if view == "profile":
        return [
            contour(INK, (x - 13, y - 10), (x + 10, y - 10), (x + 16, y - 3), (x + 25, y + 1),
                    (x + 26, y + 11), (x - 14, y + 11), (x - 15, y + 2)),
            contour(SHOE, (x - 10, y - 8), (x + 8, y - 8), (x + 13, y - 1), (x + 21, y + 3),
                    (x + 22, y + 8), (x - 11, y + 8), (x - 12, y + 2)),
            contour(accent, (x + 4, y), (x + 14, y + 2), weight=2),
        ]
    if view == "three_quarter":
        return [
            contour(INK, (x - 12, y - 10), (x + 10, y - 10), (x + 15, y - 3), (x + 22, y + 1),
                    (x + 23, y + 11), (x - 13, y + 11), (x - 14, y + 2)),
            contour(SHOE, (x - 9, y - 8), (x + 8, y - 8), (x + 12, y - 1), (x + 18, y + 3),
                    (x + 19, y + 8), (x - 10, y + 8), (x - 11, y + 2)),
            contour(accent, (x + 3, y), (x + 11, y + 2), weight=2),
        ]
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


def _pajama_stars(points):
    """Tiny four-point stars for pajama fabric."""
    stars = []
    for cx, cy in points:
        stars.append(
            contour("#fffdf7d8", (cx, cy - 4.2), (cx + 1.3, cy - 1.3), (cx + 4.2, cy),
                    (cx + 1.3, cy + 1.3), (cx, cy + 4.2), (cx - 1.3, cy + 1.3),
                    (cx - 4.2, cy), (cx - 1.3, cy - 1.3))
        )
    return stars


def legs(width, length, outfit, pants, skin, accent, hip_spread=0.44, view="front"):
    """Standing legs: straight columns from hip to ankle, ankles directly under the hips."""
    art = []
    leg_color = skin if outfit == "dress" else pants
    if view == "profile":
        hips = ((-1, -4.0), (1, 6.0))
        top = 11 + width * 0.10
        ankle = 9 + width * 0.08
    elif view == "three_quarter":
        hips = ((-1, -width * hip_spread * 0.72), (1, width * hip_spread * 0.72))
        top = 12 + width * 0.11
        ankle = 10 + width * 0.08
    else:
        hips = ((-1, -width * hip_spread), (1, width * hip_spread))
        top = 12 + width * 0.12
        ankle = 10 + width * 0.09
    for side, hip in hips:
        art.extend([
            contour(INK, (hip - top, -length - 11), (hip + top, -length - 11),
                    (hip + ankle, -16), (hip - ankle, -16)),
            contour(leg_color, (hip - top + 3, -length - 10), (hip + top - 3, -length - 10),
                    (hip + ankle - 3, -14), (hip - ankle + 3, -14)),
            *(([contour("#00000024", (hip + ankle - 4, -length * 0.56), (hip + ankle - 4, -22), weight=2.4),
                contour("#0000002a", (hip - 6, -length * 0.48), (hip + 6, -length * 0.48), weight=1.6)])
              if view == "back"
              else [contour("#ffffff34", (hip - top + 6, -length * 0.57),
                            (hip - ankle + 5, -23), weight=2.3)]),
            *(_pajama_stars([(hip, -length * 0.72), (hip + side * 2, -length * 0.36)])
              if outfit == "pajamas" else ()),
            *shoe(side, accent, hip, -10, view=view),
        ])
    return art


def seated_legs(width, length, outfit, pants, skin, accent, hip_spread=0.44, view="front"):
    """Seated legs in front/3-4/back: foreshortened thighs resting forward on seat, vertical shins to floor."""
    art = []
    leg_color = skin if outfit == "dress" else pants
    seat_y = -length * 0.58
    knee_y = seat_y + length * 0.14
    if view == "three_quarter":
        hips = ((-1, -width * hip_spread * 0.72), (1, width * hip_spread * 0.72))
        kx_off = 18.0
        top = 12 + width * 0.11
        ankle = 10 + width * 0.08
    elif view == "back":
        hips = ((-1, -width * hip_spread), (1, width * hip_spread))
        kx_off = 0.0
        top = 12 + width * 0.12
        ankle = 10 + width * 0.09
    else:
        hips = ((-1, -width * hip_spread), (1, width * hip_spread))
        kx_off = 0.0
        top = 12 + width * 0.12
        ankle = 10 + width * 0.09

    for side, hip in hips:
        knee_x = hip + kx_off + (side * 2.5 if view != "three_quarter" else 0.0)
        foot_x = knee_x
        if view == "back":
            art.extend([
                contour(INK, (hip - top, seat_y - 11), (hip + top, seat_y - 11),
                        (foot_x + ankle, -16), (foot_x - ankle, -16)),
                contour(leg_color, (hip - top + 3, seat_y - 10), (hip + top - 3, seat_y - 10),
                        (foot_x + ankle - 3, -14), (foot_x - ankle + 3, -14)),
                *shoe(side, accent, foot_x, -10, view=view),
            ])
            continue
        # Foreshortened thigh from hip to knee cap
        art.extend([
            contour(INK, (hip - top, seat_y - 10), (hip + top, seat_y - 10),
                    (knee_x + top + 1, knee_y + 7), (knee_x - top - 1, knee_y + 7)),
            contour(leg_color, (hip - top + 3, seat_y - 8), (hip + top - 3, seat_y - 8),
                    (knee_x + top - 2, knee_y + 4), (knee_x - top + 2, knee_y + 4)),
            # Vertical shin from knee down to ankle
            contour(INK, (knee_x - top + 1, knee_y - 2), (knee_x + top - 1, knee_y - 2),
                    (foot_x + ankle, -16), (foot_x - ankle, -16)),
            contour(leg_color, (knee_x - top + 4, knee_y - 1), (knee_x + top - 4, knee_y - 1),
                    (foot_x + ankle - 3, -14), (foot_x - ankle + 3, -14)),
            contour("#00000028", (knee_x - top + 4, knee_y + 3), (knee_x + top - 4, knee_y + 3), weight=2.0),
            contour("#ffffff30", (knee_x - top + 6, knee_y + 6), (foot_x - ankle + 5, -22), weight=2.1),
            *(_pajama_stars([(knee_x, (knee_y - 18) * 0.55)]) if outfit == "pajamas" else ()),
            *shoe(side, accent, foot_x, -10, view=view),
        ])
    return art


def torso(width, height, outfit, clothes, skin, accent, neck=12, view="front"):
    if view == "back":
        w, h, n = width, height, neck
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
            contour("#ffffff28", (-w + 9, -h + 18), (-w * 0.68, -h + 32), (-w * 0.72, -32), weight=2.2),
            contour("#0000002c", (w * 0.66, -h + 26), (w * 0.54, -35),
                    (hem_w - 2, hem - 4), (11, hem + 2), (w * 0.21, -30)),
            # Back of neck and nape shadow (higher collar at the back than on the chest).
            contour(skin, (-n, -h - 20), (n, -h - 20), (n + 1, -h - 2), (0, -h + 2), (-n - 1, -h - 2)),
            contour("#00000024", (-n, -h - 20), (n, -h - 20), (n + 0.5, -h - 11), (0, -h - 7), (-n - 0.5, -h - 11)),
            contour("#00000024", (0, -h + 8), (0, -18), weight=1.7),
        ]
        if outfit == "jacket":
            art.extend([
                contour(INK, (-20, -h - 3), (-16, -h + 10, 16, -h + 10, 20, -h - 3), weight=3.0),
                contour(accent, (-w * 0.82, -h + 24), (0, -h + 27), (w * 0.82, -h + 24), weight=2.0),
                contour(INK, (-hem_w + 4, hem - 5), (0, hem - 1), (hem_w - 4, hem - 5), weight=2.6),
            ])
        elif outfit == "dress":
            art.extend([
                contour(INK, (-16, -h - 2), (0, -h + 8), (16, -h - 2), weight=2.2),
                contour(accent, (-w * 0.78, -16), (0, -10), (w * 0.78, -16), weight=4.0),
                contour(INK, (-2, -10), (-11, 6), weight=3.6),
                contour(accent, (-2, -10), (-11, 6), weight=2.0),
                contour(INK, (2, -10), (11, 6), weight=3.6),
                contour(accent, (2, -10), (11, 6), weight=2.0),
                ellipse(INK, (-6, -15, 6, -5)),
                ellipse(accent, (-4, -13, 4, -7)),
                contour("#ffffff40", (-hem_w + 8, hem - 6), (-8, hem + 3, 17, hem + 2, hem_w - 7, hem - 6), weight=2),
            ])
        elif outfit == "clown":
            art.extend([
                contour(INK, (-26, -h - 2), (-14, -h + 12, 14, -h + 12, 26, -h - 2),
                        (21, -h - 10, -21, -h - 10, -26, -h - 2)),
                contour("#f2efe9", (-23, -h - 3), (-12, -h + 9, 12, -h + 9, 23, -h - 3),
                        (18, -h - 9, -18, -h - 9, -23, -h - 3)),
            ])
        elif outfit == "pajamas":
            art.extend([
                contour(INK, (-16, -h - 2), (0, -h + 5), (16, -h - 2), weight=2.2),
                *_pajama_stars([(-w * 0.35, -h * 0.65), (w * 0.32, -h * 0.45), (-w * 0.15, -h * 0.25)]),
            ])
        else:
            art.extend([
                contour(INK, (-16, -h - 2), (0, -h + 5), (16, -h - 2), weight=2.2),
                contour("#0000001e", (-w * 0.65, -h + 20), (w * 0.65, -h + 20), weight=1.6),
                contour("#ffffff38", (-w * 0.70, hem - 2), (0, hem + 5, w * 0.4, hem + 1, w * 0.70, hem - 2), weight=2),
            ])
        return art
    w_scale = 0.58 if view == "profile" else 0.86 if view == "three_quarter" else 1.0
    w, h = width * w_scale, height
    n = neck * (0.85 if view == "profile" else 0.94 if view == "three_quarter" else 1.0)
    hem = 38 if outfit == "dress" else 11
    hem_w = w * (1.08 if outfit == "dress" else 0.92)
    shift = 4 if view == "profile" else 2 if view == "three_quarter" else 0
    art = [
        contour(INK, (-w - 7, -h + 20), (-w - 5, -h + 3, -18 * w_scale, -h - 1, -11 * w_scale, -h - 8),
                (11 * w_scale, -h - 8), (18 * w_scale, -h - 1, w + 5, -h + 3, w + 7, -h + 20),
                (w * 0.8 + shift, -25), (hem_w + 5, hem), (w * 0.6, hem + 13, -w * 0.6, hem + 13, -hem_w - 5, hem),
                (-w * 0.8, -25), (-w - 7, -h + 20)),
        contour(clothes, (-w - 3, -h + 20), (-w, -h + 5, -18 * w_scale, -h + 4, -11 * w_scale, -h - 5),
                (11 * w_scale, -h - 5), (18 * w_scale, -h + 4, w, -h + 5, w + 3, -h + 20),
                (w * 0.72 + shift, -25), (hem_w + 1, hem - 3),
                (w * 0.6, hem + 8, -w * 0.6, hem + 8, -hem_w - 1, hem - 3), (-w * 0.72, -25)),
        contour("#ffffff35", (-w + 8, -h + 20), (-w * 0.65, -h + 31),
                (-w * 0.70, -33), weight=2.5),
        contour("#00000032", (w * 0.68, -h + 26), (w * 0.54, -35),
                (hem_w - 2, hem - 4), (11 * w_scale, hem + 2), (w * 0.21, -30)),
        contour(skin, (-n, -h - 20), (n, -h - 20), (n + 1, -h - 3), (n + 10 * w_scale, -h + 6),
                (12 * w_scale, -h + 19, -12 * w_scale, -h + 19, -n - 10 * w_scale, -h + 6), (-n - 1, -h - 3)),
        contour("#00000026", (-n, -h - 20), (n, -h - 20), (n + 0.5, -h - 12), (0, -h - 8), (-n - 0.5, -h - 12)),
    ]
    if outfit == "jacket":
        jx = shift * 1.4
        art.extend([
            contour(INK, (-22 * w_scale + jx, -h + 7), (jx, -h + 22), (22 * w_scale + jx, -h + 7),
                    (10 * w_scale + jx, -h + 37), (11 * w_scale + jx, hem + 2), (-13 * w_scale + jx, hem + 2),
                    (-8 * w_scale + jx, -h + 38)),
            contour(accent, (-23 * w_scale + jx, -h + 11), (-14 * w_scale + jx, -h + 38), (-5 * w_scale + jx, -22), weight=2.1),
            contour(accent, (24 * w_scale + jx, -h + 11), (14 * w_scale + jx, -h + 38), (7 * w_scale + jx, -25), weight=2.1),
            *[ellipse(GOLD, (18 * w_scale + jx, y, 18 * w_scale + jx + 5, y + 5)) for y in (-48, -35, -22)],
        ])
    elif outfit == "dress":
        art.extend([
            contour(accent, (-w * 0.78, -15), (shift, -8), (w * 0.78, -15), weight=4),
            ellipse(GOLD, (shift - 4, -14, shift + 4, -6)),
            contour("#ffffff52", (-hem_w + 8, hem - 6), (-8 * w_scale, hem + 3, 17 * w_scale, hem + 2, hem_w - 7, hem - 6), weight=2),
        ])
    elif outfit == "clown":
        cx = shift * 1.4
        ruff_w = 27 * w_scale
        art.extend([
            # Satin fold shadows + vertical placket
            contour("#00000024", (cx, -h + 18), (cx, hem), weight=2.0),
            # Pleated white clown neck ruffle
            contour(INK, (-ruff_w + cx, -h + 6), (-14 * w_scale + cx, -h + 19), (cx, -h + 16),
                    (14 * w_scale + cx, -h + 19), (ruff_w + cx, -h + 6),
                    (16 * w_scale + cx, -h - 3), (-16 * w_scale + cx, -h - 3)),
            contour("#f2efe9", (-ruff_w + 3 + cx, -h + 6), (-13 * w_scale + cx, -h + 16), (cx, -h + 13),
                    (13 * w_scale + cx, -h + 16), (ruff_w - 3 + cx, -h + 6),
                    (14 * w_scale + cx, -h - 1), (-14 * w_scale + cx, -h - 1)),
            contour("#b8b2a6", (-9 * w_scale + cx, -h + 4), (-11 * w_scale + cx, -h + 13), weight=1.4),
            contour("#b8b2a6", (9 * w_scale + cx, -h + 4), (11 * w_scale + cx, -h + 13), weight=1.4),
            # Large red pom-pom buttons down the front
            *[elem for by in (-h * 0.68, -h * 0.46, -h * 0.24)
              for elem in (
                  ellipse(INK, (cx + (6 if view == "profile" else 0) - 6.5, by - 6.5,
                                cx + (6 if view == "profile" else 0) + 6.5, by + 6.5)),
                  ellipse("#b8292f", (cx + (6 if view == "profile" else 0) - 4.5, by - 4.5,
                                      cx + (6 if view == "profile" else 0) + 4.5, by + 4.5)),
                  ellipse("#f2797e", (cx + (6 if view == "profile" else 0) - 2.5, by - 3.0,
                                      cx + (6 if view == "profile" else 0) - 0.5, by - 1.0)),
              )],
        ])
    elif outfit == "pajamas":
        px = shift * 1.3
        art.extend([
            contour(INK, (-14 * w_scale + px, -h + 3), (px, -h + 17), (14 * w_scale + px, -h + 3), weight=2.2),
            contour("#0000001e", (px, -h + 17), (px, hem), weight=1.5),
            *_pajama_stars([
                (-w * 0.45 + px, -h * 0.65),
                (w * 0.42 + px, -h * 0.54),
                (-w * 0.30 + px, -h * 0.32),
                (w * 0.36 + px, -h * 0.24),
            ]),
            contour("#ffffff52", (-w * 0.70, hem - 2), (0, hem + 6, w * 0.4, hem + 1, w * 0.70, hem - 2), weight=2),
        ])
    else:
        tx = shift * 1.3
        art.extend([
            contour(accent, (-18 * w_scale + tx, -h + 27), (13 * w_scale + tx, -h + 27),
                    (4 * w_scale + tx, -h + 43), (13 * w_scale + tx, -h + 43), (-15 * w_scale + tx, -h + 66),
                    (-8 * w_scale + tx, -h + 47), (-18 * w_scale + tx, -h + 47)),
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


def hand(skin, view="front", side=1):
    if view == "back":
        return [
            contour(INK, (-7, -5), (5, -5), (9, -2, 10, 1, 11, 4), (11, 9, 9, 11, 7, 11),
                    (7, 15, 6, 18, 2, 19), (-2, 20, -6, 18, -7, 16), (-9, 12, -9, 2, -7, -5)),
            contour(skin, (-5, -3), (4, -3), (8, 0, 8, 2, 9, 5), (9, 7, 8, 9, 6, 8),
                    (6, 13, 5, 17, 2, 17), (-2, 18, -5, 16, -5, 14), (-7, 9, -7, 2, -5, -3)),
            contour("#ffffff58", (-4, 1), (-1, 0, 3, 0, 5, 2), weight=1.6),
            contour("#36234140", (-4, 9), (4, 9), weight=1.1),
        ]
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


def hair_back(style, w, hair, view="front"):
    if style == "clown_tufts":
        if view == "back":
            return [
                ellipse(INK, (-w - 13, -64, -w + 5, -38)),
                ellipse(INK, (w - 5, -64, w + 13, -38)),
                ellipse(hair, (-w - 10, -61, -w + 3, -41)),
                ellipse(hair, (w - 3, -61, w + 10, -41)),
                contour(INK, (-w + 2, -46), (0, -42), (w - 2, -46), weight=4.5),
                contour(hair, (-w + 2, -46), (0, -42), (w - 2, -46), weight=2.4),
            ]
        if view == "profile":
            return [
                ellipse(INK, (-w * 0.96, -64, -w * 0.42, -38)),
                ellipse(hair, (-w * 0.92, -61, -w * 0.46, -41)),
            ]
        if view == "three_quarter":
            return [
                ellipse(INK, (-w - 11, -64, -w + 3, -40)),
                ellipse(hair, (-w - 8, -61, -w + 1, -43)),
            ]
        return [
            ellipse(INK, (-w - 12, -64, -w + 3, -40)),
            ellipse(INK, (w - 3, -64, w + 12, -40)),
            ellipse(hair, (-w - 9, -61, -w + 1, -43)),
            ellipse(hair, (w - 1, -61, w + 9, -43)),
        ]
    if view == "back":
        if style == "ponytail":
            return [
                contour(INK, (-8, -48), (-24, -18, -22, 18, -12, 48), (0, 56), (12, 48), (22, 18, 24, -18, 8, -48)),
                contour(hair, (-5, -46), (-19, -18, -18, 16, -9, 44), (0, 50), (9, 44), (18, 16, 19, -18, 5, -46)),
                contour("#ffffff3a", (-6, -34), (-11, -10, -10, 14, -5, 34), weight=2.5),
                ellipse(INK, (-10, -56, 10, -40)),
                ellipse(GOLD, (-7, -53, 7, -43)),
            ]
        return []
    if view == "profile":
        if style == "ponytail":
            tail = ((-w * 0.55, -80), (-w * 1.35, -72, -w * 1.45, -25, -w * 1.15, 22),
                    (-w * 0.85, 34, -w * 0.70, 8, -w * 0.82, -22), (-w * 0.90, -52, -w * 0.65, -66, -w * 0.45, -70))
            return [contour(INK, (-w * 0.50, -84), *tail, (-w * 0.50, -84)),
                    contour(hair, (-w * 0.52, -80), (-w * 1.25, -70, -w * 1.35, -26, -w * 1.08, 18),
                            (-w * 0.85, 26, -w * 0.74, 4, -w * 0.86, -22), (-w * 0.92, -52, -w * 0.65, -64, -w * 0.48, -68)),
                    ellipse(INK, (-w * 0.70, -90, -w * 0.35, -70)), ellipse(hair, (-w * 0.65, -87, -w * 0.40, -73))]
        if style not in ("bob", "long"):
            return []
        end = 28 if style == "bob" else 57
        return [
            contour(INK, (-w * 0.96, -42), (-w * 1.05, -86, w * 0.30, -90, w * 0.35, -45),
                    (-8, -28), (-16, -4), (-w * 0.35, end), (-w * 0.85, end - 4),
                    (-w * 1.10, end - 12, -w * 1.05, -60, -w * 0.96, -42)),
            contour(hair, (-w * 0.90, -40), (-w * 0.98, -82, w * 0.24, -84, w * 0.28, -45),
                    (-10, -28), (-18, -4), (-w * 0.38, end - 4), (-w * 0.82, end - 8),
                    (-w * 1.04, end - 14, -w * 0.98, -58, -w * 0.90, -40)),
        ]
    if style == "ponytail":
        # Tail tied high at the back, swinging down past one shoulder.
        if view == "three_quarter":
            tail = ((-w + 6, -86), (-w - 30, -84, -w - 34, -40, -w - 22, 14), (-w - 14, 30, -w - 4, 6, -w - 10, -20),
                    (-w - 14, -50, -w - 2, -66, -w + 14, -72))
            return [contour(INK, (-w + 10, -90), *tail, (-w + 10, -90)),
                    contour(hair, (-w + 7, -86), (-w - 26, -82, -w - 29, -40, -w - 19, 10), (-w - 13, 22, -w - 7, 4, -w - 12, -20),
                            (-w - 15, -50, -w - 3, -64, -w + 12, -70)),
                    ellipse(INK, (-w - 4, -94, -w + 14, -74)), ellipse(hair, (-w - 1, -91, -w + 11, -77))]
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


def _profile_head(style, face, skin, hair, eyes, lip, accessories, body, *, separate_layers=False):
    w = {"oval": 39, "round": 44, "square": 42}[face]
    chin_y = 9 if face == "square" else 10
    art = [
        # Cranial silhouette facing +x: rounded skull on -x, forehead/nose/lips/chin on +x.
        contour(INK, (-w * 0.85, -52), (-w * 0.90, -88, w * 0.62, -92, w * 0.68, -50),
                (w * 0.74, -42), (w * 0.98, -28), (w * 0.74, -22), (w * 0.78, -14),
                (w * 0.72, -7), (w * 0.68, 2), (w * 0.48, chin_y), (10, chin_y + 2, -10, 10, -24, -4),
                (-w * 0.85, -18, -w * 0.88, -36, -w * 0.85, -52)),
        contour(skin, (-w * 0.78, -52), (-w * 0.82, -84, w * 0.56, -86, w * 0.62, -50),
                (w * 0.68, -42), (w * 0.90, -28), (w * 0.68, -22), (w * 0.72, -14),
                (w * 0.66, -7), (w * 0.62, 1), (w * 0.44, chin_y - 3), (8, chin_y - 1, -10, 7, -22, -6),
                (-w * 0.78, -18, -w * 0.80, -36, -w * 0.78, -52)),
        # Soft cheek / jaw shading.
        # Soft shadow only under the jaw line (a wide patch reads as stubble in close-ups).
        contour("#33243b26", (-w * 0.50, -14), (-14, 2, 6, 7, w * 0.42, chin_y - 3),
                (w * 0.30, chin_y - 7), (6, 0, -14, -4, -w * 0.50, -14)),
        # Near ear on the side of the head.
        ellipse(INK, (-20, -33, -4, -10)),
        ellipse(skin, (-18, -31, -6, -12)),
        contour("#4a324c48", (-15, -27), (-11, -22, -12, -17, -15, -15), weight=1.4),
    ]
    if body == "feminine":
        art.append(contour("#e0607038", (w * 0.10, -23), (w * 0.25, -28, w * 0.48, -27, w * 0.52, -21),
                           (w * 0.42, -15, w * 0.16, -16, w * 0.10, -23)))
    elif body == "masculine":
        art.append(contour("#2a1b2a2a", (-16, -12), (2, 2, w * 0.40, 5, w * 0.60, -4), weight=2.8))
    if "clown_makeup" in accessories:
        ex_m = w * 0.44
        # Subtle paint cracks & dark eye-triangle accent + faded red nose on profile
        art.extend([
            contour("#3b354550", (-4, -64), (8, -56), (4, -48), weight=1.2),
            contour("#2d3142d0", (ex_m - 2, -45), (ex_m + 3, -53), (ex_m + 6, -45)),
            contour("#2d3142d0", (ex_m - 2, -26), (ex_m + 3, -18), (ex_m + 6, -26)),
            ellipse(INK, (w * 0.78, -36, w * 1.03, -21)),
            ellipse("#b82c2c", (w * 0.80, -34, w * 1.00, -23)),
            ellipse("#e87575", (w * 0.86, -32, w * 0.93, -27)),
        ])
    hair_front_art = front_hair(style, w, hair, view="profile")
    earrings_art = (
        [contour(GOLD, (-12, -14), (-18, -4, -13, 6, -6, 2), (-5, -6, -9, -11, -12, -14), weight=2.8)]
        if "earrings" in accessories
        else []
    )
    if not separate_layers:
        art.extend(hair_front_art)
        art.extend(earrings_art)

    ex = w * 0.44
    opened = [
        contour("#4a304e76", (ex - 6, -38), (ex, -42, ex + 8, -42, ex + 11, -38), weight=1.7),
        contour(INK, (ex - 6, -34), (ex - 2, -39, ex + 7, -39, ex + 10, -34), (ex + 5, -29, ex - 2, -29, ex - 6, -34)),
        contour("#ebe0d6", (ex - 4, -34), (ex - 1, -37, ex + 6, -37, ex + 8, -34), (ex + 4, -31, ex - 1, -31, ex - 4, -34)),
    ]
    pupils = [
        ellipse(eyes, (ex + 1, -37.5, ex + 7, -30.5)),
        ellipse(INK, (ex + 3, -36, ex + 6.5, -31)),
        ellipse("#fffdf7", (ex + 3, -35.8, ex + 4.4, -34.2)),
    ]
    if not separate_layers:
        opened.extend(pupils)
    closed = [contour(INK, (ex - 5, -34), (ex + 1, -30, ex + 7, -30, ex + 10, -34), weight=1.9)]
    if body == "feminine":
        opened.append(contour(INK, (ex + 8, -35), (ex + 12, -38), (ex + 14, -40), weight=1.9))
        closed.append(contour(INK, (ex + 8, -33), (ex + 11, -34), weight=1.6))

    glasses = aviators(w, view="profile") if "aviators" in accessories else []
    lip_x = w * 0.56
    lip_bottom = -6 if body == "feminine" else -9
    smile = [
        contour(lip, (lip_x - 6, -12), (lip_x, -13, lip_x + 5, -11, lip_x + 8, -13),
                (lip_x + 6, lip_bottom, lip_x - 3, lip_bottom, lip_x - 6, -12)),
        contour("#422639", (lip_x - 6, -12), (lip_x, -11, lip_x + 5, -11, lip_x + 8, -13), weight=1.35),
    ]
    speaking = [
        contour(lip, (0, 0), (4, -9, 10, -9, 12, -1), (9, 10, 1, 10, 0, 0)),
        contour("#462237", (2, 0), (5, -6, 9, -6, 10, 0), (8, 7, 3, 7, 2, 0)),
        contour("#ffeee8", (4, -2), (6, -5, 8, -4, 9, -2), (7, 1, 5, 1, 4, -2)),
        ellipse("#f3829f", (4, 3, 8, 6)),
    ]
    if separate_layers:
        return art, opened, closed, glasses, smile, speaking, pupils, hair_front_art, earrings_art
    return art, opened, closed, glasses, smile, speaking


def _back_head(style, face, skin, hair, accessories, body, *, split_ponytail=False):
    w = {"oval": 39, "round": 44, "square": 42}[face]
    chin = {"oval": 17, "round": 24, "square": 31}[face]
    hair_covers_ears = style in ("bob", "long") or "hood" in accessories
    art = []
    if "elf_ears" not in accessories:
        art.extend([
            ellipse(INK, (-w - 10, -33, -w + 8, -10)),
            ellipse(INK, (w - 8, -33, w + 10, -10)),
            ellipse(skin, (-w - 8, -31, -w + 7, -12)),
            ellipse(skin, (w - 7, -31, w + 8, -12)),
            contour("#4a324c40", (-w - 4, -27), (-w + 1, -21), (-w - 2, -16), weight=1.3),
            contour("#4a324c40", (w + 4, -27), (w - 1, -21), (w + 2, -16), weight=1.3),
        ])
    if "earrings" in accessories and not hair_covers_ears:
        art.extend([
            contour(GOLD, (-w - 1, -18), (-w - 14, -13, -w - 9, 4, -w - 2, 1),
                    (-w + 6, 0, -w + 5, -9, -w, -11), weight=3.0),
            contour(GOLD, (w + 1, -18), (w + 14, -13, w + 9, 4, w + 2, 1),
                    (w - 6, 0, w - 5, -9, w, -11), weight=3.0),
        ])
    if "aviators" in accessories and not hair_covers_ears:
        art.extend([
            contour(GOLD, (-w - 3, -34), (-w + 4, -36), weight=2.2),
            contour(GOLD, (w + 3, -34), (w - 4, -36), weight=2.2),
        ])
    # Rounded back of the skull and nape of the neck (no face features).
    art.extend([
        contour(INK, (-w, -57), (-w - 4, -89, w + 5, -90, w, -55),
                (w + 3, -31, w + 1, -13, chin, -1),
                (chin - 8, 12, -chin + 8, 12, -chin, -1),
                (-w - 2, -14, -w - 3, -34, -w, -57)),
        contour(skin, (-w + 3, -57), (-w + 1, -84, w - 5, -85, w - 3, -55),
                (w, -31, w - 2, -15, chin - 2, -2),
                (chin - 8, 9, -chin + 8, 9, -chin + 2, -2),
                (-w + 1, -15, -w + 1, -33, -w + 3, -57)),
        contour("#33243b24", (-chin + 6, 0), (0, 6), (chin - 6, 0), weight=2.2),
    ])
    if style == "bald":
        art.append(contour("#fff0d43a", (-w * 0.5, -72), (0, -82, w * 0.4, -78, w * 0.55, -66), weight=3.0))
    elif style == "short":
        art.extend([
            contour(INK, (-w - 3, -55), (-w - 6, -93, w + 6, -93, w + 3, -55),
                    (w + 3, -24), (w - 2, -4), (10, -2), (0, 4), (-10, -2), (-w + 2, -4), (-w - 3, -24)),
            contour(hair, (-w, -55), (-w - 3, -89, w + 3, -89, w, -55),
                    (w, -24), (w - 5, -7), (9, -5), (0, 1), (-9, -5), (-w + 5, -7), (-w, -24)),
            contour("#ffffff38", (-w * 0.52, -62), (-w * 0.15, -78, w * 0.25, -78, w * 0.52, -60), weight=2.8),
            contour("#00000028", (-12, -14), (0, -8), (12, -14), weight=2.0),
        ])
    elif style == "spiky":
        spikes = ((-w - 1, -24), (-w - 6, -54), (-w - 12, -74), (-w + 6, -74), (-w + 10, -96),
                  (-12, -84), (0, -106), (12, -84), (w - 10, -96), (w - 6, -74),
                  (w + 12, -74), (w + 6, -54), (w + 1, -24), (w - 3, -5), (10, -2), (0, 4), (-10, -2), (-w + 3, -5))
        art.extend([
            contour(INK, *spikes, spikes[0]),
            contour(hair, (-w + 2, -24), (-w - 2, -52), (-w - 7, -70), (-w + 8, -70), (-w + 11, -90),
                    (-11, -80), (0, -100), (11, -80), (w - 11, -90), (w - 8, -70),
                    (w + 7, -70), (w + 2, -52), (w - 2, -24), (w - 6, -8), (9, -5), (0, 1), (-9, -5), (-w + 6, -8)),
            contour("#ffffff36", (-w * 0.45, -62), (0, -76), (w * 0.45, -62), weight=2.6),
        ])
    elif style == "curly":
        puffs = [
            (-w + 4, -74, 15), (-w * 0.5, -84, 16), (0, -86, 17), (w * 0.5, -84, 16), (w - 4, -74, 15),
            (-w - 2, -52, 15), (-w * 0.55, -56, 16), (0, -58, 17), (w * 0.55, -56, 16), (w + 2, -52, 15),
            (-w + 2, -28, 14), (-w * 0.45, -30, 15), (0, -32, 16), (w * 0.45, -30, 15), (w - 2, -28, 14),
            (-w * 0.45, -10, 12), (0, -8, 13), (w * 0.45, -10, 12),
        ]
        for cx, cy, r in puffs:
            art.append(ellipse(INK, (cx - r - 2.5, cy - r - 2.5, cx + r + 2.5, cy + r + 2.5)))
        for cx, cy, r in puffs:
            art.append(ellipse(hair, (cx - r, cy - r, cx + r, cy + r)))
        art.append(contour("#ffffff30", (-w * 0.45, -68), (0, -78), (w * 0.45, -68), weight=2.4))
    elif style in ("bob", "long"):
        end = 28 if style == "bob" else 58
        flare = 10 if style == "bob" else 14
        art.extend([
            contour(INK, (-w - 5, -55), (-w - 8, -94, w + 8, -94, w + 5, -55),
                    (w + 6, -12, w + flare + 4, end - 10, w + flare, end),
                    (w * 0.55, end - 4), (0, end + 2), (-w * 0.55, end - 4), (-w - flare, end),
                    (-w - flare - 4, end - 10, -w - 6, -12, -w - 5, -55)),
            contour(hair, (-w - 2, -55), (-w - 4, -89, w + 4, -89, w + 2, -55),
                    (w + 2, -12, w + flare, end - 12, w + flare - 3, end - 4),
                    (w * 0.55, end - 8), (0, end - 2), (-w * 0.55, end - 8), (-w - flare + 3, end - 4),
                    (-w - flare, end - 12, -w - 2, -12, -w - 2, -55)),
            contour("#ffffff3e", (-w * 0.60, -58), (-w * 0.15, -74, w * 0.25, -74, w * 0.60, -56), weight=3.0),
            contour("#00000024", (-w * 0.35, -30), (-w * 0.40, 0, -w * 0.45, end - 20, -w * 0.50, end - 8), weight=2.0),
            contour("#00000024", (w * 0.35, -30), (w * 0.40, 0, w * 0.45, end - 20, w * 0.50, end - 8), weight=2.0),
        ])
    elif style == "ponytail":
        if not split_ponytail:
            art.extend([
                contour(INK, (-8, -48), (-24, -18, -22, 18, -12, 48), (0, 56), (12, 48), (22, 18, 24, -18, 8, -48)),
                contour(hair, (-5, -46), (-19, -18, -18, 16, -9, 44), (0, 50), (9, 44), (18, 16, 19, -18, 5, -46)),
                contour("#ffffff3a", (-6, -34), (-11, -10, -10, 14, -5, 34), weight=2.5),
                ellipse(INK, (-10, -56, 10, -40)),
                ellipse(GOLD, (-7, -53, 7, -43)),
            ])
    elif style == "bun":
        art.extend([
            contour(INK, (-w - 3, -55), (-w - 6, -93, w + 6, -93, w + 3, -55),
                    (w + 2, -24), (w - 3, -6), (0, -2), (-w + 3, -6), (-w - 2, -24)),
            contour(hair, (-w, -55), (-w - 3, -89, w + 3, -89, w, -55),
                    (w - 1, -24), (w - 6, -9), (0, -5), (-w + 6, -9), (-w + 1, -24)),
            contour("#00000026", (-w * 0.5, -22), (-6, -64), weight=1.8),
            contour("#00000026", (w * 0.5, -22), (6, -64), weight=1.8),
            ellipse(INK, (-20, -102, 20, -64)),
            ellipse(hair, (-17, -99, 17, -67)),
            contour("#ffffff3c", (-10, -90), (0, -95, 8, -93, 11, -86), weight=2.4),
        ])
    return art, [], [], [], [], []


def head(style, face, skin, hair, eyes, lip, accessories, body="neutral", view="front", *, separate_layers=False):
    if view == "back":
        res = _back_head(style, face, skin, hair, accessories, body, split_ponytail=separate_layers)
        return (*res, [], [], []) if separate_layers else res
    if view == "profile":
        return _profile_head(style, face, skin, hair, eyes, lip, accessories, body, separate_layers=separate_layers)
    w = {"oval": 39, "round": 44, "square": 42}[face]
    chin = {"oval": 17, "round": 24, "square": 31}[face]
    shift = 9 if view == "three_quarter" else 0
    art = [ellipse(INK, (-w - 10, -33, -w + 8, -10))]
    if view != "three_quarter":
        art.append(ellipse(INK, (w - 8, -33, w + 10, -10)))
    art.append(ellipse(skin, (-w - 8, -31, -w + 7, -12)))
    if view != "three_quarter":
        art.append(ellipse(skin, (w - 7, -31, w + 8, -12)))
    art.extend([
        contour(INK, (-w, -57), (-w - 4, -89, w + 5, -90, w, -55),
                (w + 3, -31, w + 1, -13, chin + shift * 0.4, -1),
                (chin - 8 + shift * 0.3, 14, -chin + 8 + shift * 0.2, 14, -chin, -1),
                (-w - 2, -14, -w - 3, -34, -w, -57)),
        contour(skin, (-w + 3, -57), (-w + 1, -84, w - 5, -85, w - 3, -55),
                (w, -31, w - 2, -15, chin - 2 + shift * 0.4, -2),
                (chin - 8 + shift * 0.3, 10, -chin + 8 + shift * 0.2, 10, -chin + 2, -2),
                (-w + 1, -15, -w + 1, -33, -w + 3, -57)),
        contour("#33243b49", (11,-75), (35,-69,w-1,-62,w-4,-52),
                (w,-31,w-2,-15,chin-2,-2), (chin-8,10,2,9,-6,6),
                (18,1,23,-18,24,-30), (28,-42,21,-64,11,-75)),
        contour("#fff0d42e", (-w+7,-49), (-w+9,-62,-17,-73,1,-67),
                (-11,-51), (-14,-39,-8,-26,-19,-18),
                (-w+8,-23,-w+6,-36,-w+7,-49)),
        contour("#4a324c58", (-1 + shift, -36), (-3 + shift, -28, -9 + shift, -22, -5 + shift, -20),
                (-1 + shift, -18, 4 + shift, -20, 6 + shift, -24), weight=1.7),
        contour("#fff1c963", (-1 + shift, -32), (-2 + shift, -28), (-4 + shift, -25), weight=1.55),
        contour("#381c3c47", (-7 + shift, 0), (shift, 2, 4 + shift, 1, 8 + shift, -1), weight=1.6),
    ])
    if body == "feminine":
        for s in ((-1,) if view == "three_quarter" else (-1, 1)):  # blush on visible cheek(s)
            art.append(contour("#e0607038", (s*(w-8),-23), (s*(w-9),-27,s*(w-20),-28,s*(w-24),-23),
                               (s*(w-18),-17,s*(w-10),-18,s*(w-8),-23)))
    elif body == "masculine":
        # Defined jaw: a soft shadow along the jaw line and under the lower lip.
        art.append(contour("#2a1b2a2a", (-w+4,-26), (-w+6,-10,-chin-2,0,shift,3), (chin+2,0,w-6,-10,w-4,-26), weight=3.2))
        art.append(contour("#2a1b2a30", (-5 + shift, -3), (shift, -1, 5 + shift, -3, 5 + shift, -3), weight=2.2))
    if "clown_makeup" in accessories:
        c_eyes = (-w * 0.40 + shift, w * 0.44 + shift * 0.72) if view == "three_quarter" else (-w * 0.47, w * 0.47)
        for idx_c, cx_eye in enumerate(c_eyes):
            rx_c = 0.78 if (view == "three_quarter" and idx_c == 1) else 1.0
            art.extend([
                contour("#2d3142d8", (cx_eye - 4 * rx_c, -43), (cx_eye, -53), (cx_eye + 4 * rx_c, -43)),
                contour("#2d3142d8", (cx_eye - 4 * rx_c, -26), (cx_eye, -16), (cx_eye + 4 * rx_c, -26)),
            ])
        # Subtle paint crack lines on cheek/forehead and painted cheek spots
        art.extend([
            contour("#3b35454a", (-w * 0.55 + shift, -60), (-w * 0.35 + shift, -52), (-w * 0.40 + shift, -45), weight=1.1),
            contour("#3b35454a", (w * 0.40 + shift * 0.5, -20), (w * 0.48 + shift * 0.5, -10), weight=1.1),
            ellipse(INK, (shift - 8.5, -31.5, shift + 8.5, -15.5)),
            ellipse("#b82c2c", (shift - 6.8, -29.8, shift + 6.8, -17.2)),
            ellipse("#e87575", (shift - 3.5, -27.8, shift + 0.5, -23.8)),
        ])
    hair_front_art = front_hair(style, w, hair, view=view)
    earrings_art = []
    if "earrings" in accessories:
        earrings_art.append(contour(GOLD, (-w - 1, -18), (-w - 14, -13, -w - 9, 4, -w - 2, 1),
                                    (-w + 6, 0, -w + 5, -9, -w, -11), weight=3.0))
        if view != "three_quarter":
            earrings_art.append(contour(GOLD, (w + 1, -18), (w + 14, -13, w + 9, 4, w + 2, 1),
                                        (w - 6, 0, w - 5, -9, w, -11), weight=3.0))
    if not separate_layers:
        art.extend(hair_front_art)
        art.extend(earrings_art)
    opened, closed, pupils = [], [], []
    eye_xs = (-w * 0.40 + shift, w * 0.44 + shift * 0.72) if view == "three_quarter" else (-w * 0.47, w * 0.47)
    for idx, x in enumerate(eye_xs):
        rx = 0.78 if (view == "three_quarter" and idx == 1) else 1.0
        opened.extend([
            contour("#4a304e76", (x-9*rx,-35), (x-4*rx,-41,x+5*rx,-42,x+10*rx,-37), weight=1.6),
            contour(INK, (x-10*rx,-34), (x-6*rx,-39,x+5*rx,-40,x+10*rx,-34),
                    (x+4*rx,-28,x-5*rx,-29,x-10*rx,-34)),
            contour("#ebe0d6", (x-8*rx,-34), (x-5*rx,-37,x+3*rx,-38,x+8*rx,-34),
                    (x+2*rx,-30,x-4*rx,-30,x-8*rx,-34)),
        ])
        eye_pupils = [
            ellipse(eyes, (x-3*rx,-38,x+4*rx,-30)),
            ellipse(INK, (x-1*rx,-36.5,x+2.5*rx,-30.5)),
            ellipse("#fffdf7", (x-1*rx,-36,x+.6*rx,-34.4)),
        ]
        pupils.extend(eye_pupils)
        if not separate_layers:
            opened.extend(eye_pupils)
        if body == "feminine":
            out = -1 if x < shift else 1  # lashes flick at the outer corner
            opened.append(contour(INK, (x+out*9*rx,-35), (x+out*13*rx,-38), (x+out*15*rx,-40), weight=1.9))
            closed.append(contour(INK, (x+out*8*rx,-33), (x+out*12*rx,-34), weight=1.6))
        closed.append(contour(INK, (x-9*rx,-34), (x-3*rx,-30,x+5*rx,-30,x+9*rx,-34), weight=1.9))
    glasses = aviators(w, view=view) if "aviators" in accessories else []
    lip_bottom = -6 if body == "feminine" else -9
    smile = [
        contour(lip, (-9 + shift, -12), (-4 + shift, -13, 3 + shift, -10, 9 + shift, -13),
                (6 + shift, lip_bottom, -5 + shift, lip_bottom, -9 + shift, -12)),
        contour("#422639", (-9 + shift, -12), (-2 + shift, -11, 3 + shift, -10, 9 + shift, -13), weight=1.35),
        contour("#f9d1bc64", (-4 + shift, -8), (1 + shift, -7, 4 + shift, -8, 5 + shift, -8), weight=1.05),
    ]
    if "clown_makeup" in accessories:
        smile = [
            contour("#b82c2cd8", (-16 + shift, -15), (-8 + shift, -9, 8 + shift, -9, 16 + shift, -15),
                    (12 + shift, -2, -12 + shift, -2, -16 + shift, -15)),
            contour("#422639", (-13 + shift, -12), (-4 + shift, -8, 4 + shift, -8, 13 + shift, -12), weight=1.4),
        ]
    speaking = [
        contour(lip, (-14, 0), (-7, -10, 7, -10, 14, -1), (10, 12, -10, 12, -14, 0)),
        contour("#462237", (-11, 0), (-4, -7, 6, -7, 11, 0), (6, 8, -7, 8, -11, 0)),
        contour("#ffeee8", (-8, -2), (-3, -6, 5, -5, 8, -2), (2, 1, -4, 1, -8, -2)),
        ellipse("#f3829f", (-4, 3, 5, 7)),
    ]
    if separate_layers:
        return art, opened, closed, glasses, smile, speaking, pupils, hair_front_art, earrings_art
    return art, opened, closed, glasses, smile, speaking


def shield_expression(width, hair, iris, body="neutral", view="front"):
    if view == "back":
        return [], [], [], []
    brows, focused, eyes = [], [], []
    if view == "profile":
        x = width * 0.46
        bw = 3.6 if body == "masculine" else 1.9 if body == "feminine" else 2.6
        brows.append(contour(hair, (x - 6, -42), (x, -45, x + 6, -45, x + 11, -42), weight=bw))
        focused.append(contour(hair, (x - 6, -40), (x, -44, x + 6, -45, x + 11, -44), weight=bw))
        eyes.extend([
            contour(INK, (x - 6, -34), (x - 2, -37, x + 6, -37, x + 10, -34), (x + 5, -29, x - 2, -29, x - 6, -34)),
            contour("#ebe0d6", (x - 4, -34), (x - 1, -36, x + 5, -36, x + 8, -34), (x + 4, -31, x - 1, -31, x - 4, -34)),
            ellipse(iris, (x + 1, -37, x + 7, -31)),
            ellipse(INK, (x + 3, -36, x + 6, -31)),
            ellipse("#fffdf7", (x + 3, -36, x + 4.2, -34.5)),
        ])
        mouth = [contour("#432638", (width * 0.42, -11), (width * 0.56, -12, width * 0.64, -12, width * 0.68, -11), weight=1.65)]
        return brows, focused, eyes, mouth

    shift = 9 if view == "three_quarter" else 0
    xs = ((-1, -width * 0.40 + shift, 1.0), (1, width * 0.44 + shift * 0.72, 0.78)) if view == "three_quarter" else ((-1, -width * 0.47, 1.0), (1, width * 0.47, 1.0))
    for side, x, rx in xs:
        if body == "masculine":  # thick, straighter brows sitting a little lower
            brows.append(contour(hair, (x-11*rx,-42), (x-5*rx,-45,x+4*rx,-45.5,x+11*rx,-42.5), weight=3.8))
        elif body == "feminine":  # thin arched brows
            brows.append(contour(hair, (x-10*rx,-43), (x-5*rx,-48,x+4*rx,-48.5,x+10*rx,-44), weight=1.9))
        else:
            brows.append(contour(hair, (x-10*rx,-42), (x-5*rx,-46,x+4*rx,-47,x+10*rx,-43), weight=2.6))
        focused.append(contour(hair, (x-10*rx,-43+3*side), (x-5*rx,-46,x+4*rx,-46,x+10*rx,-43-3*side), weight=2.65))
        eyes.extend([
            contour(INK, (x-10*rx,-34), (x-5*rx,-37,x+4*rx,-38,x+10*rx,-34), (x+4*rx,-29,x-4*rx,-29,x-10*rx,-34)),
            contour("#ebe0d6", (x-7*rx,-34), (x-3*rx,-36,x+2*rx,-37,x+8*rx,-34), (x+1*rx,-31,x-3*rx,-31,x-7*rx,-34)),
            ellipse(iris, (x-3*rx,-37,x+4*rx,-31)),
            ellipse(INK, (x-1*rx,-36,x+2*rx,-31)),
            ellipse("#fffdf7", (x-1*rx,-36,x+0.5*rx,-34.5)),
        ])
    mouth = [contour("#432638", (-8 + shift, -11), (-3 + shift, -12, 4 + shift, -12, 8 + shift, -11), weight=1.65)]
    return brows, focused, eyes, mouth


def extra_expressions(width, hair, iris, body="neutral", view="front"):
    """Return brows, eyes, and mouth shape lists for each named facial expression."""
    if view == "back":
        return {}
    out = {}
    bw = 3.4 if body == "masculine" else 1.9 if body == "feminine" else 2.6
    if view == "profile":
        ex = width * 0.44
        mx = width * 0.56
        def _peyes(wide=1.0, droop=0.0, pupil_scale=1.0, look_x=1.5, look_y=0.0):
            top_y = -38 - 4 * (wide - 1.0) + droop * 4
            bot_y = -28 + 3 * (wide - 1.0)
            return [
                contour(INK, (ex - 6, -34 + droop * 2), (ex - 1, top_y, ex + 6, top_y, ex + 10, -34 + droop * 2),
                        (ex + 5, bot_y, ex - 2, bot_y, ex - 6, -34 + droop * 2)),
                contour("#ebe0d6", (ex - 4, -34 + droop * 2), (ex, top_y + 1, ex + 5, top_y + 1, ex + 8, -34 + droop * 2),
                        (ex + 4, bot_y - 1, ex - 1, bot_y - 1, ex - 4, -34 + droop * 2)),
                ellipse(iris, (ex + 0.5 + look_x, -37 + look_y, ex + 6.5 + look_x, -30 + look_y)),
                ellipse(INK, (ex + 2 + look_x, -35.5 + look_y, ex + 2 + 3.0 * pupil_scale + look_x, -31.5 + look_y)),
                ellipse("#fffdf7", (ex + 2 + look_x, -35.5 + look_y, ex + 3.4 + look_x, -34 + look_y)),
            ]
        out["surpreso"] = {
            "brows": [contour(hair, (ex - 6, -47), (ex, -53, ex + 6, -53, ex + 11, -47), weight=bw)],
            "eyes": _peyes(wide=1.5, pupil_scale=0.85),
            "mouth": [ellipse("#462237", (mx - 4, -14, mx + 6, -1)), ellipse("#f3829f", (mx - 2, -7, mx + 4, -2))],
        }
        out["assustado"] = {
            "brows": [contour(hair, (ex - 6, -42), (ex, -50, ex + 6, -50, ex + 11, -45), weight=bw)],
            "eyes": _peyes(wide=1.6, pupil_scale=0.65),
            "mouth": [contour("#462237", (mx - 6, -11), (mx, -15, mx + 5, -15, mx + 8, -11), (mx + 5, -4, mx - 3, -4, mx - 6, -11))],
        }
        out["triste"] = {
            "brows": [contour(hair, (ex - 6, -39), (ex, -43, ex + 6, -44, ex + 11, -43), weight=bw)],
            "eyes": _peyes(wide=0.85, droop=0.9),
            "mouth": [contour("#432638", (mx - 5, -7), (mx, -12, mx + 4, -12, mx + 7, -8), weight=1.8)],
        }
        out["bravo"] = {
            "brows": [contour(hair, (ex - 6, -47), (ex, -44, ex + 6, -42, ex + 11, -40), weight=bw + 0.5)],
            "eyes": _peyes(wide=0.8, droop=0.6),
            "mouth": [contour("#432638", (mx - 6, -8), (mx, -12, mx + 5, -12, mx + 8, -8), weight=2.0)],
        }
        out["pensativo"] = {
            "brows": [contour(hair, (ex - 6, -45), (ex, -49, ex + 6, -49, ex + 11, -45), weight=bw)],
            "eyes": _peyes(wide=0.95, look_x=2.0, look_y=-1.5),
            "mouth": [contour("#432638", (mx - 4, -10), (mx, -10, mx + 4, -11, mx + 7, -11), weight=1.7)],
        }
        out["aliviado"] = {
            "brows": [contour(hair, (ex - 6, -44), (ex, -48, ex + 6, -48, ex + 11, -44), weight=bw)],
            "eyes": [contour(INK, (ex - 5, -33), (ex, -38, ex + 6, -38, ex + 10, -33), weight=2.1)],
            "mouth": [contour("#432638", (mx - 6, -12), (mx, -7, mx + 4, -7, mx + 7, -12), weight=1.8)],
        }
        return out

    shift = 9 if view == "three_quarter" else 0
    xs = ((-1, -width * 0.40 + shift, 1.0), (1, width * 0.44 + shift * 0.72, 0.78)) if view == "three_quarter" else ((-1, -width * 0.47, 1.0), (1, width * 0.47, 1.0))

    def _eyes(wide=1.0, droop=0.0, pupil_scale=1.0, look_x=0.0, look_y=0.0):
        res = []
        for _, x, rx in xs:
            top_y = -38 - 4 * (wide - 1.0) + droop * 4
            bot_y = -28 + 3 * (wide - 1.0)
            res.extend([
                contour(INK, (x-10*rx, -34+droop*2), (x-5*rx, top_y, x+4*rx, top_y, x+10*rx, -34+droop*2),
                        (x+4*rx, bot_y, x-4*rx, bot_y, x-10*rx, -34+droop*2)),
                contour("#ebe0d6", (x-7*rx, -34+droop*2), (x-3*rx, top_y+1, x+2*rx, top_y+1, x+8*rx, -34+droop*2),
                        (x+1*rx, bot_y-1, x-3*rx, bot_y-1, x-7*rx, -34+droop*2)),
                ellipse(iris, (x-3.5*rx+look_x, -37+look_y, x+3.5*rx+look_x, -30+look_y)),
                ellipse(INK, (x-1.6*pupil_scale*rx+look_x, -35.5+look_y, x+1.6*pupil_scale*rx+look_x, -31.5+look_y)),
                ellipse("#fffdf7", (x-1.2*rx+look_x, -35.5+look_y, x+0.4*rx+look_x, -34+look_y)),
            ])
        return res

    # surpreso
    out["surpreso"] = {
        "brows": [contour(hair, (x-10*rx, -47), (x-4*rx, -54, x+4*rx, -54, x+10*rx, -47), weight=bw)
                  for _, x, rx in xs],
        "eyes": _eyes(wide=1.5, pupil_scale=0.85),
        "mouth": [ellipse("#462237", (-7 + shift, -14, 7 + shift, -1)), ellipse("#f3829f", (-4 + shift, -7, 4 + shift, -2))],
    }
    # assustado
    out["assustado"] = {
        "brows": [contour(hair, (x-10*rx, -44-3*s), (x-4*rx, -51, x+4*rx, -51, x+10*rx, -44+3*s), weight=bw)
                  for s, x, rx in xs],
        "eyes": _eyes(wide=1.6, pupil_scale=0.65),
        "mouth": [contour("#462237", (-11 + shift, -11), (-5 + shift, -16, 5 + shift, -16, 11 + shift, -11),
                          (6 + shift, -3, -6 + shift, -3, -11 + shift, -11))],
    }
    # triste
    out["triste"] = {
        "brows": [contour(hair, (x-10*rx, -41-3*s), (x-4*rx, -44, x+4*rx, -44, x+10*rx, -41+3*s), weight=bw)
                  for s, x, rx in xs],
        "eyes": _eyes(wide=0.85, droop=0.9),
        "mouth": [contour("#432638", (-8 + shift, -7), (-3 + shift, -12, 3 + shift, -12, 8 + shift, -7), weight=1.8)],
    }
    # bravo
    out["bravo"] = {
        "brows": [contour(hair, (x-10*rx, -45+4*s), (x-4*rx, -43, x+4*rx, -43, x+10*rx, -45-4*s), weight=bw+0.5)
                  for s, x, rx in xs],
        "eyes": _eyes(wide=0.8, droop=0.6),
        "mouth": [contour("#432638", (-9 + shift, -8), (-3 + shift, -12, 3 + shift, -12, 9 + shift, -8), weight=2.0)],
    }
    # pensativo
    out["pensativo"] = {
        "brows": [
            contour(hair, (xs[0][1]-10, -43), (xs[0][1]-4, -45, xs[0][1]+4, -45, xs[0][1]+10, -43), weight=bw),
            contour(hair, (xs[1][1]-10*xs[1][2], -46), (xs[1][1]-4*xs[1][2], -50, xs[1][1]+4*xs[1][2], -50, xs[1][1]+10*xs[1][2], -46), weight=bw),
        ],
        "eyes": _eyes(wide=0.95, look_x=2.0, look_y=-1.5),
        "mouth": [contour("#432638", (-6 + shift, -10), (-2 + shift, -10, 3 + shift, -11, 7 + shift, -11), weight=1.7)],
    }
    # aliviado
    out["aliviado"] = {
        "brows": [contour(hair, (x-10*rx, -44), (x-4*rx, -48, x+4*rx, -48, x+10*rx, -44), weight=bw)
                  for _, x, rx in xs],
        "eyes": [contour(INK, (x-9*rx, -33), (x-3*rx, -38, x+3*rx, -38, x+9*rx, -33), weight=2.1)
                 for _, x, rx in xs],
        "mouth": [contour("#432638", (-9 + shift, -12), (-3 + shift, -7, 3 + shift, -7, 9 + shift, -12), weight=1.8)],
    }
    return out


def front_hair(style, w, color, view="front"):
    if style == "bald":
        return []
    if style == "clown_tufts":
        if view == "profile":
            return [
                ellipse(INK, (-w * 0.90, -72, -w * 0.48, -48)),
                ellipse(color, (-w * 0.86, -69, -w * 0.52, -51)),
                ellipse(INK, (-w * 0.74, -56, -w * 0.34, -36)),
                ellipse(color, (-w * 0.70, -53, -w * 0.38, -39)),
            ]
        if view == "three_quarter":
            return [
                ellipse(INK, (-w - 11, -72, -w + 5, -48)),
                ellipse(color, (-w - 8, -69, -w + 2, -51)),
                ellipse(INK, (w - 4, -70, w + 9, -50)),
                ellipse(color, (w - 2, -67, w + 6, -53)),
            ]
        return [
            ellipse(INK, (-w - 12, -72, -w + 4, -48)),
            ellipse(INK, (w - 4, -72, w + 12, -48)),
            ellipse(color, (-w - 9, -69, -w + 1, -51)),
            ellipse(color, (w - 1, -69, w + 9, -51)),
            ellipse(INK, (-w - 10, -54, -w + 2, -36)),
            ellipse(INK, (w - 2, -54, w + 10, -36)),
            ellipse(color, (-w - 7, -51, -w, -39)),
            ellipse(color, (w, -51, w + 7, -39)),
        ]
    if view == "profile":
        if style == "curly":
            return [ellipse(color, (-w * 0.90 + i * 13, -84 - (i % 2) * 6, -w * 0.90 + 18 + i * 13, -54 - (i % 2) * 6))
                    for i in range(4)]
        if style in ("ponytail", "bun"):
            extra = [] if style == "ponytail" else [ellipse(INK, (-w * 0.85, -104, -w * 0.15, -72)),
                                                   ellipse(color, (-w * 0.80, -101, -w * 0.20, -75))]
            return [*extra, contour(color, (-w * 0.88, -44), (-w * 0.92, -88, w * 0.65, -90, w * 0.70, -48),
                                    (w * 0.50, -48), (w * 0.30, -64, -10, -62, -w * 0.45, -42), (-w * 0.88, -44))]
        if style == "spiky":
            return [contour(color, (-w * 0.86, -44), (-w * 0.80, -76), (-w * 0.45, -96), (-8, -84),
                            (10, -102), (24, -84), (w * 0.85, -72), (w * 0.72, -46),
                            (w * 0.42, -56), (4, -62), (-w * 0.45, -52), (-w * 0.86, -44))]
        return [
            contour(color, (-w * 0.90, -34), (-w * 0.94, -86, w * 0.66, -90, w * 0.72, -46),
                    (w * 0.48, -46), (w * 0.35, -62, 6, -64, -10, -48),
                    (-18, -36), (-22, -22), (-w * 0.72, -18), (-w * 0.90, -34)),
            contour("#ffffff42", (-w * 0.45, -64), (-w * 0.10, -78, w * 0.22, -78, w * 0.45, -66), weight=2.8),
        ]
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


def aviators(w, view="front"):
    if view == "profile":
        x = w * 0.44
        return [
            contour(GOLD, (-10, -35), (x - 8, -38), weight=2.4),
            contour("#243853", (x - 8, -41), (x + 12, -40), (x + 15, -26), (x + 2, -20), (x - 10, -28)),
            contour("#64d9e0", (x - 5, -38), (x + 8, -39), (x + 1, -31), (x - 6, -33)),
            contour(GOLD, (x - 8, -41), (x + 12, -40), (x + 15, -26), (x + 2, -20), (x - 10, -28), weight=2.0),
        ]
    shift = 9 if view == "three_quarter" else 0
    art = [
        contour(GOLD, (-9 + shift, -37), (shift, -43, 3 + shift, -43, 9 + shift, -37), weight=2.7),
        contour(GOLD, (-8 + shift, -33), (shift, -36, 4 + shift, -36, 8 + shift, -33), weight=2.2),
    ]
    xs = (-w * 0.40 + shift, w * 0.44 + shift * 0.72) if view == "three_quarter" else (-w * 0.49, w * 0.49)
    for idx, x in enumerate(xs):
        rx = 0.78 if (view == "three_quarter" and idx == 1) else 1.0
        start = (x - 17 * rx, -41)
        lens = ((x - 9 * rx, -44, x + 8 * rx, -43, x + 16 * rx, -40),
                (x + 21 * rx, -27, x + 8 * rx, -20, x, -20),
                (x - 11 * rx, -20, x - 20 * rx, -30, x - 17 * rx, -41))
        art.extend([
            contour("#243853", start, *lens),
            contour("#64d9e0", (x - 14 * rx, -38), (x + 10 * rx, -40), (x - 4 * rx, -32), (x - 13 * rx, -34)),
            contour(GOLD, start, *lens, weight=2.0),
        ])
    return art


def sweat_drop():
    """Glossy teardrop sweat bead centered at (0, 0) for animated facial trickle."""
    return [
        contour(INK, (0, -7.5), (4.5, -1.0, 5.2, 4.5, 0, 6.2), (-5.2, 4.5, -4.5, -1.0, 0, -7.5)),
        contour("#8bd8fa", (0, -5.2), (3.1, -0.5, 3.6, 3.3, 0, 4.4), (-3.6, 3.3, -3.1, -0.5, 0, -5.2)),
        ellipse("#f0fbff", (-1.6, -1.0, 0.5, 2.2)),
    ]


def guitar(view="front"):
    if view == "back":
        # Guitar rests on the chest (behind the torso from behind); headstock and lower bout peek out + strap across back.
        art = [
            contour(INK, (-7, -30), (-113, -79), (-119, -93), (-140, -99), (-144, -90),
                    (-128, -71), (-117, -68), (-13, -18)),
            contour("#522f40", (-7, -27), (-116, -81), (-121, -73), (-12, -20)),
            contour("#a83c5e", (-121, -89), (-137, -95), (-140, -90), (-126, -76), (-120, -77)),
            contour(INK, (60, -56), (27, -39), (-9, -52), (-50, -69), (-39, -40), (-65, -33),
                    (-38, -13), (-52, 18), (-12, 4), (25, 32), (25, 10), (65, 4),
                    (42, -20), (60, -56)),
            contour("#a62858", (54, -49), (26, -33), (-11, -45), (-45, -63), (-33, -36),
                    (-57, -31), (-31, -12), (-45, 12), (-12, -2), (20, 24), (21, 6),
                    (58, 2), (35, -20)),
        ]
        return art
    if view == "profile":
        # Side-3/4 view of electric guitar held in front of torso (+x), with body thickness and forward-angled neck.
        art = [
            contour(INK, (16, -36), (68, -74), (74, -88), (92, -94), (96, -85),
                    (82, -67), (73, -64), (24, -24)),
            contour("#6f4357", (18, -33), (71, -74), (76, -67), (24, -26)),
            contour("#eb6c8d", (75, -83), (90, -89), (92, -85), (80, -71), (75, -72)),
            # Dark side-thickness slab of the guitar body
            contour(INK, (-4, -44), (18, -50), (38, -42), (44, -22), (34, 8), (12, 22), (-6, 12), (-10, -18)),
            contour("#881f4c", (-1, -41), (16, -46), (34, -39), (39, -22), (30, 5), (12, 17), (-3, 9), (-6, -18)),
            # Front bevel face angled forward (+x)
            contour("#e7427d", (8, -40), (24, -44), (36, -36), (39, -20), (31, 4), (16, 14), (4, 4), (4, -20)),
            contour("#ff98b6", (12, -36), (24, -39), (28, -22), (16, 4), (9, -8)),
            contour(INK, (15, -20), (22, -24), (27, -14), (20, -10)),
            ellipse(GOLD, (24, -8, 30, -2)),
        ]
        for i in range(4):
            art.append(contour("#fff4d5a8", (14 + i * 1.5, -14 + i * 1.4),
                               (82 + i * 1.4, -82 + i * 1.4), weight=0.75))
        for i in range(1, 6):
            x, y = 32 + 8.5 * i, -44 - 5.8 * i
            art.append(contour("#e1bdad82", (x - 1.2, y - 2.6), (x + 1.2, y + 2.6), weight=1.1))
        return art
    if view == "three_quarter":
        art = [
            contour(INK, (10, -30), (92, -73), (98, -86), (116, -92), (120, -83),
                    (106, -66), (96, -63), (15, -19)),
            contour("#6f4357", (10, -27), (95, -75), (99, -67), (14, -20)),
            contour("#eb6c8d", (99, -82), (113, -88), (116, -83), (104, -70), (99, -71)),
            # Side depth slab on the left edge (-x) in 3/4 view
            contour(INK, (-48, -52), (-20, -37), (10, -49), (44, -64), (34, -37), (54, -30),
                    (32, -12), (44, 15), (12, 3), (-20, 28), (-22, 8), (-52, 2), (-32, -19), (-48, -52)),
            contour("#8f2250", (-44, -47), (-19, -34), (10, -45), (40, -59), (30, -35), (49, -29),
                    (28, -12), (39, 11), (12, 0), (-18, 22), (-20, 6), (-46, 0), (-28, -19)),
            contour("#e7427d", (-37, -44), (-14, -32), (14, -43), (40, -57), (31, -35),
                    (49, -29), (28, -12), (39, 11), (13, -2), (-14, 20), (-15, 4),
                    (-42, 0), (-24, -19)),
            contour("#ff98b6", (-36, -43), (-14, -27), (18, -40), (-7, -14),
                    (-14, 20), (-16, 4), (-41, 0), (-23, -19)),
            contour(INK, (-8, -18), (-2, -23), (7, -11), (1, -5)),
            contour(INK, (6, -27), (12, -32), (20, -21), (14, -16)),
            ellipse(GOLD, (18, -11, 24, -5)),
            ellipse(GOLD, (28, -18, 34, -12)),
        ]
        for i in range(4):
            art.append(contour("#fff4d5a8", (-12 + i * 1.8, -8 + i * 1.5),
                               (108 + i * 1.4, -81 + i * 1.4), weight=0.75))
        for i in range(1, 6):
            x, y = 36 + 10 * i, -43 - 5.2 * i
            art.append(contour("#e1bdad82", (x - 1.3, y - 2.8), (x + 1.3, y + 2.8), weight=1.15))
        return art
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


def guitar_strap(width, length):
    """Diagonal guitar strap across the back when the guitar is worn in front."""
    w, h = width, length
    return [
        contour(INK, (-w * 0.72, -h + 6), (-w * 0.56, -h + 4), (w * 0.74, -22), (w * 0.68, -12)),
        contour("#462c38", (-w * 0.69, -h + 8), (-w * 0.59, -h + 6), (w * 0.70, -20), (w * 0.65, -14)),
        contour(GOLD, (-w * 0.12, -h * 0.62), (w * 0.04, -h * 0.56), weight=2.2),
    ]


def breastplate(width, length, metal, trim, view="front"):
    """Model the chest as a curved plate with a raised rim and lower lames."""
    w, h = width, length
    if view == "back":
        return [
            contour(INK, (-w-4, -h+19), (-w-2, -h+11, -26, -h+4, -19, -h+5),
                    (0, -h+8), (19, -h+5), (26, -h+4, w+2, -h+11, w+4, -h+19),
                    (w+2, -h+43, w-16, -44, w-9, -28), (w-3, 4), (22, 17),
                    (-22, 17), (-w+3, 4), (-w+9, -28), (-w+16, -44, -w-2, -h+43, -w-4, -h+19)),
            contour(metal, (-w+1, -h+19), (-w+2, -h+13, -24, -h+9, -18, -h+9),
                    (0, -h+11), (18, -h+9), (24, -h+9, w-2, -h+13, w-1, -h+19),
                    (w-2, -h+42, w-18, -43, w-13, -29), (w-7, 3), (20, 13),
                    (-20, 13), (-w+7, 3), (-w+13, -29), (-w+18, -43, -w+2, -h+42, -w+1, -h+19)),
            contour("#141c3562", (0, -h+11), (15, -h+11, w-8, -h+13, w-2, -h+21),
                    (w-2, -h+43, w-18, -46, w-13, -30), (w-7, 3), (20, 13), (0, 13)),
            contour("#17203488", (0, -h+11), (0, -15), weight=2.4),
            contour("#c6d8ea60", (-2, -h+13), (-2, -16), weight=1.4),
            contour(trim, (-20, -h+9), (0, -h+13), (20, -h+9), weight=2.4),
            *[contour("#172034aa", (-w+13, y), (-15, y+6, 15, y+6, w-13, y), weight=3.6)
              for y in (-40, -29)],
            *[contour("#c6d8ea65", (-w+14, y+2), (-15, y+8, 15, y+8, w-14, y+2), weight=1.5)
              for y in (-40, -29)],
            contour("#262237", (-w+10, -15), (w-10, -15), (w-7, -6), (-w+7, -6)),
            contour("#746052", (-w+8, -12), (w-8, -12), (w-7, -8), (-w+7, -8)),
            *[ellipse(trim, (x-2, -h+21, x+2, -h+25)) for x in (-w+8, w-8)],
        ]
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


def grip(skin, view="front", side=1):
    if view == "back":
        return [
            contour(INK, (-9, -4), (7, -4), (10, 2), (10, 12), (5, 18), (-6, 18), (-10, 12)),
            contour(skin, (-6, -2), (5, -2), (8, 3), (8, 11), (4, 15), (-5, 15), (-7, 11)),
            contour("#ffffff56", (-4, 2), (4, 2), weight=1.5),
            contour("#39283e42", (-5, 8), (5, 8), weight=1.2),
        ]
    if view == "profile":
        return [
            contour(INK, (-8, -4), (6, -4), (11, 1), (11, 12), (5, 18), (-6, 18), (-9, 11)),
            contour(skin, (-6, -2), (4, -2), (9, 2), (9, 11), (4, 15), (-4, 15), (-7, 10)),
            contour("#39283e5e", (2, 2), (7, 4), (7, 9), (1, 11), weight=1.4),
            contour("#39283e48", (-4, 6), (4, 6), weight=1.2),
            contour("#ffffff4c", (-5, 1), (-5, 9), weight=1.3),
        ]
    return [
        contour(INK, (-9,-4), (7,-4), (11,2), (11,12), (5,18), (-6,18), (-10,12)),
        contour(skin, (-6,-2), (6,-2), (9,3), (9,11), (4,15), (-5,15), (-7,11)),
        contour("#39283e66", (-5,5), (5,5), (7,9), weight=1.5),
        contour("#39283e66", (-5,10), (4,10), weight=1.4),
    ]


def sword(accent, view="front", side=1):
    # The origin is the centre of the handle, so the fist closes around it:
    # crossguard just above the fist, pommel just below.
    def up(*points):
        return [tuple(v - 16 if i % 2 else v for i, v in enumerate(point)) for point in points]
    if view == "profile":
        return [
            contour(INK, *up((-4, 11), (-4, -88), (1, -104), (5, -86), (4, 11))),
            contour("#9cb3c5", *up((-2, 9), (-2, -86), (1, -98), (3, -86), (2, 9))),
            contour("#edf4ed", *up((2, -93), (2, 8)), weight=1.8),
            contour(INK, *up((-10, 2), (10, 2), (10, 9), (4, 12), (4, 23), (-4, 23), (-4, 12), (-10, 9))),
            contour(accent, *up((-8, 4), (8, 4), (8, 7), (0, 9), (-8, 7))),
            ellipse(INK, (-12, -16, -5, -9)), ellipse(accent, (-10, -14, -7, -11)),
            ellipse(INK, (5, -16, 12, -9)), ellipse(accent, (7, -14, 10, -11)),
            contour("#70495b", *up((-2, 10), (2, 10), (2, 21), (-2, 21))),
            ellipse(accent, (-5, 3, 5, 12)),
        ]
    if view == "three_quarter":
        return [
            contour(INK, *up((-5.5, 11), (-5, -89), (0.5, -104), (5.5, -88), (5.5, 11))),
            contour("#99b0c2", *up((-3.5, 9), (-3, -88), (0.5, -98), (3.5, -88), (3.5, 9))),
            contour("#edf4ed", *up((1.5, -95), (1.5, 8)), weight=2.0),
            contour(INK, *up((-13, 3), (14, 1), (14, 8), (5, 13), (5, 23), (-5, 23), (-5, 13), (-13, 10))),
            contour(accent, *up((-11, 5), (11, 3), (11, 6), (0, 9), (-11, 8))),
            contour("#70495b", *up((-3, 10), (3, 10), (3, 21), (-3, 21))),
            ellipse(accent, (-5, 3, 5, 12)),
        ]
    if view == "back":
        return [
            contour(INK, *up((-7, 11), (-6, -89), (0, -104), (6, -89), (7, 11))),
            contour("#889eb0", *up((-4, 9), (-3, -88), (0, -98), (3, -88), (4, 9))),
            contour("#687e90", *up((0, -96), (0, 8)), weight=2.1),
            contour(INK, *up((-17, 2), (17, 2), (17, 9), (5, 13), (5, 23), (-5, 23), (-5, 13), (-17, 9))),
            contour(mix(accent, "#000000", 0.22), *up((-14, 4), (14, 4), (14, 7), (0, 10), (-14, 7))),
            contour("#573847", *up((-3, 10), (3, 10), (3, 21), (-3, 21))),
            ellipse(mix(accent, "#000000", 0.2), (-5, 3, 5, 12)),
        ]
    return [
        contour(INK, *up((-7,11), (-6,-89), (0,-104), (6,-89), (7,11))),
        contour("#a6bccd", *up((-4,9), (-3,-88), (0,-98), (3,-88), (4,9))),
        contour("#edf4ed", *up((0,-96), (0,8)), weight=2.3),
        contour(INK, *up((-17,2), (17,2), (17,9), (5,13), (5,23), (-5,23), (-5,13), (-17,9))),
        contour(accent, *up((-14,4), (14,4), (14,7), (0,10), (-14,7))),
        contour("#70495b", *up((-3,10), (3,10), (3,21), (-3,21))),
        ellipse(accent, (-5,3,5,12)),
    ]


def sun_shield(metal, trim, view="front", side=1):
    if view == "profile":
        # Side-edge profile of the shield facing +x: curved face, rim thickness, domed boss protruding +x.
        return [
            contour(INK, (-8, -32), (-2, -40), (7, -34), (10, 0), (6, 28), (-2, 39), (-8, 31), (-5, 0)),
            contour("#4f3830", (-5, -30), (0, -37), (2, -32), (4, 0), (1, 26), (-2, 35), (-5, 29), (-3, 0)),
            contour(trim, (1, -34), (5, -32), (8, 0), (4, 27), (0, 35), (2, 0)),
            contour(metal, (3, -27), (6, -25), (8, 0), (5, 22), (2, 26), (4, 0)),
            contour(INK, (5, -10), (14, -5), (14, 5), (5, 10)),
            contour(trim, (5, -7), (12, -3), (12, 3), (5, 7)),
            ellipse("#fff4c2", (8, -4, 11, -1)),
        ]
    if view == "three_quarter":
        sx = 0.66
        ox = 4
        return [
            contour(INK, (-29*sx+ox,-32), (ox,-40), (29*sx+ox,-32), (27*sx+ox,6), (15*sx+ox,29), (ox,39), (-15*sx+ox,29), (-27*sx+ox,6)),
            # Visible rim thickness on the -x edge
            contour("#4f3830", (-27*sx+ox-3,-30), (-25*sx+ox,-31), (-23*sx+ox,5), (-13*sx+ox,27), (ox-2,35), (-15*sx+ox-2,28), (-25*sx+ox-3,5)),
            contour(trim, (-26*sx+ox,-30), (ox,-37), (26*sx+ox,-30), (24*sx+ox,5), (13*sx+ox,27), (ox,35), (-13*sx+ox,27), (-24*sx+ox,5)),
            contour(metal, (-21*sx+ox,-26), (ox,-31), (21*sx+ox,-26), (19*sx+ox,4), (10*sx+ox,23), (ox,29), (-10*sx+ox,23), (-19*sx+ox,4)),
            contour("#111b385c", (ox,-31), (21*sx+ox,-26), (19*sx+ox,4), (10*sx+ox,23), (ox,29)),
            *[contour(trim, (ox+2,0), (ox+2+18*sx*math.cos(i*math.pi/4),18*math.sin(i*math.pi/4)), weight=2.3)
              for i in range(8)],
            ellipse(INK, (ox+2-10*sx,-10,ox+4+10*sx,10)),
            ellipse(trim, (ox+2-7*sx,-7,ox+4+7*sx,7)),
            ellipse("#fff4c2", (ox-2,-5,ox+4,0)),
        ]
    if view == "back":
        # Inside/back of the shield: wood & leather backing with two horizontal arm straps.
        return [
            contour(INK, (-29,-32), (0,-40), (29,-32), (27,6), (15,29), (0,39), (-15,29), (-27,6)),
            contour(mix(trim, "#000000", 0.25), (-26,-30), (0,-37), (26,-30), (24,5), (13,27), (0,35), (-13,27), (-24,5)),
            contour("#4e362c", (-21,-26), (0,-31), (21,-26), (19,4), (10,23), (0,29), (-10,23), (-19,4)),
            *[contour("#2e1e1875", (x, -26), (x, 22), weight=1.6) for x in (-10, 0, 10)],
            *[ellipse(INK, (x-2,y-2,x+2,y+2)) for x,y in ((-24,-26),(24,-26),(-21,7),(21,7),(0,33))],
            # Forearm & grip straps across the inner face
            contour(INK, (-18, -14), (18, -14), (18, -6), (-18, -6)),
            contour("#7a4f36", (-16, -12), (16, -12), (16, -8), (-16, -8)),
            contour(INK, (-16, 7), (16, 7), (16, 15), (-16, 15)),
            contour("#7a4f36", (-14, 9), (14, 9), (14, 13), (-14, 13)),
            ellipse(trim, (-14, -12, -10, -8)),
            ellipse(trim, (10, 9, 14, 13)),
        ]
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
