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


def outlined(fill, weight, *points):
    """Filled shape with an even ink rim around it.

    Thick lines made of many short segments leave hairline gaps, so round dots seal each vertex.
    """
    rim = contour(INK, *points, points[0][-2:])
    half = weight / 2
    return [
        contour(INK, *points, points[0][-2:], weight=weight),
        *(ellipse(INK, (x - half, y - half, x + half, y + half)) for x, y in rim["points"]),
        contour(fill, *points),
    ]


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


def shoe(side, accent, x=0, y=0, view="front", color=SHOE, style="classic"):
    """Shoe centred on the ankle: front view turns toe outward; 3/4 and profile face +x; back shows heel."""
    sole = mix(color, "#000000", 0.45) if style == "boots" else "#f1ede4" if style == "sneakers" else mix(color, "#000000", 0.28)
    top_y = y - 15 if style == "boots" else y - 8 if style == "slippers" else y - 10
    top_fill_y = top_y + 2
    if view == "back":
        extra_l = max(0, -side) * 2
        extra_r = max(0, side) * 2
        shapes = [
            contour(INK, (x - 12, top_y), (x + 12, top_y), (x + 14 + extra_r, y + 4),
                    (x + 13 + extra_r, y + 11), (x - 13 - extra_l, y + 11),
                    (x - 14 - extra_l, y + 4)),
            contour(color, (x - 9, top_fill_y), (x + 9, top_fill_y), (x + 11 + extra_r, y + 3),
                    (x + 10 + extra_r, y + 8), (x - 10 - extra_l, y + 8),
                    (x - 11 - extra_l, y + 3)),
            contour(sole, (x - 10, y + 5), (x + 10, y + 5), weight=2.8 if style == "sneakers" else 2.2),
        ]
        if style == "slippers":
            cuff = mix(color, "#ffffff", 0.35)
            shapes.append(contour(cuff, (x - 9, top_fill_y), (x + 9, top_fill_y), weight=3.2))
        else:
            shapes.extend([
                contour(accent, (x - 4, top_fill_y + 3), (x + 4, top_fill_y + 3), weight=2.0),
                contour("#00000044", (x, top_fill_y + 1), (x, y + 4), weight=1.5),
            ])
        return shapes
    if view == "profile":
        shapes = [
            contour(INK, (x - 13, top_y), (x + 10, top_y), (x + 16, y - 3), (x + 25, y + 1),
                    (x + 26, y + 11), (x - 14, y + 11), (x - 15, y + 2)),
            contour(color, (x - 10, top_fill_y), (x + 8, top_fill_y), (x + 13, y - 1), (x + 21, y + 3),
                    (x + 22, y + 8), (x - 11, y + 8), (x - 12, y + 2)),
        ]
    elif view == "three_quarter":
        shapes = [
            contour(INK, (x - 12, top_y), (x + 10, top_y), (x + 15, y - 3), (x + 22, y + 1),
                    (x + 23, y + 11), (x - 13, y + 11), (x - 14, y + 2)),
            contour(color, (x - 9, top_fill_y), (x + 8, top_fill_y), (x + 12, y - 1), (x + 18, y + 3),
                    (x + 19, y + 8), (x - 10, y + 8), (x - 11, y + 2)),
        ]
    else:
        def m(*points):
            return [tuple(v * side + x if i % 2 == 0 else v + y for i, v in enumerate(point)) for point in points]
        shapes = [
            contour(INK, *m((-12, top_y), (11, top_y), (14, -3), (20, 1), (21, 11), (-14, 11), (-15, 2))),
            contour(color, *m((-9, top_fill_y), (9, top_fill_y), (12, -1), (17, 3), (18, 8), (-11, 8), (-12, 2))),
        ]
    if style == "sneakers":
        if view == "front":
            shapes.extend([
                contour(sole, *m((-11, 5), (18, 5), (18, 8), (-11, 8))),
                contour(sole, *m((10, 1), (17, 3), (18, 8), (11, 8))),
                contour(accent, *m((-3, 0), (6, 3)), weight=2.2),
                contour(sole, *m((-3, -5), (6, -5)), weight=1.6),
                contour(sole, *m((-2, -2), (7, -2)), weight=1.6),
            ])
        else:
            toe = 22 if view == "profile" else 19
            shapes.extend([
                contour(sole, (x - 11, y + 5), (x + toe, y + 5), (x + toe, y + 8), (x - 11, y + 8)),
                contour(sole, (x + toe - 7, y + 1), (x + toe - 1, y + 3), (x + toe, y + 8), (x + toe - 6, y + 8)),
                contour(accent, (x - 2, y), (x + 8, y + 3), weight=2.2),
                contour(sole, (x + 6, y - 5), (x + 11, y - 6), weight=1.7),
                contour(sole, (x + 9, y - 3), (x + 14, y - 4), weight=1.7),
                contour(sole, (x + 12, y - 1), (x + 16, y - 2), weight=1.7),
                contour(sole, (x + 4, y - 8), (x + 8, y - 7), (x + 11, y - 9), weight=1.5),
            ])
    elif style == "boots":
        if view == "front":
            shapes.extend([
                contour(sole, *m((-12, 5), (18, 5), (18, 9), (-12, 9))),
                contour(accent, *m((-8, top_fill_y + 2), (8, top_fill_y + 2)), weight=2.2),
                contour("#00000044", *m((1, -4), (6, 2)), weight=1.8),
            ])
        else:
            toe = 22 if view == "profile" else 19
            shapes.extend([
                contour(sole, (x - 11, y + 5), (x + toe, y + 5), (x + toe, y + 9), (x - 11, y + 9)),
                contour(accent, (x - 9, top_fill_y + 2), (x + 7, top_fill_y + 2), weight=2.2),
                contour("#00000044", (x + 2, y - 5), (x + 8, y + 2), weight=1.8),
            ])
    elif style == "slippers":
        cuff = mix(color, "#ffffff", 0.36)
        if view == "front":
            shapes.extend([
                contour(cuff, *m((-10, top_fill_y), (10, top_fill_y), (9, top_fill_y + 4), (-9, top_fill_y + 4))),
                contour(sole, *m((-10, 6), (17, 6)), weight=2.4),
            ])
        else:
            toe = 21 if view == "profile" else 18
            shapes.extend([
                contour(cuff, (x - 10, top_fill_y), (x + 8, top_fill_y), (x + 7, top_fill_y + 4), (x - 9, top_fill_y + 4)),
                contour(sole, (x - 10, y + 6), (x + toe, y + 6), weight=2.4),
            ])
    else:
        if view == "front":
            shapes.append(contour(accent, *m((2, 0), (10, 2)), weight=2))
        elif view == "profile":
            shapes.append(contour(accent, (x + 4, y), (x + 14, y + 2), weight=2))
        else:
            shapes.append(contour(accent, (x + 3, y), (x + 11, y + 2), weight=2))
    return shapes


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


def _leg_widths(width, view, pants_style, outfit, hip_scale):
    if view == "profile":
        top, ankle = 11 + width * 0.10, 9 + width * 0.08
    elif view == "three_quarter":
        top, ankle = 12 + width * 0.11, 10 + width * 0.08
    else:
        top, ankle = 12 + width * 0.12, 10 + width * 0.09
    top *= hip_scale
    ankle *= hip_scale
    if outfit not in ("dress", "nightgown"):
        if pants_style == "wide":
            top *= 1.12
            ankle = top * 1.02
        elif pants_style == "cargo":
            top *= 1.08
            ankle *= 1.12
        elif pants_style == "jogger":
            top *= 1.04
            ankle *= 0.80
        elif pants_style == "jeans":
            top *= 1.02
            ankle *= 0.96
    return top, ankle


def _pants_details(pants_style, outfit, leg_color, accent, hip, top, ankle, length, side, view,
                   foot_x=None, knee_y=None, foot_y=-10):
    fx = hip if foot_x is None else foot_x
    fy_off = foot_y - (-10)
    if outfit in ("dress", "nightgown"):
        return []
    if outfit == "pajamas":
        stars = _pajama_stars(
            [(fx, (knee_y - 18 + fy_off) * 0.55)] if knee_y is not None
            else [(hip, -length * 0.72), (hip + side * 2, -length * 0.36)]
        )
        return [*stars, contour("#fffdf7aa", (fx - ankle + 3, -18 + fy_off), (fx + ankle - 3, -18 + fy_off), weight=1.8)]
    if pants_style == "jeans":
        cuff = mix(leg_color, "#ffffff", 0.22)
        return [
            contour(INK, (fx - ankle + 1, -24 + fy_off), (fx + ankle - 1, -24 + fy_off),
                    (fx + ankle, -15 + fy_off), (fx - ankle, -15 + fy_off)),
            contour(cuff, (fx - ankle + 3, -23 + fy_off), (fx + ankle - 3, -23 + fy_off),
                    (fx + ankle - 2, -16 + fy_off), (fx - ankle + 2, -16 + fy_off)),
        ]
    if pants_style == "jogger":
        cuff = mix(leg_color, "#000000", 0.22)
        return [
            contour(INK, (fx - ankle, -25 + fy_off), (fx + ankle, -25 + fy_off),
                    (fx + ankle, -15 + fy_off), (fx - ankle, -15 + fy_off)),
            contour(cuff, (fx - ankle + 2, -23 + fy_off), (fx + ankle - 2, -23 + fy_off),
                    (fx + ankle - 2, -16 + fy_off), (fx - ankle + 2, -16 + fy_off)),
        ]
    if pants_style == "cargo" and view != "back":
        pocket = mix(leg_color, "#000000", 0.14)
        px_out = hip + side * (top - 1) if view == "front" else hip + side * (top - 2)
        px_in = hip + side * (top * 0.25)
        x0, x1 = sorted((px_in, px_out))
        y0 = (knee_y - 26) if knee_y is not None else (-length * 0.66)
        y1 = (knee_y - 6) if knee_y is not None else (-length * 0.48)
        return [
            contour(INK, (x0, y0), (x1, y0), (x1, y1), (x0, y1)),
            contour(pocket, (x0 + 2, y0 + 2), (x1 - 2, y0 + 2), (x1 - 2, y1 - 2), (x0 + 2, y1 - 2)),
            contour(INK, (x0 + 1, y0 + 6), (x1 - 1, y0 + 6), weight=1.6),
        ]
    if pants_style == "wide":
        return [
            contour("#00000024", (fx + side * 2, (knee_y or -length * 0.80)), (fx + side * 2, -20 + fy_off), weight=1.8),
            contour("#ffffff28", (fx - ankle + 3, -18 + fy_off), (fx + ankle - 3, -18 + fy_off), weight=1.6),
        ]
    return []


def legs(width, length, outfit, pants, skin, accent, hip_spread=0.44, view="front",
         pants_style="straight", shoe_color=SHOE, shoe_style="classic", hip_scale=1.0):
    """Standing legs: straight columns from hip to ankle, ankles directly under the hips."""
    art = []
    leg_color = skin if outfit in ("dress", "nightgown") else pants
    if view == "profile":
        hips = ((-1, -4.0), (1, 6.0))
    elif view == "three_quarter":
        hips = ((-1, -width * hip_spread * 0.72), (1, width * hip_spread * 0.72))
    else:
        hips = ((-1, -width * hip_spread), (1, width * hip_spread))
    top, ankle = _leg_widths(width, view, pants_style, outfit, hip_scale)
    leg_top = -length + 6 if outfit in ("dress", "nightgown") else -length - 11
    for side, hip in hips:
        art.extend([
            contour(INK, (hip - top, leg_top), (hip + top, leg_top),
                    (hip + ankle, -16), (hip - ankle, -16)),
            contour(leg_color, (hip - top + 3, leg_top + 1), (hip + top - 3, leg_top + 1),
                    (hip + ankle - 3, -14), (hip - ankle + 3, -14)),
            *(([contour("#00000024", (hip + ankle - 4, -length * 0.56), (hip + ankle - 4, -22), weight=2.4),
                contour("#0000002a", (hip - 6, -length * 0.48), (hip + 6, -length * 0.48), weight=1.6)])
              if view == "back"
              else [contour("#ffffff34", (hip - top + 6, -length * 0.57),
                            (hip - ankle + 5, -23), weight=2.3)]),
            *_pants_details(pants_style, outfit, leg_color, accent, hip, top, ankle, length, side, view),
            *shoe(side, accent, hip, -10, view=view, color=shoe_color, style=shoe_style),
        ])
    return art


