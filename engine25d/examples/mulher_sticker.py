"""Gera uma cena de demonstração com uma personagem articulada, sem arquivos de imagem."""
import argparse
import json
from math import cos, radians, sin, tau
from pathlib import Path

WIDTH, HEIGHT, DURATION, FPS = 640, 700, 5, 30

INK = "#302137"
HAIR = "#3c2738"
HAIR_LIGHT = "#654054"
SKIN = "#e59b75"
SKIN_LIGHT = "#f4b993"
SKIN_SHADE = "#bc705f"
DRESS = "#992955"
DRESS_LIGHT = "#cf4875"
DRESS_SHADE = "#6e204c"
GOLD = "#ffd38a"


def ellipse(fill, box):
    return {"type": "ellipse", "fill": fill, "box": box}


def curve(fill, start, *segments, weight=None):
    """Aproxime curvas cúbicas para as formas nativas da engine."""
    points = [start]
    for segment in segments:
        if len(segment) == 2:
            points.append(segment)
            continue
        x0, y0 = points[-1]
        x1, y1, x2, y2, x3, y3 = segment
        for index in range(1, 11):
            t = index / 10
            u = 1 - t
            points.append((
                u**3 * x0 + 3 * u**2 * t * x1 + 3 * u * t**2 * x2 + t**3 * x3,
                u**3 * y0 + 3 * u**2 * t * y1 + 3 * u * t**2 * y2 + t**3 * y3,
            ))
    shape = {"type": "polygon", "fill": fill, "points": points}
    if weight is not None:
        shape.update(type="line", weight=weight)
    return shape


def track(values):
    if all(abs(value - values[0]) < 0.0001 for value in values):
        return round(values[0], 4)
    return [{"time": index / FPS, "value": round(value, 4)} for index, value in enumerate(values)]


def layer(name, shapes, pivot, motion=None, opacity=None):
    # Centralize o plano no pivô antes de aplicar a transformação da cena.
    px, py = pivot
    xs, ys = [], []
    for shape in shapes:
        points = shape["points"] if "points" in shape else (shape["box"][:2], shape["box"][2:])
        xs.extend(abs(x - px) for x, _ in points)
        ys.extend(abs(y - py) for _, y in points)
    rx, ry = int(max(xs)) + 5, int(max(ys)) + 5

    art = []
    for shape in shapes:
        shape = dict(shape)
        if "points" in shape:
            shape["points"] = [[round(x - px + rx, 2), round(y - py + ry, 2)] for x, y in shape["points"]]
        else:
            x0, y0, x1, y1 = shape["box"]
            shape["box"] = [x0 - px + rx, y0 - py + ry, x1 - px + rx, y1 - py + ry]
        art.append(shape)

    def state(time):
        x, y, angle = motion(time) if motion else (px, py, 0)
        return x - WIDTH / 2, y - HEIGHT / 2, angle, opacity(time) if opacity else 1

    poses = [state(index / FPS) for index in range(DURATION * FPS + 1)]
    return {
        "name": name, "type": "shapes", "width": 2 * rx, "height": 2 * ry,
        **{field: track(values) for field, values in zip(("x", "y", "rotation", "opacity"), zip(*poses))},
        "shapes": art,
    }


def ease(time, start, end):
    p = max(0, min(1, (time - start) / (end - start)))
    return p * p * (3 - 2 * p)


def rise(time):
    return ease(time, 0.65, 1.45) * (1 - ease(time, 3.28, 4.15))


def breath(time):
    return sin(tau * time / 2.5)


def torso(time):
    return 312 + 0.9 * breath(time), 252 - 2.1 * breath(time), -0.65 * breath(time)


def head(time):
    x, y, angle = torso(time)
    return x, y - 23, angle + 2.4 * sin(tau * time / 5) + 5 * rise(time)


def end_of_bone(x, y, angle, length):
    angle = radians(angle)
    return x - sin(angle) * length, y + cos(angle) * length


def shoulder(time):
    x, y, _ = torso(time)
    return x + 53, y - 5, -22 - 40 * rise(time)


def elbow(time):
    x, y, angle = shoulder(time)
    x, y = end_of_bone(x, y, angle, 61)
    lift = rise(time)
    return x, y, -14 - 146 * lift + 13 * lift * sin(tau * (time - 1.42) / 0.48)