def _bent_leg_shapes(leg_color, accent, hip, hip_y, knee_x, knee_y, foot_x, foot_y,
                     top, ankle, length, side, view, pants_style, outfit, shoe_color, shoe_style):
    """Draw a foreshortened bent leg (thigh + knee fold + shin + shoe) in front/3q/back."""
    if view == "back":
        return [
            contour(INK, (hip - top, hip_y - 2), (hip + top, hip_y - 2),
                    (knee_x + top + 1, knee_y + 7), (knee_x - top - 1, knee_y + 7)),
            contour(leg_color, (hip - top + 3, hip_y), (hip + top - 3, hip_y),
                    (knee_x + top - 2, knee_y + 4), (knee_x - top + 2, knee_y + 4)),
            contour(INK, (knee_x - top + 1, knee_y - 2), (knee_x + top - 1, knee_y - 2),
                    (foot_x + ankle, foot_y - 6), (foot_x - ankle, foot_y - 6)),
            contour(leg_color, (knee_x - top + 4, knee_y - 1), (knee_x + top - 4, knee_y - 1),
                    (foot_x + ankle - 3, foot_y - 4), (foot_x - ankle + 3, foot_y - 4)),
            contour("#0000002c", (knee_x - top + 4, knee_y + 2), (knee_x + top - 4, knee_y + 2), weight=2.0),
            *_pants_details(pants_style, outfit, leg_color, accent, hip, top, ankle, length, side, view,
                            foot_x=foot_x, knee_y=knee_y, foot_y=foot_y),
            *shoe(side, accent, foot_x, foot_y, view=view, color=shoe_color, style=shoe_style),
        ]
    return [
        contour(INK, (hip - top, hip_y), (hip + top, hip_y),
                (knee_x + top + 1, knee_y + 7), (knee_x - top - 1, knee_y + 7)),
        contour(leg_color, (hip - top + 3, hip_y + 2), (hip + top - 3, hip_y + 2),
                (knee_x + top - 2, knee_y + 4), (knee_x - top + 2, knee_y + 4)),
        contour(INK, (knee_x - top + 1, knee_y - 2), (knee_x + top - 1, knee_y - 2),
                (foot_x + ankle, foot_y - 6), (foot_x - ankle, foot_y - 6)),
        contour(leg_color, (knee_x - top + 4, knee_y - 1), (knee_x + top - 4, knee_y - 1),
                (foot_x + ankle - 3, foot_y - 4), (foot_x - ankle + 3, foot_y - 4)),
        contour("#0000002e", (knee_x - top + 4, knee_y + 3), (knee_x + top - 4, knee_y + 3), weight=2.2),
        contour("#ffffff32", (knee_x - top + 6, knee_y + 6), (foot_x - ankle + 5, foot_y - 12), weight=2.1),
        *_pants_details(pants_style, outfit, leg_color, accent, hip, top, ankle, length, side, view,
                        foot_x=foot_x, knee_y=knee_y, foot_y=foot_y),
        *shoe(side, accent, foot_x, foot_y, view=view, color=shoe_color, style=shoe_style),
    ]


def seated_legs(width, length, outfit, pants, skin, accent, hip_spread=0.44, view="front",
                pants_style="straight", shoe_color=SHOE, shoe_style="classic", hip_scale=1.0):
    """Seated legs in front/3-4/back: foreshortened thighs resting forward on seat, vertical shins to floor."""
    art = []
    leg_color = skin if outfit in ("dress", "nightgown") else pants
    seat_y = -length * 0.58
    knee_y = seat_y + length * 0.14
    if view == "three_quarter":
        hips = ((-1, -width * hip_spread * 0.72), (1, width * hip_spread * 0.72))
        kx_off = 18.0
    else:
        hips = ((-1, -width * hip_spread), (1, width * hip_spread))
        kx_off = 0.0
    top, ankle = _leg_widths(width, view, pants_style, outfit, hip_scale)

    for side, hip in hips:
        knee_x = hip + kx_off + (side * 2.5 if view != "three_quarter" else 0.0)
        foot_x = knee_x
        if view == "back":
            art.extend([
                contour(INK, (hip - top, seat_y - 11), (hip + top, seat_y - 11),
                        (foot_x + ankle, -16), (foot_x - ankle, -16)),
                contour(leg_color, (hip - top + 3, seat_y - 10), (hip + top - 3, seat_y - 10),
                        (foot_x + ankle - 3, -14), (foot_x - ankle + 3, -14)),
                *_pants_details(pants_style, outfit, leg_color, accent, hip, top, ankle, length, side, view,
                                foot_x=foot_x, knee_y=knee_y),
                *shoe(side, accent, foot_x, -10, view=view, color=shoe_color, style=shoe_style),
            ])
            continue
        art.extend(_bent_leg_shapes(
            leg_color, accent, hip, seat_y - 10, knee_x, knee_y, foot_x, -10,
            top, ankle, length, side, view, pants_style, outfit, shoe_color, shoe_style,
        ))
    return art


def squat_legs(width, length, outfit, pants, skin, accent, hip_spread=0.44, view="front",
               pants_style="straight", shoe_color=SHOE, shoe_style="classic", hip_scale=1.0):
    """Deep squat legs in front/3-4/back: hips low, knees bent outward/forward, feet planted at y=-10."""
    art = []
    leg_color = skin if outfit in ("dress", "nightgown") else pants
    hip_y = -length * 0.44 - 10
    knee_y = -length * 0.40
    top, ankle = _leg_widths(width, view, pants_style, outfit, hip_scale)
    if view == "three_quarter":
        hips = ((-1, -width * hip_spread * 0.72 - 5.0), (1, width * hip_spread * 0.72 - 5.0))
        for side, hip in hips:
            knee_x = hip + (14.0 if side < 0 else 28.0)
            foot_x = side * width * hip_spread * 0.72
            art.extend(_bent_leg_shapes(
                leg_color, accent, hip, hip_y, knee_x, knee_y + (2.0 if side > 0 else -4.0),
                foot_x, -10, top, ankle, length, side, view, pants_style, outfit, shoe_color, shoe_style,
            ))
        return art

    hips = ((-1, -width * hip_spread), (1, width * hip_spread))
    for side, hip in hips:
        knee_x = hip + side * (width * 0.24 + 16.0)
        foot_x = hip
        art.extend(_bent_leg_shapes(
            leg_color, accent, hip, hip_y, knee_x, knee_y, foot_x, -10,
            top, ankle, length, side, view, pants_style, outfit, shoe_color, shoe_style,
        ))
    return art


def seated_hold_legs(width, length, outfit, pants, skin, accent, hip_spread=0.44, view="front",
                     pants_style="straight", shoe_color=SHOE, shoe_style="classic", hip_scale=1.0):
    """Seated legs with right leg lifted under thigh/knee while left leg stays planted."""
    art = []
    leg_color = skin if outfit in ("dress", "nightgown") else pants
    seat_y = -length * 0.58
    rest_knee_y = seat_y + length * 0.14
    if view == "three_quarter":
        hips = ((-1, -width * hip_spread * 0.72), (1, width * hip_spread * 0.72))
        kx_off = 18.0
    else:
        hips = ((-1, -width * hip_spread), (1, width * hip_spread))
        kx_off = 0.0
    top, ankle = _leg_widths(width, view, pants_style, outfit, hip_scale)

    lifted_side = -1 if view == "back" else 1
    for side, hip in hips:
        if side != lifted_side:
            knee_x = hip + kx_off + (side * 2.5 if view != "three_quarter" else 0.0)
            foot_x = knee_x
            if view == "back":
                art.extend([
                    contour(INK, (hip - top, seat_y - 11), (hip + top, seat_y - 11),
                            (foot_x + ankle, -16), (foot_x - ankle, -16)),
                    contour(leg_color, (hip - top + 3, seat_y - 10), (hip + top - 3, seat_y - 10),
                            (foot_x + ankle - 3, -14), (foot_x - ankle + 3, -14)),
                    *_pants_details(pants_style, outfit, leg_color, accent, hip, top, ankle, length, side, view,
                                    foot_x=foot_x, knee_y=rest_knee_y),
                    *shoe(side, accent, foot_x, -10, view=view, color=shoe_color, style=shoe_style),
                ])
            else:
                art.extend(_bent_leg_shapes(
                    leg_color, accent, hip, seat_y - 10, knee_x, rest_knee_y, foot_x, -10,
                    top, ankle, length, side, view, pants_style, outfit, shoe_color, shoe_style,
                ))
        else:
            knee_x = hip + kx_off + (14.0 if view == "three_quarter" else side * 14.0)
            knee_y = seat_y - 15.0
            foot_x = knee_x + (10.0 if view == "three_quarter" else side * 6.0)
            foot_y = -36.0
            art.extend(_bent_leg_shapes(
                leg_color, accent, hip, seat_y - 10, knee_x, knee_y, foot_x, foot_y,
                top, ankle, length, side, view, pants_style, outfit, shoe_color, shoe_style,
            ))
    return art


def seated_tie_legs(width, length, outfit, pants, skin, accent, hip_spread=0.44, view="front",
                    pants_style="straight", shoe_color=SHOE, shoe_style="classic", hip_scale=1.0):
    """Seated legs with right foot propped forward/up slightly so hands reach the sneaker laces."""
    art = []
    leg_color = skin if outfit in ("dress", "nightgown") else pants
    seat_y = -length * 0.58
    rest_knee_y = seat_y + length * 0.14
    if view == "three_quarter":
        hips = ((-1, -width * hip_spread * 0.72), (1, width * hip_spread * 0.72))
        kx_off = 18.0
    else:
        hips = ((-1, -width * hip_spread), (1, width * hip_spread))
        kx_off = 0.0
    top, ankle = _leg_widths(width, view, pants_style, outfit, hip_scale)

    tie_side = -1 if view == "back" else 1
    for side, hip in hips:
        if side != tie_side:
            knee_x = hip + kx_off + (side * 2.5 if view != "three_quarter" else 0.0)
            foot_x = knee_x
            art.extend(_bent_leg_shapes(
                leg_color, accent, hip, seat_y - 10, knee_x, rest_knee_y, foot_x, -10,
                top, ankle, length, side, view, pants_style, outfit, shoe_color, shoe_style,
            ))
        else:
            knee_x = hip + kx_off + (5.0 if view == "three_quarter" else side * 7.0)
            knee_y = seat_y + 1.0
            foot_x = knee_x - (2.0 if view != "back" else -2.0)
            foot_y = -28.0
            art.extend(_bent_leg_shapes(
                leg_color, accent, hip, seat_y - 10, knee_x, knee_y, foot_x, foot_y,
                top, ankle, length, side, view, pants_style, outfit, shoe_color, shoe_style,
            ))
    return art


def _profile_torso(h, outfit, clothes, skin, accent, neck, body, shoulder, waist, hip):
    """Side view of the trunk: chest and belly on +x, back curving in at the waist on -x.

    The first six shapes are the plain body, like in the other views (robe and ranger reuse them).
    """
    w, wa, hp = shoulder * 0.56, waist * 0.60, hip * 0.60
    hem = 82 if outfit == "nightgown" else 38 if outfit == "dress" else 11
    hem_w = hp * (1.14 if outfit == "nightgown" else 1.16 if outfit == "dress" else 1.0)
    bust = w + (6 if body == "feminine" else 3)
    belly = wa + (5 if body == "masculine" else 2)
    back_neck, front_neck = -neck - 4, neck * 0.72
    back = ((back_neck, -h - 5), (-w * 0.80, -h + 1, -w - 3, -h + 12, -w - 3, -h + 30), (-w - 2, -h * 0.52, -wa * 0.82, -h * 0.42, -wa * 0.84, -28),
            (-wa * 0.90, -14, -hem_w - 1, hem - 14, -hem_w - 1, hem))
    front = ((hem_w + 2, hem), (hem_w + 2, hem - 14, belly + 1, -14, belly, -30), (belly, -h * 0.46, bust, -h * 0.50, bust, -h * 0.62),
             (bust, -h + 22, w * 0.72, -h + 6, front_neck + 2, -h - 1))
    bottom = (-hem_w * 0.5, hem + 8, hem_w * 0.6, hem + 8, hem_w + 2, hem)
    body_line = (*back, bottom, *front[1:])

    def edges(y):
        """Back and front x of the trunk at height y."""
        found = []
        for side in (contour(INK, *back)["points"], contour(INK, *front)["points"]):
            found.append(min(side, key=lambda point: abs(point[1] - y))[0])
        return found

    def band(fill, y0, y1, inset=0.5):
        (a0, b0), (a1, b1) = edges(y0), edges(y1)
        return contour(fill, (a0 + inset, y0), (b0 - inset, y0), (b1 - inset, y1), (a1 + inset, y1))

    def across(fill, y, weight):
        a, b = edges(y)
        return contour(fill, (a, y), ((a + b) / 2, y + 2), (b, y), weight=weight)

    def along_front(fill, inset, y0, y1, weight):
        return contour(fill, *((edges(y0 + (y1 - y0) * i / 6)[1] - inset, y0 + (y1 - y0) * i / 6) for i in range(7)), weight=weight)

    nape = ((back_neck - 1, -h - 20), (front_neck - 2, -h - 20), (front_neck + 1, -h - 3), (front_neck + 4, -h + 5),
            (0, -h + 10, -neck, -h + 3, back_neck, -h - 4))
    art = [
        contour(INK, *body_line, body_line[0], weight=7),
        contour(clothes, *body_line),
        contour("#ffffff30", (-w + 5, -h + 18), (-w + 3, -h + 34), (-wa * 0.60, -32), weight=2.4),
        contour("#0000002c", (edges(-34)[1] - 1, -34), (edges(-14)[1] - 1, -14), (hem_w, hem - 2), (hem_w * 0.2, hem + 4), (wa * 0.45, -30)),
        contour(skin, *nape),
        contour("#00000026", (back_neck, -h - 20), (front_neck - 2, -h - 20), (front_neck, -h - 10), (0, -h - 7), (back_neck, -h - 13)),
    ]
    collar = ((back_neck - 2, -h - 5), (-neck * 0.6, -h + 4, 0, -h + 9, front_neck + 5, -h + 4))
    hem_shine = contour("#ffffff48", (-hem_w * 0.7, hem + 1), (0, hem + 5, hem_w * 0.5, hem + 4, hem_w * 0.8, hem), weight=2)
    rib = mix(clothes, "#000000", 0.16)
    if outfit in ("tank", "nightgown"):
        strap = 5 if outfit == "tank" else 3
        art.extend([
            # Bare shoulder: the garment dips around the arm and hangs from a strap.
            contour(skin, (back_neck, -h - 4), (-w * 0.78, -h + 2, -w - 2.5, -h + 12, -w - 2.5, -h + 26),
                    (-w * 0.4, -h + 40, w * 0.5, -h + 40, edges(-h + 26)[1], -h + 26),
                    (edges(-h + 14)[1], -h + 14), (front_neck + 2, -h)),
            contour(clothes, (-w * 0.46 - strap, -h + 2), (-w * 0.46 + strap * 0.4, -h), (-w * 0.50, -h + 18, -w * 0.2, -h + 36, 0, -h + 36),
                    (w * 0.3, -h + 36, w * 0.5, -h + 20, w * 0.42, -h + 4), (w * 0.42 + strap, -h + 6),
                    (w * 0.7, -h + 18), (edges(-h + 30)[1], -h + 28), (edges(-h + 44)[1], -h + 44), (-w - 2.5, -h + 44), (-w - 2.5, -h + 26)),
            contour(accent, (w * 0.42 + strap, -h + 6), (w * 0.7, -h + 18), (edges(-h + 30)[1], -h + 28), weight=2.0),
        ])
        if outfit == "nightgown":
            art.append(contour(accent, (-hem_w + 3, hem - 4), (0, hem + 2), (hem_w - 2, hem - 4), weight=2.2))
        else:
            art.append(hem_shine)
        return art
    if outfit == "dress":
        art.extend([contour(INK, *collar, weight=2.0), across(accent, -14, 4.0), hem_shine])
    elif outfit == "jacket":
        art.extend([
            along_front(INK, 5, -h + 14, hem - 2, 2.4), along_front(accent, 8, -h + 18, hem - 4, 1.8),
            contour(INK, *collar, weight=6.5), contour(accent, *collar, weight=3.0), across(INK, hem - 6, 2.2),
        ])
    elif outfit == "clown":
        art.extend([contour(INK, *collar, weight=15), contour("#f2efe9", *collar, weight=10)])
        for y in (-h * 0.66, -h * 0.45, -h * 0.24):
            x = edges(y)[1] - 1
            art.extend([ellipse(INK, (x - 6.5, y - 6.5, x + 6.5, y + 6.5)), ellipse("#b8292f", (x - 4.5, y - 4.5, x + 4.5, y + 4.5)),
                        ellipse("#f2797e", (x - 2.5, y - 3.0, x - 0.5, y - 1.0))])
    elif outfit == "pajamas":
        art.extend([contour(INK, *collar, weight=5.5), contour(clothes, *collar, weight=2.6), along_front("#00000030", 4, -h + 14, hem, 1.5),
                    *_pajama_stars([(-w * 0.55, -h * 0.66), (-wa * 0.35, -h * 0.28), (wa * 0.45, -h * 0.40)]), hem_shine])
    elif outfit == "hoodie":
        # The hood lies folded behind the neck; the pocket opens toward the belly.
        hood = ((-neck * 0.2, -h + 8), (-w * 0.6, -h + 20, -w - 10, -h + 20, -w - 9, -h + 6), (-w - 6, -h - 8, -neck - 6, -h - 14, back_neck - 2, -h - 10))
        art.extend([
            contour(INK, *hood, hood[0], weight=5), contour(rib, *hood),
            contour(INK, *collar, weight=7), contour(rib, *collar, weight=3.6),
            along_front(accent, 5, -h + 12, -h + 34, 2.2),
            contour(INK, (edges(-36)[1], -36), (wa * 0.15, -35), (-wa * 0.10, -14), (edges(-14)[1], -13), weight=2.0),
            band(rib, hem - 9, hem - 1), across(INK, hem - 10, 2.2),
        ])
    elif outfit == "sweater":
        art.extend([
            band(accent, -h * 0.54, -h * 0.43), across(INK, -h * 0.54, 1.6), across(INK, -h * 0.43, 1.6),
            contour(INK, *collar, weight=7.5), contour(rib, *collar, weight=4.2),
            band(rib, hem - 9, hem - 1), across(INK, hem - 10, 2.2),
        ])
    elif outfit == "vest":
        x = wa * 0.30
        art.extend([
            along_front(INK, 4, -h + 12, hem - 2, 2.2),
            contour(INK, *collar, weight=7.5), contour(accent, *collar, weight=4.2),
            contour(INK, (x - 8, -38), (x + 7, -38), (x + 7, -15), (x - 8, -15)),
            contour(rib, (x - 6, -36), (x + 5, -36), (x + 5, -17), (x - 6, -17)),
            contour(INK, (x - 8, -31), (x + 7, -31), weight=1.6), across(INK, hem - 7, 2.2),
        ])
    else:
        art.extend([contour(INK, *collar, weight=2.0), hem_shine])
    return art