def wrist(time):
    x, y, angle = elbow(time)
    x, y = end_of_bone(x, y, angle, 57)
    return x, y, angle + 12 * rise(time) * sin(tau * (time - 1.48) / 0.48)


def blink(time):
    return max(max(0, 1 - abs(time - at) / 0.105) for at in (0.54, 2.56, 4.50))


def glint(x, y, size, fill):
    sx, sy = size * 0.30, size * 0.30
    return curve(fill, (x, y - size), (x + sx, y - sy), (x + size, y),
                 (x + sx, y + sy), (x, y + size), (x - sx, y + sy),
                 (x - size, y), (x - sx, y - sy))


def build_scene():
    backdrop = [
        ellipse("#382746", (104, 82, 536, 514)),
        ellipse("#493252", (109, 87, 531, 509)),
        ellipse("#553858", (137, 113, 503, 481)),
        ellipse("#6c456440", (169, 146, 471, 448)),
        curve("#e7adc96b", (105, 360), (54, 265, 105, 147, 199, 107), weight=1.4),
        curve("#e7adc96b", (485, 123), (557, 166, 577, 278, 540, 357), weight=1.4),
        glint(155, 212, 17, "#f4bd9a"), glint(482, 163, 18, "#f4bd9a"),
        glint(526, 350, 13, "#e487ad"), glint(111, 347, 11, "#e487ad"),
        glint(188, 452, 12, "#a56995"), glint(451, 444, 10, "#a56995"),
        ellipse("#ed9db280", (132, 243, 138, 249)),
        ellipse("#ed9db280", (504, 194, 509, 199)),
        ellipse("#ed9db280", (497, 379, 502, 384)),
        ellipse("#8d5d8890", (166, 396, 170, 400)),
        ellipse("#191323", (203, 607, 435, 628)),
        ellipse("#100d1b80", (236, 612, 403, 622)),
    ]
    legs = [
        curve(SKIN_SHADE, (312, 375), (342, 371, 366, 383, 358, 408),
              (351, 438, 346, 472, 341, 492), (339, 514, 351, 553, 358, 573),
              (363, 587, 369, 591, 362, 599), (352, 604, 342, 598, 338, 586),
              (327, 563, 307, 526, 309, 493), (307, 457, 294, 410, 312, 375)),
        curve(SKIN, (271, 374), (287, 363, 324, 381, 322, 407),
              (318, 442, 302, 471, 293, 499), (284, 525, 282, 555, 286, 579),
              (289, 591, 293, 600, 284, 605), (272, 611, 265, 600, 267, 585),
              (260, 545, 257, 518, 265, 490), (268, 461, 258, 424, 262, 395),
              (264, 384, 267, 378, 271, 374)),
        curve(SKIN_LIGHT, (280, 427), (284, 449, 278, 475, 273, 498),
              (268, 525, 270, 547, 273, 558), (276, 526, 280, 505, 289, 481),
              (296, 461, 296, 438, 293, 423), (280, 427)),
        curve("#5b204b", (337, 579), (343, 584, 353, 584, 361, 579),
              (366, 587, 376, 594, 389, 597), (396, 600, 396, 606, 390, 607),
              (370, 609, 353, 606, 344, 601), (343, 612), (337, 612), (337, 579)),
        curve(DRESS_SHADE, (266, 581), (271, 587, 280, 588, 287, 582),
              (293, 590, 300, 598, 317, 602), (323, 603, 324, 611, 315, 613),
              (294, 614, 279, 610, 272, 605), (272, 615), (266, 615), (266, 581)),
        curve("#e2678a", (276, 600), (284, 604, 297, 606, 310, 606), weight=1.7),
    ]
    back_hair = [
        curve(HAIR, (303, 99), (350, 91, 384, 126, 380, 167),
              (380, 200, 399, 219, 386, 246), (374, 282, 349, 282, 329, 265),
              (303, 287, 265, 279, 250, 260), (227, 237, 240, 207, 237, 177),
              (222, 134, 258, 91, 303, 99)),
        curve(HAIR_LIGHT, (256, 192), (264, 216, 251, 234, 273, 252),
              (262, 245, 261, 233, 278, 220), (259, 207, 262, 197, 256, 192)),
        curve("#54364e", (364, 170), (355, 204, 384, 228, 368, 253),
              (388, 237, 379, 220, 375, 200), (371, 186, 372, 178, 364, 170)),
    ]
    upper_arm = [
        curve(SKIN_SHADE, (365, 232), (377, 232, 382, 243, 379, 255),
              (377, 272, 378, 291, 376, 308), (376, 321, 356, 323, 353, 307),
              (350, 289, 350, 264, 350, 250), (349, 241, 356, 234, 365, 232)),
        curve(SKIN, (365, 235), (376, 234, 377, 247, 376, 254),
              (372, 273, 375, 295, 372, 306), (370, 314, 359, 314, 357, 304),
              (354, 283, 354, 261, 354, 251), (353, 243, 356, 237, 365, 235)),
    ]
    forearm = [
        curve(SKIN_SHADE, (0, -12), (12, -13, 14, -2, 12, 8),
              (10, 25, 8, 46, 7, 57), (5, 65, -6, 65, -8, 58),
              (-11, 39, -14, 18, -13, 4), (-14, -4, -10, -12, 0, -12)),
        curve(SKIN, (0, -9), (10, -10, 11, -2, 9, 8),
              (7, 30, 5, 48, 4, 57), (3, 62, -5, 62, -6, 55),
              (-8, 39, -10, 20, -10, 5), (-11, -2, -8, -9, 0, -9)),
    ]
    hand = [
        curve(SKIN, (-7, -5), (0, -9, 7, -4, 9, 4), (13, 7), (18, 11),
              (20, 15, 16, 18, 12, 15), (8, 13), (14, 24), (15, 29, 11, 30, 9, 26),
              (5, 20), (7, 30), (7, 35, 2, 35, 1, 30), (-1, 21), (-2, 31),
              (-3, 36, -7, 34, -7, 30), (-7, 20), (-11, 27), (-14, 31, -17, 28, -15, 24),
              (-11, 12), (-10, 7, -10, 2, -7, -5)),
        curve("#fe4784", (13, 25), (12, 28), (10, 24), weight=1.6),
        curve("#fe4784", (4, 29), (4, 32), (2, 29), weight=1.6),
        curve("#fe4784", (-4, 28), (-5, 31), (-6, 28), weight=1.6),
        curve(SKIN_SHADE, (5, 13), (0, 10, -2, 13, -3, 16), weight=1.4),
        curve(GOLD, (-7, 0), (-4, 3, 3, 4, 8, 1), weight=2.6),
    ]
    hip_arm = [
        curve(SKIN_SHADE, (268, 235), (278, 235, 279, 249, 272, 259),
              (265, 271, 255, 285, 254, 296), (260, 303, 271, 309, 283, 313),
              (292, 319, 287, 329, 279, 326), (261, 325, 232, 312, 231, 299),
              (230, 286, 238, 260, 248, 244), (255, 232, 261, 231, 268, 235)),
        curve(SKIN, (261, 238), (270, 236, 275, 244, 269, 252),
              (260, 270, 248, 286, 249, 298), (258, 306, 273, 314, 285, 318),
              (273, 321, 240, 309, 236, 300), (236, 283, 249, 251, 261, 238)),
    ]
    outfit = [
        curve(SKIN_SHADE, (291, 207), (306, 201, 322, 203, 330, 209),
              (324, 229, 335, 234, 351, 235), (368, 237, 367, 250, 356, 266),
              (329, 296, 284, 293, 260, 257), (249, 240, 267, 235, 279, 234),
              (291, 231, 295, 222, 291, 207)),
        curve(SKIN, (295, 215), (307, 221, 316, 221, 326, 216),
              (324, 230, 336, 237, 352, 238), (362, 241, 359, 251, 352, 261),
              (330, 287, 282, 288, 263, 255), (257, 245, 267, 238, 281, 237),
              (287, 235, 293, 229, 295, 215)),
        curve(DRESS_SHADE, (267, 235), (275, 239, 281, 250, 283, 255),
              (290, 250, 306, 252, 313, 264), (323, 252, 338, 247, 348, 254),
              (350, 247, 353, 242, 356, 237), (363, 237, 369, 242, 373, 247),
              (367, 252, 365, 262, 368, 269), (384, 294, 365, 313, 344, 324),
              (341, 337, 359, 355, 366, 382), (366, 395, 366, 404, 363, 411),
              (344, 418, 272, 421, 252, 405), (248, 373, 266, 344, 274, 326),
              (254, 315, 242, 300, 251, 276), (255, 264, 259, 248, 259, 239),
              (267, 235)),
        curve(DRESS, (269, 242), (274, 248, 277, 256, 281, 261),
              (292, 254, 307, 259, 313, 270), (322, 256, 339, 251, 350, 259),
              (355, 248, 358, 244, 362, 243), (358, 259, 363, 265, 366, 276),
              (376, 295, 361, 309, 339, 320), (333, 340, 354, 359, 360, 384),
              (361, 392, 360, 402, 359, 407), (327, 414, 273, 413, 258, 402),
              (256, 371, 272, 345, 279, 327), (281, 319, 271, 314, 264, 308),
              (251, 297, 253, 283, 259, 269), (264, 257, 265, 247, 269, 242)),
        curve("#b63865", (256, 289), (259, 269, 278, 258, 295, 263),
              (306, 265, 311, 273, 313, 278), (299, 272, 285, 275, 274, 285),
              (266, 294, 264, 299, 267, 304), (260, 301, 256, 297, 256, 289)),
        curve("#b63865", (315, 284), (318, 269, 335, 257, 350, 260),
              (359, 265, 363, 274, 364, 281), (355, 275, 341, 273, 328, 280),
              (322, 283, 319, 286, 317, 291), (315, 289, 314, 286, 315, 284)),
        curve(DRESS_LIGHT, (267, 277), (274, 270, 285, 267, 292, 269), weight=2.6),
        curve(DRESS_SHADE, (280, 320), (299, 331, 322, 331, 340, 319),
              (334, 333, 340, 343, 344, 352), (328, 346, 309, 347, 289, 340),
              (286, 347, 279, 354, 275, 360), (277, 344, 282, 330, 280, 320)),
        curve("#e0688f90", (278, 359), (269, 371, 267, 390, 269, 398), weight=2.5),
        curve("#ed98aeaa", (262, 401), (280, 411, 331, 413, 355, 405), weight=2),
        curve(GOLD, (283, 238), (292, 251, 312, 254, 327, 240), weight=1.8),
        ellipse(GOLD, (307, 245, 314, 254)),
    ]
    hip_hand = [
        curve(SKIN, (276, 313), (282, 311, 289, 313, 294, 317), (298, 321, 294, 324, 291, 322),
              (285, 319), (294, 327), (296, 330, 293, 333, 290, 330), (282, 325),
              (288, 333), (289, 335, 286, 338, 282, 334), (274, 327), (269, 321, 273, 317, 276, 313)),
        curve("#fe4784", (292, 328), (290, 327), weight=2),
        curve(GOLD, (274, 313), (269, 314, 268, 319, 271, 322), weight=2.3),
    ]
    face = [
        ellipse(SKIN_SHADE, (256, 169, 280, 200)),
        ellipse(SKIN_SHADE, (344, 164, 365, 196)),
        curve(SKIN, (261, 153), (258, 122, 283, 110, 312, 110),
              (342, 108, 360, 132, 356, 165), (356, 185, 352, 203, 335, 216),
              (321, 227, 307, 232, 294, 223), (275, 214, 266, 197, 263, 178), (261, 153)),
        curve(SKIN_LIGHT, (279, 164), (281, 143, 307, 130, 329, 140),
              (344, 148, 344, 172, 337, 193), (331, 210, 318, 222, 304, 219),
              (286, 216, 277, 196, 279, 164)),
        ellipse("#db6b796d", (270, 185, 291, 195)),
        ellipse("#db6b7977", (331, 182, 350, 192)),
        curve("#ac625d", (310, 173), (311, 182, 301, 188, 306, 191),
              (309, 193, 314, 192, 317, 189), weight=1.7),
        curve(HAIR, (274, 164), (280, 155, 289, 155, 298, 160), weight=3.4),
        curve(HAIR, (320, 159), (328, 152, 338, 152, 345, 158), weight=3.4),
        curve("#b20d50", (291, 199), (301, 200, 304, 193, 310, 198),
              (315, 193, 320, 196, 329, 196), (322, 204, 319, 211, 309, 211),
              (304, 211, 296, 205, 291, 199)),
        curve("#fa3976", (296, 200), (305, 202, 310, 203, 324, 199),
              (320, 205, 316, 210, 309, 209), (303, 209, 299, 205, 296, 200)),
        curve("#6e193a", (295, 200), (303, 203, 311, 204, 325, 198), weight=1.5),
        curve("#ffabc1", (306, 206), (310, 207, 313, 207, 317, 205), weight=1.3),
        curve(HAIR, (249, 177), (230, 149, 241, 112, 267, 101),
              (294, 83, 331, 88, 344, 107), (373, 113, 380, 151, 356, 176),
              (354, 155, 341, 135, 326, 126), (303, 123, 296, 149, 267, 155),
              (265, 163, 262, 177, 269, 188), (262, 188, 253, 182, 249, 177)),
        curve(HAIR_LIGHT, (247, 151), (250, 108, 300, 93, 325, 112),
              (310, 105, 293, 120, 278, 131), (269, 139, 254, 143, 247, 151)),
        curve("#87516a", (258, 130), (271, 113, 298, 106, 314, 111), weight=2.2),
        curve(HAIR_LIGHT, (345, 120), (361, 129, 367, 151, 358, 160),
              (355, 145, 351, 133, 345, 120)),
        curve(GOLD, (265, 190), (253, 192, 253, 213, 264, 214),
              (274, 213, 276, 201, 271, 199), weight=3.4),
        curve(GOLD, (354, 187), (366, 188, 368, 207, 358, 210),
              (349, 211, 344, 201, 348, 196), weight=3.1),
        ellipse("#fff0b8", (258, 187, 265, 194)),
        ellipse("#fff0b8", (350, 185, 356, 191)),
    ]
    eyes = [
        curve("#fff0e9", (274, 176), (282, 165, 292, 165, 301, 173), (293, 182, 281, 182, 274, 176)),
        curve("#fff0e9", (318, 172), (326, 162, 338, 162, 345, 168), (337, 177, 327, 178, 318, 172)),
        ellipse("#784337", (282, 167, 294, 180)),
        ellipse("#784337", (326, 164, 338, 177)),
        ellipse(INK, (285, 169, 292, 178)),
        ellipse(INK, (329, 166, 336, 175)),
        ellipse("#fff8eb", (288, 168, 291, 171)),
        ellipse("#fff8eb", (332, 165, 335, 168)),
        curve(INK, (272, 170), (274, 174), (282, 166, 291, 165, 301, 173), weight=2.7),
        curve(INK, (318, 172), (325, 163, 336, 161, 345, 168), (349, 163), weight=2.7),
    ]
    eyelids = [
        curve(INK, (273, 173), (280, 179, 291, 178, 300, 172), weight=3),
        curve(INK, (319, 171), (329, 176, 340, 174, 346, 167), weight=3),
    ]
    layers = [
        layer("Cenário", backdrop, (320, 350)),
        layer("Pernas e sapatos", legs, (312, 401)),
        layer("Cabelo atrás", back_hair, (312, 229), head),
        layer("Braço direito", upper_arm, (365, 247), shoulder),
        layer("Antebraço direito", forearm, (0, 0), elbow),
        layer("Mão direita", hand, (0, 0), wrist),
        layer("Braço apoiado", hip_arm, (312, 252), torso),
        layer("Vestido e colar", outfit, (312, 252), torso),
        layer("Mão na cintura", hip_hand, (312, 252), torso),
        layer("Rosto e cabelo", face, (312, 229), head),
        layer("Olhos abertos", eyes, (312, 229), head, lambda time: 1 - blink(time)),
        layer("Piscada", eyelids, (312, 229), head, blink),
    ]
    return {
        "width": WIDTH, "height": HEIGHT, "duration": DURATION, "fps": FPS,
        "background": "#241a31", "layers": layers,
    }


def main():
    from engine25d import AssetLibrary
    from engine25d.library import ensure_editable

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", type=Path, default=Path("out/mulher-sticker.json"))
    output = parser.parse_args().output
    if output.suffix.lower() != ".json":
        parser.error("A saída da cena deve ter a extensão .json.")
    ensure_editable(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    scene = build_scene()
    output.write_text(json.dumps(scene, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    library = AssetLibrary()
    character = library.save_scene_data(output.stem, {**scene, "layers": scene["layers"][1:]},
                                        source=output, kind="character")
    saved = library.save_scene_data(output.stem, scene, source=output)
    print(output, character.descriptor, saved.descriptor, sep="\n")


if __name__ == "__main__":
    main()