def torso(width, height, outfit, clothes, skin, accent, neck=12, view="front",
          body="neutral", shoulder_width=None, waist_width=None, hip_width=None):
    w_scale = 1.0 if view == "back" else 0.58 if view == "profile" else 0.86 if view == "three_quarter" else 1.0
    base_sh = shoulder_width if shoulder_width is not None else (
        width * (1.06 if body == "masculine" else 0.91 if body == "feminine" else 1.0)
    )
    base_wa = waist_width if waist_width is not None else (
        width * (0.80 if body == "masculine" else 0.69 if body == "feminine" else 0.80)
    )
    base_hp = hip_width if hip_width is not None else (
        width * (0.88 if body == "masculine" else 0.96 if body == "feminine" else 0.92)
    )
    if view == "profile":
        return _profile_torso(height, outfit, clothes, skin, accent, neck, body, base_sh, base_wa, base_hp)
    w, wa, hp, h = base_sh * w_scale, base_wa * w_scale, base_hp * w_scale, height
    hem = 82 if outfit == "nightgown" else 38 if outfit == "dress" else 11
    hem_w = hp * (1.14 if outfit == "nightgown" else 1.16 if outfit == "dress" else 1.0)
    if view == "back":
        n = neck
        art = [
            contour(INK, (-w - 7, -h + 20), (-w - 5, -h + 3, -18, -h - 1, -11, -h - 8),
                    (11, -h - 8), (18, -h - 1, w + 5, -h + 3, w + 7, -h + 20),
                    (wa, -25), (hem_w + 5, hem), (hem_w * 0.65, hem + 13, -hem_w * 0.65, hem + 13, -hem_w - 5, hem),
                    (-wa, -25), (-w - 7, -h + 20)),
            contour(clothes, (-w - 3, -h + 20), (-w, -h + 5, -18, -h + 4, -11, -h - 5),
                    (11, -h - 5), (18, -h + 4, w, -h + 5, w + 3, -h + 20),
                    (wa * 0.90, -25), (hem_w + 1, hem - 3),
                    (hem_w * 0.65, hem + 8, -hem_w * 0.65, hem + 8, -hem_w - 1, hem - 3), (-wa * 0.90, -25)),
            contour("#ffffff28", (-w + 9, -h + 18), (-w * 0.68, -h + 32), (-wa * 0.90, -32), weight=2.2),
            contour("#0000002c", (w * 0.66, -h + 26), (wa * 0.68, -35),
                    (hem_w - 2, hem - 4), (11, hem + 2), (wa * 0.26, -30)),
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
                contour(accent, (-wa * 0.95, -16), (0, -10), (wa * 0.95, -16), weight=4.0),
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
        elif outfit == "hoodie":
            hood_shade = mix(clothes, "#000000", 0.22)
            art.extend([
                contour(INK, (-w * 0.72, -h + 3), (-w * 0.56, -h + 26, w * 0.56, -h + 26, w * 0.72, -h + 3),
                        (w * 0.42, -h - 5), (-w * 0.42, -h - 5)),
                contour(hood_shade, (-w * 0.66, -h + 4), (-w * 0.50, -h + 22, w * 0.50, -h + 22, w * 0.66, -h + 4),
                        (w * 0.38, -h - 3), (-w * 0.38, -h - 3)),
                contour(INK, (-hem_w + 3, hem - 8), (0, hem - 5), (hem_w - 3, hem - 8), weight=2.4),
            ])
        elif outfit == "sweater":
            rib_col = mix(clothes, "#000000", 0.16)
            t1, t2 = (-h * 0.56 - (-h + 20)) / max(1.0, -25 - (-h + 20)), (-h * 0.46 - (-h + 20)) / max(1.0, -25 - (-h + 20))
            w1 = w + (wa * 0.90 - w) * max(0.0, min(1.0, t1)) - 2
            w2 = w + (wa * 0.90 - w) * max(0.0, min(1.0, t2)) - 2
            art.extend([
                contour(INK, (-18, -h - 4), (0, -h + 8), (18, -h - 4), (14, -h - 9), (-14, -h - 9)),
                contour(rib_col, (-15, -h - 4), (0, -h + 5), (15, -h - 4), (12, -h - 7), (-12, -h - 7)),
                contour(accent, (-w1, -h * 0.56), (w1, -h * 0.56), (w2, -h * 0.46), (-w2, -h * 0.46)),
                contour(rib_col, (-hem_w + 1, hem - 10), (hem_w - 1, hem - 10), (hem_w, hem - 1), (-hem_w, hem - 1)),
                contour(INK, (-hem_w + 1, hem - 10), (0, hem - 7), (hem_w - 1, hem - 10), weight=2.2),
            ])
        elif outfit == "vest":
            art.extend([
                contour(INK, (-17, -h - 4), (0, -h + 6), (17, -h - 4), (13, -h - 8), (-13, -h - 8)),
                contour(accent, (-14, -h - 4), (0, -h + 4), (14, -h - 4), (11, -h - 6), (-11, -h - 6)),
                contour("#00000024", (-w * 0.78, -h + 28), (w * 0.78, -h + 28), weight=2.0),
                contour(INK, (-hem_w + 3, hem - 6), (0, hem - 3), (hem_w - 3, hem - 6), weight=2.2),
            ])
        elif outfit == "tank":
            art.extend([
                # Natural bare upper back/shoulders in skin without horizontal seam across deltoids
                contour(skin, (-w - 3, -h + 28), (-w - 2, -h + 12, -w, -h + 5, -15, -h + 2),
                        (-11, -h - 5), (11, -h - 5), (15, -h + 2, w, -h + 5, w + 2, -h + 12),
                        (w + 3, -h + 28), (w - 4, -h + 38), (-w + 4, -h + 38)),
                contour(INK, (-w - 3, -h + 22), (-w - 3, -h + 10, -w, -h + 4, -12, -h - 6), weight=2.5),
                contour(INK, (12, -h - 6), (w, -h + 4, w + 3, -h + 10, w + 3, -h + 22), weight=2.5),
                # Tank garment with curved armholes and straps
                contour(clothes, (-w + 1, -h + 33), (-w + 5, -h + 22, -20, -h + 12, -19, -h + 2),
                        (-13, -h + 2), (-10, -h + 14, 10, -h + 14, 13, -h + 2),
                        (19, -h + 2), (20, -h + 12, w - 5, -h + 22, w - 1, -h + 33),
                        (wa * 0.90, -25), (hem_w + 1, hem - 3),
                        (hem_w * 0.65, hem + 8, -hem_w * 0.65, hem + 8, -hem_w - 1, hem - 3), (-wa * 0.90, -25)),
                contour(INK, (-w - 1, -h + 33), (-w + 4, -h + 22, -20, -h + 12, -19, -h + 2),
                        (-13, -h + 2), (-10, -h + 14, 10, -h + 14, 13, -h + 2),
                        (19, -h + 2), (20, -h + 12, w - 4, -h + 22, w + 1, -h + 33), weight=2.2),
                contour("#00000018", (-hem_w + 2, hem - 5), (0, hem - 2), (hem_w - 2, hem - 5), weight=2.0),
            ])
        elif outfit == "nightgown":
            art.extend([
                # Natural bare shoulders & back straps for nightgown
                contour(skin, (-w - 3, -h + 28), (-w - 2, -h + 12, -w, -h + 5, -15, -h + 2),
                        (-11, -h - 5), (11, -h - 5), (15, -h + 2, w, -h + 5, w + 2, -h + 12),
                        (w + 3, -h + 28), (w - 4, -h + 38), (-w + 4, -h + 38)),
                contour(INK, (-w - 3, -h + 22), (-w - 3, -h + 10, -w, -h + 4, -12, -h - 6), weight=2.5),
                contour(INK, (12, -h - 6), (w, -h + 4, w + 3, -h + 10, w + 3, -h + 22), weight=2.5),
                contour(clothes, (-w + 1, -h + 33), (-w + 5, -h + 22, -20, -h + 14, -18, -h + 2),
                        (-13, -h + 2), (0, -h + 16), (13, -h + 2),
                        (18, -h + 2), (20, -h + 14, w - 5, -h + 22, w - 1, -h + 33),
                        (wa * 0.90, -25), (hem_w + 1, hem - 3),
                        (hem_w * 0.65, hem + 8, -hem_w * 0.65, hem + 8, -hem_w - 1, hem - 3), (-wa * 0.90, -25)),
                contour(INK, (-w - 1, -h + 33), (-w + 4, -h + 22, -20, -h + 14, -18, -h + 2),
                        (-13, -h + 2), (0, -h + 16), (13, -h + 2),
                        (18, -h + 2), (20, -h + 14, w - 4, -h + 22, w + 1, -h + 33), weight=2.2),
                contour(accent, (-hem_w + 5, hem - 4), (0, hem + 3), (hem_w - 5, hem - 4), weight=2.2),
            ])
        else:
            art.extend([
                contour(INK, (-16, -h - 2), (0, -h + 5), (16, -h - 2), weight=2.2),
                contour("#0000001e", (-w * 0.65, -h + 20), (w * 0.65, -h + 20), weight=1.6),
                contour("#ffffff38", (-w * 0.70, hem - 2), (0, hem + 5, w * 0.4, hem + 1, w * 0.70, hem - 2), weight=2),
            ])
        return art
    n = neck * (0.85 if view == "profile" else 0.94 if view == "three_quarter" else 1.0)
    shift = 4 if view == "profile" else 2 if view == "three_quarter" else 0
    art = [
        contour(INK, (-w - 7, -h + 20), (-w - 5, -h + 3, -18 * w_scale, -h - 1, -11 * w_scale, -h - 8),
                (11 * w_scale, -h - 8), (18 * w_scale, -h - 1, w + 5, -h + 3, w + 7, -h + 20),
                (wa + shift, -25), (hem_w + 5, hem), (hem_w * 0.65, hem + 13, -hem_w * 0.65, hem + 13, -hem_w - 5, hem),
                (-wa, -25), (-w - 7, -h + 20)),
        contour(clothes, (-w - 3, -h + 20), (-w, -h + 5, -18 * w_scale, -h + 4, -11 * w_scale, -h - 5),
                (11 * w_scale, -h - 5), (18 * w_scale, -h + 4, w, -h + 5, w + 3, -h + 20),
                (wa * 0.90 + shift, -25), (hem_w + 1, hem - 3),
                (hem_w * 0.65, hem + 8, -hem_w * 0.65, hem + 8, -hem_w - 1, hem - 3), (-wa * 0.90, -25)),
        contour("#ffffff35", (-w + 8, -h + 20), (-w * 0.65, -h + 31),
                (-wa * 0.88, -33), weight=2.5),
        contour("#00000032", (w * 0.68, -h + 26), (wa * 0.68, -35),
                (hem_w - 2, hem - 4), (11 * w_scale, hem + 2), (wa * 0.26, -30)),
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
            contour(accent, (-wa * 0.96, -15), (shift, -8), (wa * 0.96, -15), weight=4),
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
                (-wa * 0.36 + px, -h * 0.32),
                (wa * 0.42 + px, -h * 0.24),
            ]),
            contour("#ffffff52", (-hem_w * 0.76, hem - 2), (0, hem + 6, hem_w * 0.42, hem + 1, hem_w * 0.76, hem - 2), weight=2),
        ])
    elif outfit == "hoodie":
        hx = shift * 1.3
        hood_col = mix(clothes, "#000000", 0.16)
        rib_col = mix(clothes, "#000000", 0.12)
        art.extend([
            contour(INK, (-24 * w_scale + hx, -h + 2), (-16 * w_scale + hx, -h + 18, 16 * w_scale + hx, -h + 18, 24 * w_scale + hx, -h + 2),
                    (16 * w_scale + hx, -h - 4), (-16 * w_scale + hx, -h - 4)),
            contour(hood_col, (-21 * w_scale + hx, -h + 2), (-14 * w_scale + hx, -h + 15, 14 * w_scale + hx, -h + 15, 21 * w_scale + hx, -h + 2),
                    (14 * w_scale + hx, -h - 2), (-14 * w_scale + hx, -h - 2)),
            contour(accent, (-6 * w_scale + hx, -h + 14), (-7 * w_scale + hx, -h + 36), weight=2.2),
            contour(accent, (6 * w_scale + hx, -h + 14), (7 * w_scale + hx, -h + 34), weight=2.2),
            ellipse(accent, (-7 * w_scale + hx - 2, -h + 35, -7 * w_scale + hx + 2, -h + 39)),
            ellipse(accent, (7 * w_scale + hx - 2, -h + 33, 7 * w_scale + hx + 2, -h + 37)),
            contour(INK, (-wa * 0.65 + hx, -36), (wa * 0.65 + hx, -36), (wa * 0.80 + hx, -14), (-wa * 0.80 + hx, -14), weight=2.0),
            contour(rib_col, (-hem_w + 1, hem - 10), (hem_w - 1, hem - 10), (hem_w, hem - 1), (-hem_w, hem - 1)),
            contour(INK, (-hem_w + 1, hem - 10), (0, hem - 7), (hem_w - 1, hem - 10), weight=2.2),
        ])
    elif outfit == "sweater":
        sx = shift * 1.2
        rib_col = mix(clothes, "#000000", 0.16)
        span_y = max(1.0, -25 - (-h + 20))
        t1 = max(0.0, min(1.0, (-h * 0.54 - (-h + 20)) / span_y))
        t2 = max(0.0, min(1.0, (-h * 0.43 - (-h + 20)) / span_y))
        w1 = w + (wa * 0.90 - w) * t1 - 1.5
        w2 = w + (wa * 0.90 - w) * t2 - 1.5
        art.extend([
            # Ribbed crew neckline
            contour(INK, (-19 * w_scale + sx, -h + 3), (-10 * w_scale + sx, -h + 20, 10 * w_scale + sx, -h + 20, 19 * w_scale + sx, -h + 3),
                    (14 * w_scale + sx, -h - 5), (-14 * w_scale + sx, -h - 5)),
            contour(rib_col, (-16 * w_scale + sx, -h + 3), (-8 * w_scale + sx, -h + 16, 8 * w_scale + sx, -h + 16, 16 * w_scale + sx, -h + 3),
                    (12 * w_scale + sx, -h - 3), (-12 * w_scale + sx, -h - 3)),
            # Clean contrasting chest stripe + ribbed waist band
            contour(accent, (-w1, -h * 0.54), (w1 + shift * t1, -h * 0.54),
                    (w2 + shift * t2, -h * 0.43), (-w2, -h * 0.43)),
            contour(INK, (-w1, -h * 0.54), (w1 + shift * t1, -h * 0.54), weight=1.6),
            contour(INK, (-w2, -h * 0.43), (w2 + shift * t2, -h * 0.43), weight=1.6),
            contour(rib_col, (-hem_w + 1, hem - 10), (hem_w - 1, hem - 10), (hem_w, hem - 1), (-hem_w, hem - 1)),
            contour(INK, (-hem_w + 1, hem - 10), (0, hem - 7), (hem_w - 1, hem - 10), weight=2.2),
        ])
    elif outfit == "vest":
        vx = shift * 1.4
        pocket_col = mix(clothes, "#000000", 0.15)
        art.extend([
            # Under-shirt collar peeking at neck + central zip line
            contour(INK, (-20 * w_scale + vx, -h + 1), (vx, -h + 26), (20 * w_scale + vx, -h + 1),
                    (13 * w_scale + vx, -h - 5), (-13 * w_scale + vx, -h - 5)),
            contour(accent, (-17 * w_scale + vx, -h + 2), (vx, -h + 22), (17 * w_scale + vx, -h + 2),
                    (11 * w_scale + vx, -h - 3), (-11 * w_scale + vx, -h - 3)),
            contour(INK, (vx, -h + 22), (vx, hem - 2), weight=2.2),
            contour(accent, (vx + 2, -h + 24), (vx + 2, hem - 4), weight=1.4),
            # Utility field pockets on lower vest
            *[elem for side_p in ((-1, 1) if view != "profile" else (1,))
              for px0, px1 in [(side_p * 17 * w_scale + vx - 7 * w_scale, side_p * 17 * w_scale + vx + 7 * w_scale)]
              for elem in (
                  contour(INK, (px0, -39), (px1, -39), (px1, -15), (px0, -15)),
                  contour(pocket_col, (px0 + 2, -37), (px1 - 2, -37), (px1 - 2, -17), (px0 + 2, -17)),
                  contour(INK, (px0, -32), (px1, -32), weight=1.6),
              )],
            contour(INK, (-hem_w + 3, hem - 6), (0, hem - 3), (hem_w - 3, hem - 6), weight=2.2),
        ])
    elif outfit == "tank":
        tx = shift * 1.2
        sh_in = 13 * w_scale
        sh_out = 20 * w_scale
        art.extend([
            # Natural bare upper chest & shoulders in skin, curved armholes without hard shoulder cut
            contour(skin, (-w - 3, -h + 28), (-w - 2, -h + 12, -w, -h + 5, -18 * w_scale, -h + 4),
                    (-11 * w_scale, -h - 5), (11 * w_scale, -h - 5), (18 * w_scale, -h + 4, w, -h + 5, w + 2, -h + 12),
                    (w + 3, -h + 28), (w - 4, -h + 38), (-w + 4, -h + 38)),
            contour(INK, (-w - 3, -h + 22), (-w - 3, -h + 10, -w, -h + 4, -12 * w_scale, -h - 6), weight=2.5),
            contour(INK, (12 * w_scale, -h - 6), (w, -h + 4, w + 3, -h + 10, w + 3, -h + 22), weight=2.5),
            contour(clothes, (-w + 1, -h + 33), (-w + 5, -h + 22, -sh_out - 2, -h + 12, -sh_out + tx * 0.4, -h + 2),
                    (-sh_in + tx * 0.6, -h + 2), (-sh_in + tx, -h + 23, sh_in + tx, -h + 23, sh_in + tx * 0.6, -h + 2),
                    (sh_out + tx * 0.4, -h + 2), (sh_out + 2, -h + 12, w - 5, -h + 22, w - 1, -h + 33),
                    (wa * 0.90 + shift, -25), (hem_w + 1, hem - 3),
                    (hem_w * 0.65, hem + 8, -hem_w * 0.65, hem + 8, -hem_w - 1, hem - 3), (-wa * 0.90, -25)),
            contour(INK, (-w - 1, -h + 33), (-w + 4, -h + 22, -sh_out - 2, -h + 12, -sh_out + tx * 0.4, -h + 2),
                    (-sh_in + tx * 0.6, -h + 2), (-sh_in + tx, -h + 23, sh_in + tx, -h + 23, sh_in + tx * 0.6, -h + 2),
                    (sh_out + tx * 0.4, -h + 2), (sh_out + 2, -h + 12, w - 4, -h + 22, w + 1, -h + 33), weight=2.2),
            contour(accent, (-sh_in + tx * 0.6, -h + 4), (-sh_in + tx, -h + 25, sh_in + tx, -h + 25, sh_in + tx * 0.6, -h + 4), weight=1.9),
            contour("#00000018", (-hem_w * 0.78, hem - 4), (0, hem - 2), (hem_w * 0.78, hem - 4), weight=1.8),
        ])
    elif outfit == "nightgown":
        nx = shift * 1.2
        sh_in = 13 * w_scale
        sh_out = 18 * w_scale
        art.extend([
            # Natural bare upper chest & shoulders + delicate straps + knee-length skirt
            contour(skin, (-w - 3, -h + 28), (-w - 2, -h + 12, -w, -h + 5, -18 * w_scale, -h + 4),
                    (-11 * w_scale, -h - 5), (11 * w_scale, -h - 5), (18 * w_scale, -h + 4, w, -h + 5, w + 2, -h + 12),
                    (w + 3, -h + 28), (w - 4, -h + 38), (-w + 4, -h + 38)),
            contour(INK, (-w - 3, -h + 22), (-w - 3, -h + 10, -w, -h + 4, -12 * w_scale, -h - 6), weight=2.5),
            contour(INK, (12 * w_scale, -h - 6), (w, -h + 4, w + 3, -h + 10, w + 3, -h + 22), weight=2.5),
            contour(clothes, (-w + 1, -h + 33), (-w + 5, -h + 22, -sh_out - 2, -h + 14, -sh_out + nx * 0.4, -h + 2),
                    (-sh_in + nx * 0.6, -h + 2), (nx, -h + 22), (sh_in + nx * 0.6, -h + 2),
                    (sh_out + nx * 0.4, -h + 2), (sh_out + 2, -h + 14, w - 5, -h + 22, w - 1, -h + 33),
                    (wa * 0.90 + shift, -25), (hem_w + 1, hem - 3),
                    (hem_w * 0.65, hem + 8, -hem_w * 0.65, hem + 8, -hem_w - 1, hem - 3), (-wa * 0.90, -25)),
            contour(INK, (-w - 1, -h + 33), (-w + 4, -h + 22, -sh_out - 2, -h + 14, -sh_out + nx * 0.4, -h + 2),
                    (-sh_in + nx * 0.6, -h + 2), (nx, -h + 22), (sh_in + nx * 0.6, -h + 2),
                    (sh_out + nx * 0.4, -h + 2), (sh_out + 2, -h + 14, w - 4, -h + 22, w + 1, -h + 33), weight=2.2),
            contour(accent, (-sh_in + nx * 0.6, -h + 4), (nx, -h + 24), (sh_in + nx * 0.6, -h + 4), weight=2.1),
            contour(accent, (-hem_w + 7, hem - 5), (-8 * w_scale, hem + 3, 17 * w_scale, hem + 2, hem_w - 6, hem - 5), weight=2.2),
        ])
    else:
        tx = shift * 1.3
        art.extend([
            contour(accent, (-18 * w_scale + tx, -h + 27), (13 * w_scale + tx, -h + 27),
                    (4 * w_scale + tx, -h + 43), (13 * w_scale + tx, -h + 43), (-15 * w_scale + tx, -h + 66),
                    (-8 * w_scale + tx, -h + 47), (-18 * w_scale + tx, -h + 47)),
            contour("#ffffff52", (-hem_w * 0.76, hem - 2), (0, hem + 6, hem_w * 0.42, hem + 1, hem_w * 0.76, hem - 2), weight=2),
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


def _braid_strand(x, y0, y1, r, hair, bead="#201924"):
    """Single braided hair column made of interlocking segments and a subtle dark tip band."""
    shapes = []
    step = max(5.5, r * 1.32)
    y = y0
    idx = 0
    while y < y1 - r * 0.4:
        dx = (r * 0.14) * (1 if idx % 2 == 0 else -1)
        shapes.append(ellipse(INK, (x + dx - r - 1.8, y - r * 0.85 - 1.5, x + dx + r + 1.8, y + r * 0.85 + 1.5)))
        y += step
        idx += 1
    y = y0
    idx = 0
    while y < y1 - r * 0.4:
        dx = (r * 0.14) * (1 if idx % 2 == 0 else -1)
        shapes.append(ellipse(hair, (x + dx - r, y - r * 0.78, x + dx + r, y + r * 0.78)))
        shapes.append(contour("#ffffff22", (x + dx - r * 0.35, y - r * 0.35), (x + dx + r * 0.35, y + r * 0.15), weight=1.3))
        y += step
        idx += 1
    shapes.extend([
        contour(INK, (x - r * 0.82, y1 - r * 0.55), (x + r * 0.82, y1 - r * 0.55), weight=3.2),
        contour(bead, (x - r * 0.72, y1 - r * 0.55), (x + r * 0.72, y1 - r * 0.55), weight=1.8),
    ])
    return shapes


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
                    ellipse(INK, (-w * 1.10, -90, -w * 0.66, -68)), ellipse(hair, (-w * 1.03, -87, -w * 0.73, -71))]
        if style == "braids":
            return [
                contour(INK, (-w * 0.96, -44), (-w * 1.05, -86, w * 0.30, -90, w * 0.35, -45),
                        (-w * 0.35, -24), (-w * 0.96, -44)),
                contour(hair, (-w * 0.90, -42), (-w * 0.98, -82, w * 0.24, -84, w * 0.28, -45),
                        (-w * 0.38, -24), (-w * 0.90, -42)),
                *_braid_strand(-w * 0.88, -48, 86, 5.2, hair),
                *_braid_strand(-w * 0.60, -44, 90, 5.4, hair),
                *_braid_strand(-w * 0.40, -40, 82, 4.8, hair),
            ]
        if style not in ("bob", "long"):
            return []
        end = 13 if style == "bob" else 57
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
    if style == "braids":
        out = [
            contour(INK, (-w - 6, -42), (-w - 9, -89, w + 13, -92, w + 8, -35), (0, -28), (-w - 6, -42)),
            contour(hair, (-w - 3, -41), (-w - 5, -84, w + 9, -84, w + 4, -33), (0, -28), (-w - 3, -41)),
        ]
        xs = (-w - 6, -w + 1, w - 1, w + 6) if view != "three_quarter" else (-w - 7, -w, w + 2)
        for bx in xs:
            out.extend(_braid_strand(bx, -42, 92, 4.6, hair))
        return out
    if style not in ("bob", "long"):
        return []
    end = 13 if style == "bob" else 57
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


def _profile_skull(w, face, body):
    """Head silhouette facing +x: rounded skull, forehead, nose, lips, chin and jaw up to the ear."""
    brow = w * .71
    nose = w * (.87 if body == "masculine" else .85)
    chin = w * {"oval": .65, "round": .71, "square": .74}[face]
    chin_y = {"oval": 8, "round": 10, "square": 9}[face]
    return (
        (-w * 0.56, -8), (-w * 0.84, -14, -w * 0.97, -34, -w * 0.95, -52),
        (-w * 0.92, -74, -w * 0.52, -84, -w * 0.08, -84), (w * 0.36, -84, w * 0.66, -74, w * 0.70, -55),
        (w * 0.72, -49, brow, -47, brow - w * 0.01, -43), (w * 0.69, -39, w * 0.69, -37, w * 0.72, -34),
        (w * .74, -30, nose - w * .07, -27, nose - w * .01, -24),
        (nose + w * .02, -21, nose - w * .02, -19, w * .77, -19),
        (w * .72, -18, w * .72, -16, w * .74, -15),
        (w * .77, -13, w * .76, -11, w * .73, -10),
        (w * .75, -8, w * .73, -6, w * .69, -5),
        (w * .66, -3, chin, -1, chin, 2),
        (chin, chin_y - 2, w * 0.60, chin_y + 1, w * 0.46, chin_y), (w * 0.24, chin_y - 1, w * 0.02, 3, -w * 0.12, -4),
        (-w * 0.28, -4, -w * 0.42, -5, -w * 0.56, -8),
    )


def _profile_ear(w, skin):
    x = -w * 0.17
    ear = ((x + 5, -19), (x + 8, -26, x + 8, -36, x, -37), (x - 9, -38, x - 10, -27, x - 6, -21),
           (x - 4, -17, x - 3, -12, x + 1, -12), (x + 4, -12, x + 4, -16, x + 5, -19))
    return [
        contour(INK, *ear, weight=4.4),
        contour(skin, *ear),
        contour("#4a324c66", (x + 4, -31), (x, -35, x - 6, -33, x - 5, -27), (x - 4, -23, x - 1, -22, x - 1, -18), weight=1.5),
    ]


def _profile_eye(ex, top=-39.0, bottom=-29.0, back=-33.0):
    """Side-on eye: a wedge that opens toward the face edge instead of a front-view almond."""
    return [
        contour(INK, (ex - 6, back), (ex - 3, top + 2, ex + 2, top - 0.5, ex + 7.5, top),
                (ex + 9, top + 3, ex + 8.5, bottom - 2, ex + 6, bottom + 0.5), (ex + 1, bottom + 1, ex - 3, bottom - 0.5, ex - 6, back)),
        contour("#ebe0d6", (ex - 3.5, back), (ex - 1, top + 4, ex + 2, top + 2.5, ex + 6, top + 2.5),
                (ex + 7.5, top + 4, ex + 7, bottom - 2, ex + 5, bottom - 1), (ex + 1, bottom - 0.5, ex - 2, bottom - 1.5, ex - 3.5, back)),
    ]


def _profile_iris(ex, iris, pupil=1.0, dx=0.0, dy=0.0):
    cx, cy = ex + 4.6 + dx, -33.8 + dy
    return [
        ellipse(iris, (cx - 2.3, cy - 3.6, cx + 2.3, cy + 3.6)),
        ellipse(INK, (cx - 1.1 * pupil + 0.5, cy - 2.4 * pupil, cx + 1.1 * pupil + 0.5, cy + 2.4 * pupil)),
        ellipse("#fffdf7", (cx - 0.6, cy - 2.4, cx + 0.8, cy - 0.8)),
    ]


def _profile_head(style, face, skin, hair, eyes, lip, accessories, body, *, separate_layers=False):
    w = {"oval": 39, "round": 44, "square": 42}[face]
    chin_y = {"oval": 8, "round": 10, "square": 9}[face]
    skull = _profile_skull(w, face, body)
    art = [
        *outlined(skin, 4.6, *skull),
        # Soft shadow only under the jaw line (a wide patch reads as stubble in close-ups).
        contour("#33243b26", (-w * 0.14, -9), (w * 0.06, 2, w * 0.28, chin_y - 3, w * 0.60, chin_y - 2),
                (w * 0.40, chin_y), (w * 0.16, chin_y - 1, -w * 0.06, 3, -w * 0.14, -9)),
        # Nostril wing.
        contour("#4a324c70", (w * 0.71, -23), (w * 0.67, -21, w * 0.68, -18, w * 0.74, -18.5), weight=1.5),
    ]
    ear = _profile_ear(w, skin)
    if "elf_ears" in accessories:
        ear = []
    if body == "feminine":
        art.append(contour("#e0607038", (w * 0.10, -23), (w * 0.25, -28, w * 0.48, -27, w * 0.52, -21),
                           (w * 0.42, -15, w * 0.16, -16, w * 0.10, -23)))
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
    if "age_lines" in accessories:
        art.extend([
            contour("#3a253844", (w * 0.10, -56), (w * 0.42, -55), weight=1.3),
            contour("#3a253848", (w * 0.38, -26), (w * 0.52, -16), weight=1.3),
            contour("#3a25383e", (w * 0.28, -32), (w * 0.22, -31), weight=1.2),
        ])
    if "tired" in accessories or "tired_heavy" in accessories or "exhausted" in accessories:
        ex_t = w * 0.44
        heavy = "tired_heavy" in accessories or "exhausted" in accessories
        deep = "exhausted" in accessories
        art.extend([
            contour("#352440B2" if deep else "#42304D94" if heavy else "#48365272",
                    (ex_t - 5, -27), (ex_t + 2, -22, ex_t + 7, -23, ex_t + 10, -27),
                    weight=3.2 if deep else 2.8 if heavy else 2.4),
            contour("#2C1C3680" if deep else "#35263d58",
                    (ex_t - 3, -23.5), (ex_t + 3, -20.5, ex_t + 6, -21, ex_t + 8, -24),
                    weight=2.1 if deep else 1.6),
        ])
        if heavy:
            art.append(contour("#3A294570", (ex_t - 5, -39), (ex_t + 1, -41, ex_t + 7, -40, ex_t + 9, -37), weight=2.0))
    if "freckles" in accessories:
        for fx, fy in ((w * 0.56, -24), (w * 0.46, -21), (w * 0.36, -24), (w * 0.42, -18), (w * 0.68, -25)):
            art.append(ellipse("#a85c3c64", (fx - 1.5, fy - 1.3, fx + 1.5, fy + 1.3)))
    hair_front_art = front_hair(style, w, hair, view="profile")
    earrings_art = (
        [contour(GOLD, (-w * 0.16, -14), (-w * 0.32, -4, -w * 0.22, 6, -w * 0.04, 3), (w * 0.02, -5, -w * 0.06, -11, -w * 0.16, -14), weight=2.8)]
        if "earrings" in accessories
        else []
    )
    # The ear sits over the hair, so it travels with the earring layer.
    earrings_art = ear + earrings_art
    if not separate_layers:
        art.extend(hair_front_art)
        art.extend(earrings_art)

    ex = w * 0.44
    opened = [
        contour("#4a304e76", (ex - 4, -38), (ex, -42, ex + 5, -43, ex + 8, -41), weight=1.7),
        *_profile_eye(ex),
    ]
    pupils = _profile_iris(ex, eyes)
    if not separate_layers:
        opened.extend(pupils)
    closed = [contour(INK, (ex - 5, -33), (ex - 1, -30, ex + 4, -30, ex + 7, -32), weight=1.9)]
    if body == "feminine":
        opened.append(contour(INK, (ex + 5, -38.5), (ex + 8, -39.5), (ex + 10, -41.5), weight=1.8))
        closed.append(contour(INK, (ex + 6, -32), (ex + 9.5, -31.5), weight=1.6))

    glasses = []
    if "aviators" in accessories:
        glasses.extend(aviators(w, view="profile"))
    if "glasses" in accessories:
        glasses.extend(spectacles(w, view="profile"))
    # The lips follow the bumps of the skull contour, so the mouth opens at the front of the face.
    edge = w * .72
    smile = [
        contour(lip, (edge - 9, -11.5), (edge - 4, -12.5, edge - 2, -14.5, edge, -13.5), (edge + 1, -11),
                (edge, -7.5 if body == "feminine" else -8.5, edge - 5, -8, edge - 9, -11.5)),
        contour("#422639", (edge - 11, -12.5), (edge - 7, -10.5, edge - 3, -11, edge + 0.5, -11), weight=1.35),
    ]
    tip = edge - 21  # the mouth joint sits 21 units ahead of the head
    speaking = [
        contour(lip, (tip - 10, 0), (tip - 6, -5, tip - 2, -5, tip + 1, -4), (tip, 7), (tip - 4, 9, tip - 8, 6, tip - 10, 0)),
        contour("#462237", (tip - 8, 0), (tip - 5, -3, tip - 2, -3, tip + 1.5, -2), (tip + 0.5, 5), (tip - 4, 6, tip - 6, 4, tip - 8, 0)),
        contour("#ffeee8", (tip - 5, -2), (tip + 1, -2), (tip + 0.5, 0.5), (tip - 4, 0.5)),
        ellipse("#f3829f", (tip - 5, 2, tip, 5)),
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
    if "glasses" in accessories and not hair_covers_ears:
        art.extend([
            contour("#2a3140", (-w - 3, -34), (-w + 4, -36), weight=2.2),
            contour("#2a3140", (w + 3, -34), (w - 4, -36), weight=2.2),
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
    elif style == "pixie":
        art.extend([
            contour(INK, (-w - 4, -54), (-w - 6, -94, w + 6, -94, w + 4, -54),
                    (w + 1, -26), (w * 0.55, -10), (0, -4), (-w * 0.55, -10), (-w - 1, -26)),
            contour(hair, (-w - 1, -54), (-w - 3, -90, w + 3, -90, w + 1, -54),
                    (w - 2, -26), (w * 0.52, -13), (0, -8), (-w * 0.52, -13), (-w + 2, -26)),
            contour("#ffffff38", (-w * 0.45, -66), (-w * 0.08, -80, w * 0.28, -78, w * 0.48, -62), weight=2.6),
        ])
    elif style == "wavy_side":
        art.extend([
            contour(INK, (-w - 4, -54), (-w - 8, -96, w + 8, -98, w + 4, -54),
                    (w + 3, -24), (w - 4, -6), (8, -4), (0, 2), (-8, -4), (-w + 4, -6), (-w - 3, -24)),
            contour(hair, (-w - 1, -54), (-w - 4, -92, w + 4, -94, w + 1, -54),
                    (w, -24), (w - 6, -9), (7, -6), (0, -1), (-7, -6), (-w + 6, -9), (-w, -24)),
            contour("#ffffff3a", (-w * 0.48, -68), (-w * 0.10, -84, w * 0.25, -84, w * 0.52, -68), weight=2.8),
        ])
    elif style == "messy_bun":
        art.extend([
            contour(INK, (-w - 3, -55), (-w - 6, -93, w + 6, -93, w + 3, -55),
                    (w + 2, -24), (w - 4, -10), (0, -5), (-w + 4, -10), (-w - 2, -24)),
            contour(hair, (-w, -55), (-w - 3, -89, w + 3, -89, w, -55),
                    (w - 1, -24), (w - 7, -13), (0, -8), (-w + 7, -13), (-w + 1, -24)),
            ellipse(INK, (-25, -108, 13, -72)),
            ellipse(INK, (-11, -110, 25, -72)),
            ellipse(hair, (-22, -105, 10, -75)),
            ellipse(hair, (-8, -107, 22, -75)),
            contour("#ffffff40", (-12, -94), (0, -100, 10, -96, 14, -88), weight=2.4),
            contour(INK, (-14, -76), (0, -72), (14, -76), weight=3.6),
            contour(GOLD, (-12, -76), (0, -72), (12, -76), weight=2.0),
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
        crown = _curly_crown(w, hair)
        art.extend(ellipse(INK, (x0 - 2, y0 - 2, x1 + 2, y1 + 2))
                   for x0, y0, x1, y1 in (puff["box"] for puff in crown))
        art.extend([
            contour(hair, (-w * .98, -65), (-w * .82, -82, w * .82, -82, w * .98, -65),
                    (w * .93, -51, w * .44, -43, 0, -43),
                    (-w * .44, -43, -w * .93, -51, -w * .98, -65)),
            *crown,
        ])
    elif style in ("bob", "long"):
        end = 12 if style == "bob" else 48
        flare = 2 if style == "bob" else 4
        art.extend([
            contour(INK, (-w - 2, -55), (-w - 4, -89, w + 4, -89, w + 2, -55),
                    (w + 2, -22), (w + flare + 2, 4, w + flare, end - 12, w + flare - 2, end - 3),
                    (w * 0.56, end - 6), (w * 0.22, end + 1), (0, end - 3), (-w * 0.22, end + 1),
                    (-w * 0.56, end - 6), (-w - flare + 2, end - 3),
                    (-w - flare, end - 12, -w - flare - 2, 4, -w - 2, -22)),
            contour(hair, (-w, -55), (-w - 2, -85, w + 2, -85, w, -55),
                    (w, -22), (w + flare - 1, 4, w + flare - 2, end - 13, w + flare - 4, end - 5),
                    (w * 0.54, end - 9), (w * 0.20, end - 2), (0, end - 6), (-w * 0.20, end - 2),
                    (-w * 0.54, end - 9), (-w - flare + 4, end - 5),
                    (-w - flare + 2, end - 13, -w - flare + 1, 4, -w, -22)),
            contour("#ffffff48", (-w * 0.58, -58), (-w * 0.16, -73, w * 0.22, -73, w * 0.56, -57), weight=2.8),
            contour("#ffffff22", (-w * 0.42, -16), (-w * 0.36, 8), (-w * 0.34, end - 14), weight=1.8),
            contour("#00000028", (-w * 0.28, -32), (-w * 0.30, 0, -w * 0.34, end - 18, -w * 0.36, end - 8), weight=1.8),
            contour("#00000028", (w * 0.28, -32), (w * 0.30, 0, w * 0.34, end - 18, w * 0.36, end - 8), weight=1.8),
            contour("#00000022", (0, -45), (0, end - 12), weight=1.5),
        ])
    elif style == "ponytail":
        art.extend([
            contour(INK, (-w - 3, -54), (-w - 6, -94, w + 6, -94, w + 3, -54),
                    (w + 2, -24, 13, -13, 0, -11), (-13, -13, -w - 2, -24, -w - 3, -54)),
            contour(hair, (-w, -54), (-w - 3, -90, w + 3, -90, w, -54),
                    (w - 1, -27, 12, -16, 0, -14), (-12, -16, -w + 1, -27, -w, -54)),
            contour("#ffffff32", (-w * 0.60, -57), (-w * 0.20, -73, w * 0.25, -72, w * 0.56, -56), weight=2.6),
        ])
        if not split_ponytail:
            art.extend([
                contour(INK, (-8, -48), (-24, -18, -22, 18, -12, 48), (0, 56), (12, 48), (22, 18, 24, -18, 8, -48)),
                contour(hair, (-5, -46), (-19, -18, -18, 16, -9, 44), (0, 50), (9, 44), (18, 16, 19, -18, 5, -46)),
                contour("#ffffff3a", (-6, -34), (-11, -10, -10, 14, -5, 34), weight=2.5),
                ellipse(INK, (-10, -56, 10, -40)),
                ellipse(GOLD, (-7, -53, 7, -43)),
            ])
    elif style == "braids":
        art.extend([
            contour(INK, (-w - 3, -55), (-w - 6, -93, w + 6, -93, w + 3, -55),
                    (w + 2, -26), (w - 4, -14), (0, -10), (-w + 4, -14), (-w - 2, -26)),
            contour(hair, (-w, -55), (-w - 3, -89, w + 3, -89, w, -55),
                    (w, -26), (w - 6, -16), (0, -12), (-w + 6, -16), (-w, -26)),
        ])
        for bx in (-w * 0.82, -w * 0.56, -w * 0.28, 0.0, w * 0.28, w * 0.56, w * 0.82):
            art.extend(_braid_strand(bx, -58, 92, 5.2, hair))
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
            art.append(contour("#e0607020", (s*(w-8),-23), (s*(w-9),-27,s*(w-20),-28,s*(w-24),-23),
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
    if "age_lines" in accessories:
        art.extend([
            contour("#3a253844", (-16 + shift, -57), (shift, -59), (16 + shift, -57), weight=1.4),
            contour("#3a253844", (-12 + shift, -51), (shift, -52), (12 + shift, -51), weight=1.2),
            contour("#3a253848", (-w * 0.42 + shift, -25), (-w * 0.22 + shift, -15), weight=1.3),
            contour("#3a253848", (w * 0.42 + shift * 0.7, -25), (w * 0.22 + shift * 0.7, -15), weight=1.3),
        ])
    if "tired" in accessories or "tired_heavy" in accessories or "exhausted" in accessories:
        c_eyes = (-w * 0.40 + shift, w * 0.44 + shift * 0.72) if view == "three_quarter" else (-w * 0.47, w * 0.47)
        heavy = "tired_heavy" in accessories or "exhausted" in accessories
        deep = "exhausted" in accessories
        for idx_t, tx_eye in enumerate(c_eyes):
            rx_t = 0.78 if (view == "three_quarter" and idx_t == 1) else 1.0
            art.extend([
                contour("#352440B2" if deep else "#42304D94" if heavy else "#48365276",
                        (tx_eye - 10 * rx_t, -27),
                        (tx_eye - 3 * rx_t, -21.5, tx_eye + 4 * rx_t, -21.5, tx_eye + 10 * rx_t, -27),
                        weight=3.4 if deep else 2.9 if heavy else 2.6),
                contour("#2C1C3680" if deep else "#35263d58",
                        (tx_eye - 7 * rx_t, -23.5),
                        (tx_eye, -19.8, tx_eye + 4 * rx_t, -20.2, tx_eye + 7 * rx_t, -24),
                        weight=2.1 if deep else 1.7),
            ])
            if heavy:
                art.append(contour("#3A294575", (tx_eye - 8 * rx_t, -38), (tx_eye, -40), (tx_eye + 7 * rx_t, -39), weight=2.0))
            if deep:
                art.append(contour("#4A283A65", (tx_eye - 11 * rx_t, -32), (tx_eye - 7 * rx_t, -29), weight=1.6))
    if "freckles" in accessories:
        for fx, fy in ((-w * 0.46 + shift, -23), (-w * 0.34 + shift, -20), (-w * 0.55 + shift, -20),
                       (shift, -24), (w * 0.34 + shift * 0.7, -20), (w * 0.46 + shift * 0.7, -23)):
            art.append(ellipse("#a85c3c64", (fx - 1.6, fy - 1.3, fx + 1.6, fy + 1.3)))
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
            contour(INK, (x-10*rx,-34), (x-5*rx,-39.5,x+5*rx,-39.5,x+10*rx,-34),
                    (x+4*rx,-28,x-4*rx,-28,x-10*rx,-34)),
            contour("#ebe0d6", (x-8*rx,-34), (x-4*rx,-37.5,x+4*rx,-37.5,x+8*rx,-34),
                    (x+3*rx,-30,x-3*rx,-30,x-8*rx,-34)),
        ])
        eye_pupils = [
            ellipse(eyes, (x-3.5*rx,-38,x+3.5*rx,-30)),
            ellipse(INK, (x-1.7*rx,-36.2,x+1.7*rx,-31.2)),
            ellipse("#fffdf7", (x-1.2*rx,-35.8,x+.4*rx,-34.2)),
        ]
        pupils.extend(eye_pupils)
        if not separate_layers:
            opened.extend(eye_pupils)
        if body == "feminine":
            out = -1 if x < shift else 1  # lashes flick at the outer corner
            opened.append(contour(INK, (x+out*9*rx,-35), (x+out*13*rx,-38), (x+out*15*rx,-40), weight=1.9))
            closed.append(contour(INK, (x+out*8*rx,-33), (x+out*12*rx,-34), weight=1.6))
        closed.append(contour(INK, (x-9*rx,-34), (x-3*rx,-30,x+5*rx,-30,x+9*rx,-34), weight=1.9))
    glasses = []
    if "aviators" in accessories:
        glasses.extend(aviators(w, view=view))
    if "glasses" in accessories:
        glasses.extend(spectacles(w, view=view))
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
        brows.append(contour(hair, (x - 7, -42.5), (x - 2, -46.5, x + 4, -47, x + 8, -44.5), weight=bw))
        focused.append(contour(hair, (x - 7, -43), (x - 2, -45, x + 4, -44, x + 8, -41.5), weight=bw))
        eyes.extend([
            *_profile_eye(width * 0.44, top=-37.5),
            *_profile_iris(width * 0.44, iris),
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
        mx = width * .52
        def _peyes(wide=1.0, droop=0.0, pupil_scale=1.0, look_x=1.5, look_y=0.0):
            # Wide eyes open the lids; droopy ones lower the upper lid over the iris.
            top_y = -39 - 4 * (wide - 1.0) + droop * 3.5
            bot_y = -29 + 3 * (wide - 1.0)
            return [
                *_profile_eye(ex, top=top_y, bottom=bot_y, back=-33 + droop),
                *_profile_iris(ex, iris, pupil_scale, look_x - 1.5, look_y + droop),
            ]
        out["surpreso"] = {
            "brows": [contour(hair, (ex - 6, -47), (ex, -53, ex + 6, -53, ex + 9, -47), weight=bw)],
            "eyes": _peyes(wide=1.22, pupil_scale=0.92),
            "mouth": [ellipse("#462237", (mx - 5, -14, mx + 4, -3)),
                      ellipse("#AC657E", (mx - 3, -7, mx + 2, -4))],
        }
        out["assustado"] = {
            "brows": [contour(hair, (ex - 6, -42), (ex, -50, ex + 6, -50, ex + 9, -45), weight=bw)],
            "eyes": _peyes(wide=1.26, pupil_scale=0.82),
            "mouth": [contour("#462237", (mx - 6, -11), (mx, -14.5, mx + 5, -14.5, mx + 8, -11), (mx + 5, -5, mx - 3, -5, mx - 6, -11)),
                      ellipse("#AC657E", (mx - 3, -8.5, mx + 3, -5.5))],
        }
        out["triste"] = {
            "brows": [contour(hair, (ex - 6, -39), (ex, -43, ex + 6, -44, ex + 9, -43), weight=bw)],
            "eyes": _peyes(wide=0.92, droop=0.55),
            "mouth": [contour("#432638", (mx - 5, -7), (mx, -12, mx + 4, -12, mx + 7, -8), weight=1.8)],
        }
        out["bravo"] = {
            "brows": [contour(hair, (ex - 6, -47), (ex, -44, ex + 6, -42, ex + 9, -40), weight=bw + 0.5)],
            "eyes": _peyes(wide=1.0),
            "mouth": [contour("#432638", (mx - 6, -8), (mx, -12, mx + 5, -12, mx + 8, -8), weight=2.0)],
        }
        out["pensativo"] = {
            "brows": [contour(hair, (ex - 6, -45), (ex, -49, ex + 6, -49, ex + 9, -45), weight=bw)],
            "eyes": _peyes(wide=0.95, look_x=1.0, look_y=-0.6),
            "mouth": [contour("#432638", (mx - 4, -10), (mx, -10, mx + 4, -11, mx + 7, -11), weight=1.7)],
        }
        out["aliviado"] = {
            "brows": [contour(hair, (ex - 6, -44), (ex, -48, ex + 6, -48, ex + 9, -44), weight=bw)],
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
            corner_y = -34 + droop * 1.4
            # The iris never leaves the eye: clamp the gaze to the opening.
            min_ly = top_y + 1.0 - (-37)
            max_ly = bot_y - 1.0 - (-30)
            ly = max(min_ly, min(look_y, max_ly)) if min_ly <= max_ly else (min_ly + max_ly) * 0.5
            lim_x = max(0.0, 6.0 * rx - 3.5 * rx)
            lx = max(-lim_x, min(look_x * rx, lim_x))
            iy0 = max(top_y + 0.6, -37 + ly)
            iy1 = min(bot_y - 0.6, -30 + ly)
            ic_y = (iy0 + iy1) * 0.5
            p_half = min(2.0 * pupil_scale, max(0.9, (iy1 - iy0) * 0.30))
            res.extend([
                contour(INK, (x-10*rx, corner_y), (x-4.5*rx, top_y, x+4.5*rx, top_y, x+10*rx, corner_y),
                        (x+4*rx, bot_y, x-4*rx, bot_y, x-10*rx, corner_y)),
                contour("#ebe0d6", (x-8*rx, corner_y), (x-3.5*rx, top_y+1, x+3.5*rx, top_y+1, x+8*rx, corner_y),
                        (x+3*rx, bot_y-1, x-3*rx, bot_y-1, x-8*rx, corner_y)),
                ellipse(iris, (x-3.5*rx+lx, iy0, x+3.5*rx+lx, iy1)),
                ellipse(INK, (x-1.6*pupil_scale*rx+lx, ic_y-p_half, x+1.6*pupil_scale*rx+lx, ic_y+p_half)),
                ellipse("#fffdf7", (x-1.2*rx+lx, max(iy0+0.4, ic_y-2.0), x+0.4*rx+lx, max(iy0+1.9, ic_y-0.5))),
            ])
        return res

    # surpreso
    out["surpreso"] = {
        "brows": [contour(hair, (x-10*rx, -47), (x-4*rx, -54, x+4*rx, -54, x+10*rx, -47), weight=bw)
                  for _, x, rx in xs],
        "eyes": _eyes(wide=1.22, pupil_scale=0.92),
        "mouth": [ellipse("#462237", (-7 + shift, -14, 7 + shift, -1)), ellipse("#f3829f", (-4 + shift, -7, 4 + shift, -2))],
    }
    # assustado
    out["assustado"] = {
        "brows": [contour(hair, (x-10*rx, -44-3*s), (x-4*rx, -51, x+4*rx, -51, x+10*rx, -44+3*s), weight=bw)
                  for s, x, rx in xs],
        "eyes": _eyes(wide=1.26, pupil_scale=0.82),
        "mouth": [contour("#462237", (-10 + shift, -11), (-5 + shift, -15, 5 + shift, -15, 10 + shift, -11),
                          (6 + shift, -4.5, -6 + shift, -4.5, -10 + shift, -11)),
                  ellipse("#AC657E", (-5 + shift, -8.5, 5 + shift, -5))],
    }
    # triste
    out["triste"] = {
        "brows": [contour(hair, (x-10*rx, -41-3*s), (x-4*rx, -44, x+4*rx, -44, x+10*rx, -41+3*s), weight=bw)
                  for s, x, rx in xs],
        "eyes": _eyes(wide=0.92, droop=0.55),
        "mouth": [contour("#432638", (-8 + shift, -7), (-3 + shift, -12, 3 + shift, -12, 8 + shift, -7), weight=1.8)],
    }
    # bravo
    out["bravo"] = {
        "brows": [contour(hair, (x-10*rx, -45+4*s), (x-4*rx, -43, x+4*rx, -43, x+10*rx, -45-4*s), weight=bw+0.5)
                  for s, x, rx in xs],
        "eyes": _eyes(wide=1.0, pupil_scale=0.85),
        "mouth": [contour("#432638", (-9 + shift, -8), (-3 + shift, -12, 3 + shift, -12, 9 + shift, -8), weight=2.0)],
    }
    # pensativo
    out["pensativo"] = {
        "brows": [
            contour(hair, (xs[0][1]-10, -43), (xs[0][1]-4, -45, xs[0][1]+4, -45, xs[0][1]+10, -43), weight=bw),
            contour(hair, (xs[1][1]-10*xs[1][2], -46), (xs[1][1]-4*xs[1][2], -50, xs[1][1]+4*xs[1][2], -50, xs[1][1]+10*xs[1][2], -46), weight=bw),
        ],
        "eyes": _eyes(wide=0.95, look_x=1.0, look_y=-0.6),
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


def _curly_crown(w, color, *, profile=False):
    puffs = (
        [(-.76, -68, 12), (-.54, -82, 14), (-.23, -87, 16),
         (.15, -86, 16), (.48, -80, 14), (.66, -69, 12)]
        if profile else
        [(-.82, -71, 14), (-.56, -84, 15), (-.23, -87, 16),
         (.15, -86, 16), (.53, -82, 15), (.82, -70, 14)]
    )
    return [ellipse(color, (w * x - r, y - r, w * x + r, y + r)) for x, y, r in puffs]


def _profile_hair(style, w, color):
    """Side-view hair: crown, temple and nape wrap around the ear instead of sitting on top like a cap."""
    shine = contour("#ffffff42", (-w * 0.46, -70), (-w * 0.16, -82, w * 0.18, -82, w * 0.42, -71), weight=2.8)
    nape = ((-w * 0.44, -8), (-w * 0.60, -5), (-w * 0.92, -12, -w * 1.06, -34, -w * 1.02, -53))
    crown = ((-w * 1.00, -80, -w * 0.54, -90, -w * 0.06, -90), (w * 0.40, -90, w * 0.72, -79, w * 0.75, -60))
    behind_ear = ((-w * 0.40, -30, -w * 0.46, -20, -w * 0.44, -8),)
    # From the forehead, along the temple and down a sideburn in front of the ear.
    temple = ((w * 0.66, -58), (w * 0.46, -66, w * 0.26, -60, w * 0.20, -46), (w * 0.17, -38), (w * 0.12, -26), (w * 0.02, -25), (w * 0.0, -38),
              (-w * 0.12, -42, -w * 0.30, -42, -w * 0.38, -34))
    if style in ("ponytail", "bun", "messy_bun", "braids"):
        # Pulled back: a soft hairline without sideburn, with strands sweeping toward the tie.
        temple = ((w * 0.64, -60), (w * 0.44, -66, w * 0.24, -56, w * 0.14, -42), (w * 0.08, -34), (w * 0.0, -38),
                  (-w * 0.12, -42, -w * 0.30, -42, -w * 0.38, -34))
    if style == "pixie":
        temple = ((w * 0.80, -47), (w * 0.58, -50, w * 0.34, -54, w * 0.22, -44), (w * 0.16, -34), (w * 0.08, -22), (w * 0.0, -26), (-w * 0.02, -38),
                  (-w * 0.12, -42, -w * 0.30, -42, -w * 0.38, -34))
        crown = (crown[0], (w * 0.46, -91, w * 0.84, -76, w * 0.80, -47))
    if style == "wavy_side":
        crown = ((-w * 1.02, -82, -w * 0.56, -93, -w * 0.10, -94), (w * 0.34, -99, w * 0.88, -88, w * 0.78, -60))
    cap = contour(color, *nape, *crown, *temple, *behind_ear)
    if style == "spiky":
        return [cap, contour(color, (-w * 1.00, -50), (-w * 1.14, -72), (-w * 0.84, -74), (-w * 0.78, -94), (-w * 0.48, -86),
                             (-w * 0.26, -104), (-w * 0.02, -89), (w * 0.26, -104), (w * 0.40, -87), (w * 0.76, -91), (w * 0.75, -60),
                             (w * 0.30, -66), (-w * 0.50, -60)), shine]
    if style == "curly":
        return [
            contour(color, (-w * .95, -61),
                    (-w * .86, -82, -w * .40, -94, 0, -92),
                    (w * .43, -92, w * .72, -78, w * .73, -62),
                    (w * .70, -57, w * .65, -56, w * .58, -55),
                    (w * .30, -53, w * .29, -58, w * .11, -56),
                    (-w * .23, -54, -w * .60, -51, -w * .77, -52),
                    (-w * .88, -52, -w * .95, -55, -w * .95, -61)),
            *_curly_crown(w, color, profile=True),
        ]
    sweep = "#ffffff26"
    strands = [contour(sweep, (w * 0.36, -66), (w * 0.06, -72, -w * 0.34, -70, -w * 0.64, -62), weight=1.8),
               contour(sweep, (w * 0.12, -52), (-w * 0.12, -58, -w * 0.40, -58, -w * 0.68, -54), weight=1.8)]
    if style == "ponytail":
        return [cap, *strands]
    if style == "bun":
        return [ellipse(INK, (-w * 0.98, -111, -w * 0.12, -77)), ellipse(color, (-w * 0.90, -108, -w * 0.20, -80)), cap, *strands]
    if style == "messy_bun":
        return [ellipse(INK, (-w * 1.02, -112, -w * 0.16, -76)), ellipse(color, (-w * 0.95, -109, -w * 0.23, -79)), cap,
                contour(color, (w * 0.28, -58), (w * 0.14, -38, w * 0.20, -20, w * 0.16, -6), weight=3.4),
                contour("#ffffff38", (-w * 0.80, -98), (-w * 0.58, -104), (-w * 0.40, -97), weight=2.2), *strands]
    if style == "braids":
        return [cap, *strands, *_braid_strand(-w * 0.50, -30, 30, 5.2, color)]
    return [cap, shine]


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
        return _profile_hair(style, w, color)
    if style == "curly":
        # Match the crown height of the profile and rear artwork while leaving the forehead exposed.
        return [
            contour(color, (-w, -65), (-w, -97, w, -97, w, -65),
                    (w * .78, -42), (w * .55, -61, -w * .55, -61, -w * .78, -42)),
            *_curly_crown(w, color),
        ]
    if style in ("ponytail", "bun"):
        extra = [] if style == "ponytail" else [ellipse(INK, (-19, -111, 19, -75)), ellipse(color, (-16, -108, 16, -78))]
        segments = ((-w - 8, -82, -18, -94, 4, -88), (24, -95, w + 12, -70, w + 4, -36),
                    (w - 4, -34), (w - 6, -54, 18, -64, 0, -62), (-18, -62, -w + 6, -50, -w, -34))
        start = (-w - 3, -43)
        return [*extra, contour(color, start, *segments, start)]
    if style == "messy_bun":
        shift = 7 if view == "three_quarter" else 0
        segments = ((-w - 8, -82, -18, -94, 4, -88), (24, -95, w + 12, -70, w + 4, -36),
                    (w - 4, -34), (w - 6, -54, 18, -62, 2 + shift, -60), (-16, -60, -w + 6, -50, -w, -34))
        start = (-w - 3, -43)
        return [
            ellipse(INK, (-24 + shift * 0.4, -114, 12 + shift * 0.4, -76)),
            ellipse(INK, (-8 + shift * 0.4, -112, 24 + shift * 0.4, -76)),
            ellipse(color, (-21 + shift * 0.4, -111, 9 + shift * 0.4, -79)),
            ellipse(color, (-5 + shift * 0.4, -109, 21 + shift * 0.4, -79)),
            contour("#ffffff38", (-12 + shift * 0.4, -100), (2 + shift * 0.4, -104, 12 + shift * 0.4, -98, 14 + shift * 0.4, -90), weight=2.2),
            contour(color, start, *segments, start),
            contour(color, (-w - 2, -46), (-w - 6, -24, -w - 2, -6, -w + 6, 4), weight=4.5),
            contour(color, (w + 1, -46), (w + 4, -24, w + 1, -6, w - 5, 2), weight=4.0),
        ]
    if style == "braids":
        shift = 7 if view == "three_quarter" else 0
        segments = ((-w - 8, -82, -18, -94, 4, -88), (24, -95, w + 12, -70, w + 4, -36),
                    (w - 4, -36), (w - 6, -54, 18, -64, shift, -62), (-18, -62, -w + 6, -50, -w, -36))
        start = (-w - 3, -43)
        out = [
            contour(color, start, *segments, start),
            contour("#00000030", (shift, -88), (shift, -64), weight=1.8),
            contour("#ffffff28", (-w + 8, -72), (-14, -82, 8, -82, w - 8, -72), weight=2.2),
        ]
        if view == "profile":
            out.extend(_braid_strand(-w * 0.25, -48, 72, 4.8, color))
        elif view == "three_quarter":
            out.extend(_braid_strand(-w - 1, -46, 78, 4.5, color))
        else:
            out.extend(_braid_strand(-w + 1, -46, 78, 4.4, color))
            out.extend(_braid_strand(w - 1, -46, 78, 4.4, color))
        return out
    if style == "pixie":
        segments = ((-w - 7, -84, -18, -94, 6, -88), (28, -94, w + 14, -68, w + 5, -36),
                    (w - 3, -38), (w - 5, -56, 18, -62, 10, -52),
                    (-6, -42, -24, -46, -w + 4, -34), (-w + 2, -32))
        start = (-w - 3, -42)
        return [
            contour(color, start, *segments, start),
            contour("#ffffff44", (-w + 4, -60), (-w + 12, -78, -6, -80, 12, -76), weight=2.8),
        ]
    if style == "wavy_side":
        segments = ((-w - 8, -80, -24, -100, 2, -96), (26, -102, w + 16, -72, w + 5, -36),
                    (w - 4, -38), (w - 6, -60, 20, -68, 6, -66),
                    (-10, -64, -22, -52, -w + 5, -48), (-w + 3, -36))
        start = (-w - 3, -43)
        return [
            contour(color, start, *segments, start),
            contour("#ffffff42", (-w + 4, -66), (-w + 14, -88, 0, -90, 16, -84), weight=2.9),
        ]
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


def spectacles(w, view="front"):
    """Clear-lens thin-rimmed spectacles so eyes stay fully visible."""
    frame = "#252B38"
    glint = "#FFFFFF55"
    if view == "profile":
        x = w * 0.44
        return [
            contour(frame, (-w * 0.12, -36), (x - 5, -37), weight=2.2),
            contour("#CFE8FF22", (x - 5, -41.5), (x + 11, -41.5), (x + 12, -29), (x + 8, -25.5), (x - 2, -25.5), (x - 5, -29)),
            contour(glint, (x - 1, -39), (x + 5, -33), weight=1.6),
            contour(frame, (x - 5, -41.5), (x + 11, -41.5), (x + 12, -29), (x + 8, -25.5), (x - 2, -25.5), (x - 5, -29),
                    (x - 5, -41.5), weight=2.1),
        ]
    shift = 9 if view == "three_quarter" else 0
    art = [
        contour(frame, (-8 + shift, -35), (shift, -37, 4 + shift, -37, 8 + shift, -35), weight=2.2),
    ]
    xs = (-w * 0.40 + shift, w * 0.44 + shift * 0.72) if view == "three_quarter" else (-w * 0.48, w * 0.48)
    for idx, x in enumerate(xs):
        rx = 0.78 if (view == "three_quarter" and idx == 1) else 1.0
        pts = ((x - 14 * rx, -41), (x + 14 * rx, -41), (x + 15 * rx, -27), (x + 8 * rx, -23),
               (x - 8 * rx, -23), (x - 15 * rx, -27), (x - 14 * rx, -41))
        art.extend([
            contour("#CFE8FF20", *pts),
            contour(glint, (x - 9 * rx, -38), (x - 2 * rx, -29), weight=1.5),
            contour(frame, *pts, weight=2.2),
        ])
    return art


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


def flat_cap(w, color, accent, view="front"):
    """Period flat cap resting on the crown with a small front peak."""
    shade = mix(color, "#000000", 0.25)
    peak = mix(color, "#000000", 0.42)
    if view == "back":
        return [
            contour(INK, (-w - 6, -54), (-w - 8, -88, w + 8, -88, w + 6, -54),
                    (w * 0.72, -46, -w * 0.72, -46, -w - 6, -54)),
            contour(color, (-w - 3, -55), (-w - 5, -84, w + 5, -84, w + 3, -55),
                    (w * 0.68, -48, -w * 0.68, -48, -w - 3, -55)),
            contour(shade, (-w + 2, -55), (0, -50), (w - 2, -55), (w - 4, -49), (-w + 4, -49)),
        ]
    if view == "profile":
        return [
            contour(INK, (-w * 0.94, -52), (-w * 0.98, -88, w * 0.72, -92, w * 0.80, -64),
                    (w * 1.18, -55), (w * 1.16, -49), (w * 0.56, -52), (-w * 0.78, -46), (-w * 0.94, -52)),
            contour(color, (-w * 0.88, -54), (-w * 0.92, -84, w * 0.66, -88, w * 0.74, -64),
                    (w * 0.60, -54), (-w * 0.74, -49), (-w * 0.88, -54)),
            contour(peak, (w * 0.48, -62), (w * 1.12, -55), (w * 1.10, -51), (w * 0.46, -54)),
            contour(accent, (-w * 0.70, -56), (w * 0.52, -58), weight=2.2),
        ]
    shift = 8 if view == "three_quarter" else 0
    return [
        contour(INK, (-w - 6, -56), (-w - 7, -92, w + 7, -92, w + 6, -56),
                (w + 8 + shift * 0.5, -50), (shift, -43, -w - 8 + shift * 0.2, -50, -w - 6, -56)),
        contour(color, (-w - 3, -57), (-w - 4, -88, w + 4, -88, w + 3, -57),
                (w - 2, -55), (0, -60, -w + 2, -55, -w - 3, -57)),
        contour(peak, (-w - 5 + shift * 0.2, -56), (0, -60, w + 5 + shift * 0.5, -56, w + 6 + shift * 0.5, -51),
                (shift, -46, -w - 5 + shift * 0.2, -51, -w - 5 + shift * 0.2, -56)),
        contour("#ffffff28", (-w * 0.55, -78), (0, -84), (w * 0.45, -80), weight=2.4),
    ]


def wide_hat(w, color, accent, view="front"):
    """Wide-brimmed felt hat (traditional early-20th-century rural/town hat)."""
    hat_col = accent or color
    shade = mix(hat_col, "#000000", 0.28)
    band = mix(hat_col, "#000000", 0.55)
    if view == "back":
        return [
            ellipse(INK, (-w - 26, -70, w + 26, -46)),
            ellipse(hat_col, (-w - 22, -67, w + 22, -49)),
            contour(INK, (-w * 0.82, -56), (-w * 0.76, -102), (w * 0.76, -102), (w * 0.82, -56)),
            contour(hat_col, (-w * 0.76, -58), (-w * 0.70, -98), (w * 0.70, -98), (w * 0.76, -58)),
            contour(shade, (0, -96), (w * 0.70, -96), (w * 0.74, -58), (0, -58)),
            contour(INK, (-w * 0.78, -68), (w * 0.78, -68), (w * 0.79, -58), (-w * 0.79, -58)),
            contour(band, (-w * 0.75, -66), (w * 0.75, -66), (w * 0.76, -60), (-w * 0.76, -60)),
        ]
    if view == "profile":
        return [
            ellipse(INK, (-w * 1.24, -70, w * 1.18, -48)),
            ellipse(hat_col, (-w * 1.18, -67, w * 1.12, -51)),
            contour(INK, (-w * 0.74, -58), (-w * 0.66, -102), (w * 0.56, -102), (w * 0.64, -58)),
            contour(hat_col, (-w * 0.68, -60), (-w * 0.60, -98), (w * 0.50, -98), (w * 0.58, -60)),
            contour(INK, (-w * 0.70, -68), (w * 0.60, -68), (w * 0.61, -58), (-w * 0.71, -58)),
            contour(band, (-w * 0.67, -66), (w * 0.57, -66), (w * 0.58, -60), (-w * 0.68, -60)),
        ]
    shift = 6 if view == "three_quarter" else 0
    return [
        ellipse(INK, (-w - 26 + shift * 0.4, -70, w + 26 + shift * 0.4, -46)),
        ellipse(hat_col, (-w - 22 + shift * 0.4, -67, w + 22 + shift * 0.4, -49)),
        contour(INK, (-w * 0.80, -56), (-w * 0.72, -102), (0, -97), (w * 0.72, -102), (w * 0.80, -56)),
        contour(hat_col, (-w * 0.74, -58), (-w * 0.66, -98), (0, -93), (w * 0.66, -98), (w * 0.74, -58)),
        contour(shade, (0, -93), (w * 0.66, -98), (w * 0.74, -58), (0, -58)),
        contour(INK, (-w * 0.77, -68), (w * 0.77, -68), (w * 0.78, -58), (-w * 0.78, -58)),
        contour(band, (-w * 0.74, -66), (w * 0.74, -66), (w * 0.75, -60), (-w * 0.75, -60)),
    ]


def moustache(w, hair, view="front"):
    """Full period moustache seated under the nose and above the upper lip."""
    if view == "back":
        return []
    shade = mix(hair, "#000000", 0.22)
    if view == "profile":
        lip = ((w * 0.80, -18.5), (w * 0.90, -16, w * 0.88, -12, w * 0.80, -11.5), (w * 0.66, -12, w * 0.56, -11, w * 0.46, -8),
               (w * 0.48, -14, w * 0.58, -19, w * 0.80, -18.5))
        return [
            contour(INK, *lip, weight=2.6),
            contour(hair, *lip),
            contour(shade, (w * 0.76, -15), (w * 0.64, -15, w * 0.56, -12, w * 0.50, -9), weight=1.3),
        ]
    shift = 9 if view == "three_quarter" else 0
    return [
        contour(INK, (-18 + shift, -12), (-10 + shift, -22, -2 + shift, -21, shift, -18),
                (2 + shift, -21, 10 + shift, -22, 18 + shift, -12),
                (11 + shift, -10, 4 + shift, -13, shift, -14),
                (-4 + shift, -13, -11 + shift, -10, -18 + shift, -12)),
        contour(hair, (-16 + shift, -13), (-9 + shift, -20, -2 + shift, -19, shift, -17),
                (2 + shift, -19, 9 + shift, -20, 16 + shift, -13),
                (10 + shift, -12, 4 + shift, -14, shift, -15),
                (-4 + shift, -14, -10 + shift, -12, -16 + shift, -13)),
        contour(shade, (-12 + shift, -14), (shift, -16), (12 + shift, -14), weight=1.5),
    ]


def messy_tufts(w, hair, view="front"):
    """Low, irregular tufts over a short cut: tousled, not spiky."""
    if view == "profile":
        xs, top = (-w * 0.85, -w * 0.55, -w * 0.25, w * 0.05, w * 0.35, w * 0.65), -72
    else:
        sh = 6 if view == "three_quarter" else 0
        xs, top = tuple(sh + w * f for f in (-0.9, -0.55, -0.2, 0.15, 0.5, 0.85)), -74
    lifts = (5, 11, 8, 13, 7, 10)
    leans = (-4, 3, -2, 5, -3, 4)
    pts = [(xs[0] - 4, top + 16)]
    for x, l, d in zip(xs, lifts, leans):
        pts += [(x - 5, top + 2), (x + d, top - l), (x + 6, top + 3)]
    pts += [(xs[-1] + 4, top + 16)]
    hl = mix(hair, "#ffffff", 0.18)
    return [
        contour(INK, *pts, pts[0], weight=3.0),
        contour(hair, *pts, pts[0]),
        *[contour(hl, (x - 2, top + 4), (x + d * 0.6, top - l * 0.6), weight=1.6) for x, l, d in zip(xs, lifts, leans)],
    ]


def mole(w, view="front"):
    """Small dark mole on the cheek, beside the mouth (character's right)."""
    if view == "back":
        return []
    if view == "profile":
        x, y = w * 0.52, -12
    else:
        shift = 9 if view == "three_quarter" else 0
        x, y = w * 0.44 + shift * 0.8, -16
    return [ellipse("#3a2218d0", (x - 2.4, y - 2.4, x + 2.4, y + 2.4))]


def stubble(w, hair, chin, view="front"):
    """Light beard shadow over jaw, chin and upper lip."""
    if view == "back":
        return []
    tone = mix(hair, "#000000", 0.1)[:7] + "1a"
    if view == "profile":
        return [
            contour(tone, (-w * 0.10, -16), (w * 0.10, -4, w * 0.40, chin - 2, w * 0.78, chin - 6),
                    (w * 0.92, -2), (w * 0.82, -14), (w * 0.50, -10, w * 0.20, -12, -w * 0.10, -16)),
        ]
    shift = 9 if view == "three_quarter" else 0
    return [
        contour(tone, (-w * 0.88 + shift * 0.3, -16), (-w * 0.80 + shift * 0.4, 0, -w * 0.30 + shift, chin, shift, chin + 1),
                (w * 0.30 + shift, chin, w * 0.80 + shift, 0, w * 0.88 + shift, -16),
                (w * 0.55 + shift, -10), (w * 0.20 + shift, -6, -w * 0.20 + shift, -6, -w * 0.55 + shift * 0.6, -10)),
        contour(tone, (-14 + shift, -14), (shift, -18), (14 + shift, -14), weight=2.4),
    ]


def headset(w, accent, view="front"):
    """Gaming headset: headband over the crown, ear cups and a mic boom."""
    band = "#1d1d24"
    cup = "#26262e"
    glow = accent or "#39d0ff"
    if view == "back":
        return [
            contour(INK, (-w - 6, -20), (-w - 10, -96, w + 10, -96, w + 6, -20), weight=7.5),
            contour(band, (-w - 6, -20), (-w - 10, -96, w + 10, -96, w + 6, -20), weight=5),
            ellipse(INK, (-w - 13, -34, -w + 3, -6)), ellipse(cup, (-w - 11, -32, -w + 1, -8)),
            ellipse(INK, (w - 3, -34, w + 13, -6)), ellipse(cup, (w - 1, -32, w + 11, -8)),
        ]
    if view == "profile":
        cx = -w * 0.16
        return [
            contour(INK, (cx, -20), (cx - 4, -70, cx + 2, -92, cx + 4, -94), weight=7.5),
            contour(band, (cx, -20), (cx - 4, -70, cx + 2, -92, cx + 4, -94), weight=5),
            ellipse(INK, (cx - 12, -34, cx + 12, -4)), ellipse(cup, (cx - 10, -32, cx + 10, -6)),
            ellipse(glow, (cx - 4, -23, cx + 4, -15)),
            contour(INK, (cx + 6, -10), (w * 0.30, -2, w * 0.60, -4, w * 0.78, -8), weight=4),
            contour(band, (cx + 6, -10), (w * 0.30, -2, w * 0.60, -4, w * 0.78, -8), weight=2.4),
            ellipse(INK, (w * 0.74, -12, w * 0.86, -4)),
        ]
    shift = 8 if view == "three_quarter" else 0
    lx, rx = -w - 5 + shift * 0.6, w + 5 + shift * 0.2
    out = [
        contour(INK, (lx, -22), (lx - 4, -98, rx + 4, -98, rx, -22), weight=7.5),
        contour(band, (lx, -22), (lx - 4, -98, rx + 4, -98, rx, -22), weight=5),
        ellipse(INK, (lx - 9, -36, lx + 7, -6)), ellipse(cup, (lx - 7, -34, lx + 5, -8)),
    ]
    if view != "three_quarter":
        out += [ellipse(INK, (rx - 7, -36, rx + 9, -6)), ellipse(cup, (rx - 5, -34, rx + 7, -8)),
                ellipse(glow, (rx - 2, -25, rx + 4, -16))]
    out += [
        ellipse(glow, (lx - 4, -25, lx + 2, -16)),
        contour(INK, (lx + 2, -10), (lx + 6, 2, -10 + shift, 0, -5 + shift, -6), weight=4),
        contour(band, (lx + 2, -10), (lx + 6, 2, -10 + shift, 0, -5 + shift, -6), weight=2.4),
        ellipse(INK, (-9 + shift, -10, -2 + shift, -3)),
    ]
    return out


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
