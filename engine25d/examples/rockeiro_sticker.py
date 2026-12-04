"""Gera o roqueiro, o riff e os efeitos a partir da mesma lista de acordes."""
import argparse
import json
import random
import wave
from array import array
from math import cos, exp, radians, sin, tanh, tau
from pathlib import Path
from struct import pack

from mulher_sticker import DURATION, FPS, HEIGHT, WIDTH, curve, ease, ellipse, glint, layer, track

INK = "#0e1021"
LEATHER = "#24213a"
LEATHER_LIGHT = "#50436a"
PANTS = "#171b31"
SKIN = "#c77c5e"
SKIN_LIGHT = "#efa978"
SKIN_SHADE = "#8d4d52"
HAIR = "#211527"
HAIR_LIGHT = "#4a2b4e"
GOLD = "#f6bf73"
PINK = "#fc4e91"
AQUA = "#68f6eb"

# Quadro de ataque, nota MIDI fundamental. A imagem e o áudio compartilham estes eventos.
CHORDS = [(21, 40), (42, 43), (63, 45), (82, 43), (105, 38), (127, 40)]
HITS = [frame / FPS for frame, _ in CHORDS]
BODY_PIVOT = (315, 345)
HEAD_PIVOT = (307, 236)
ELBOW = (242, 338)
BRIDGE = (312, 365)


def pulse(time, attack, lead, decay):
    return ease(time, attack - lead, attack) * (1 - ease(time, attack, attack + decay))


def impact(time):
    return max(pulse(time, hit, 0.055, 0.28) for hit in HITS)


def body(time):
    sway = sin(tau * time / 2.5)
    strike = impact(time)
    return BODY_PIVOT[0] + 2 * sway, BODY_PIVOT[1] - 2.3 * sway + 3 * strike, -1.6 * sway + 3.3 * strike


def follow(time, point, extra_angle=0):
    x, y, angle = body(time)
    dx, dy = point[0] - BODY_PIVOT[0], point[1] - BODY_PIVOT[1]
    a = radians(angle)
    return x + dx * cos(a) - dy * sin(a), y + dx * sin(a) + dy * cos(a), angle + extra_angle


def head(time):
    nod = 6 * sin(tau * time / 2.5) + 9 * impact(time)
    return follow(time, HEAD_PIVOT, nod)


def hair_motion(time):
    swing = -5 * sin(tau * (time - 0.15) / 2.5) - 10 * impact(time)
    return follow(time, HEAD_PIVOT, swing)


def pick_hand(time):
    windup = sum(pulse(time, hit - 0.09, 0.09, 0.09) for hit in HITS)
    follow_through = sum(pulse(time, hit + 0.07, 0.09, 0.21) for hit in HITS)
    return follow(time, ELBOW, -24 * windup + 21 * follow_through)


def stage_art():
    shapes = [
        ellipse("#1e2043", (67, 72, 573, 578)),
        ellipse("#272651", (96, 101, 544, 549)),
        ellipse("#332955", (121, 126, 519, 524)),
        ellipse("#443160", (147, 151, 493, 497)),
        ellipse("#543768", (169, 173, 471, 475)),
        curve("#7e6fb779", (99, 395), (46, 266, 133, 127, 245, 98), weight=1.8),
        curve("#bd66c589", (397, 94), (518, 110, 588, 222, 551, 372), weight=1.8),
        curve("#7264b15d", (76, 551), (160, 537), (499, 537), (572, 551), weight=1.5),
        ellipse("#0b0c1d", (111, 588, 524, 623)),
        ellipse("#a351ae38", (151, 590, 488, 613)),
        ellipse("#0b0c1d", (157, 596, 496, 618)),
    ]
    for x, y in ((96, 469), (492, 445)):
        shapes.extend([
            curve("#111329", (x, y), (x + 59, y - 7), (x + 64, y + 92), (x, y + 100)),
            curve("#3a345a", (x + 6, y + 7), (x + 52, y + 1), (x + 56, y + 84), (x + 6, y + 91)),
            curve("#211f36", (x + 11, y + 14), (x + 47, y + 9), (x + 50, y + 79), (x + 11, y + 85)),
            ellipse("#121427", (x + 17, y + 24, x + 43, y + 50)),
            ellipse("#4f456973", (x + 25, y + 32, x + 35, y + 42)),
            ellipse("#121427", (x + 17, y + 54, x + 45, y + 80)),
            ellipse("#4f456973", (x + 26, y + 63, x + 36, y + 73)),
            ellipse("#ec599c9f", (x + 15, y + 13, x + 19, y + 17)),
        ])
    shapes.extend([
        glint(139, 204, 13, "#b490d9"), glint(455, 140, 12, "#b490d9"),
        glint(505, 180, 18, "#85d4ef"), glint(536, 337, 11, "#ed90ca"),
        glint(100, 328, 14, "#ed90ca"), glint(449, 500, 10, "#8c72bc"),
    ])
    return shapes


def boots_art():
    return [
        curve(INK, (239, 403), (270, 374, 340, 384, 370, 407),
              (394, 439, 408, 480, 415, 520), (420, 541, 425, 558, 435, 570),
              (416, 586), (390, 568), (371, 522), (331, 461),
              (317, 453), (286, 481), (257, 525), (236, 577), (207, 579),
              (203, 557), (217, 511), (217, 466, 224, 429, 239, 403)),
        curve(PANTS, (244, 406), (275, 385, 341, 392, 365, 412),
              (383, 440, 400, 481, 406, 521), (411, 542, 419, 559, 425, 569),
              (414, 576), (397, 562), (379, 518), (337, 453), (320, 445),
              (282, 477), (254, 521), (232, 569), (213, 571), (211, 556),
              (225, 509), (227, 462, 231, 430, 244, 406)),
        curve("#625680", (234, 500), (244, 479, 266, 458, 285, 450), weight=3),
        curve("#60527e", (353, 460), (368, 484, 390, 502, 395, 521), weight=3),
        curve("#846886", (225, 512), (249, 502), (240, 514), (224, 518)),
        curve("#504160", (222, 525), (243, 517), (237, 527), (222, 531)),
        curve(INK, (204, 552), (220, 544, 242, 550, 244, 565),
              (245, 580, 236, 602, 227, 607), (210, 612, 180, 612, 165, 607),
              (154, 605, 155, 594, 166, 588), (182, 583, 198, 574, 204, 552)),
        curve(LEATHER, (209, 553), (222, 552, 235, 555, 236, 567),
              (235, 578, 226, 595, 224, 600), (207, 604, 181, 606, 165, 602),
              (164, 598, 172, 594, 180, 591), (193, 584, 202, 576, 209, 553)),
        curve(INK, (386, 546), (394, 550, 411, 546, 425, 540),
              (435, 555, 439, 575, 454, 584), (470, 588, 485, 589, 490, 598),
              (496, 609, 464, 612, 440, 608), (421, 609, 402, 604, 397, 593),
              (385, 572, 381, 555, 386, 546)),
        curve(LEATHER, (392, 553), (402, 556, 413, 550, 422, 548),
              (431, 561, 434, 576, 450, 590), (468, 594, 479, 594, 483, 600),
              (483, 606, 460, 604, 441, 603), (424, 605, 409, 599, 404, 589),
              (396, 576, 391, 565, 392, 553)),
        curve("#79638a", (172, 598), (185, 601, 209, 599, 221, 594), weight=2),
        curve("#79638a", (442, 597), (453, 600, 470, 601, 477, 599), weight=2),
        *[ellipse(GOLD, (x, y, x + 4, y + 4)) for x, y in
          ((217, 563), (212, 572), (205, 580), (407, 560), (411, 570), (417, 579))],
    ]


def rear_hair_art():
    return [
        curve(HAIR, (291, 100), (315, 89, 353, 97, 373, 117),
              (398, 137, 386, 176, 402, 202), (413, 222, 440, 235, 452, 218),
              (441, 250, 407, 247, 414, 274), (399, 268, 386, 256, 380, 280),
              (348, 276, 337, 258, 315, 271), (285, 267, 270, 280, 242, 268),
              (226, 279, 203, 270, 192, 259), (224, 264, 222, 233, 210, 218),
              (192, 199, 219, 179, 222, 163), (216, 129, 251, 103, 291, 100)),
        curve(HAIR_LIGHT, (360, 126), (391, 144, 368, 178, 397, 212),
              (410, 228, 423, 238, 444, 225), (431, 247, 403, 242, 389, 228),
              (365, 204, 375, 180, 363, 166), (352, 151, 359, 145, 360, 126)),
        curve("#643b68", (380, 175), (378, 198, 402, 222, 415, 225), weight=3),
        curve(HAIR_LIGHT, (237, 151), (245, 180, 211, 197, 223, 213),
              (234, 231, 237, 246, 221, 258), (245, 252, 254, 234, 245, 211),
              (238, 190, 252, 163, 237, 151)),
    ]


def torso_art():
    return [
        curve(SKIN_SHADE, (274, 199), (303, 205, 330, 201, 336, 198),
              (337, 225, 345, 235, 359, 242), (369, 267, 269, 273, 254, 245),
              (267, 234, 272, 221, 274, 199)),
        curve(SKIN, (279, 210), (297, 218, 320, 217, 328, 208),
              (327, 228, 339, 237, 347, 242), (329, 259, 295, 263, 271, 243),
              (276, 233, 277, 222, 279, 210)),
        curve(INK, (255, 231), (270, 237, 289, 259, 311, 257),
              (331, 256, 345, 238, 358, 232), (377, 234, 396, 251, 406, 276),
              (411, 291, 403, 309, 390, 318), (378, 319), (373, 347, 390, 395, 370, 437),
              (330, 452, 265, 451, 229, 429), (237, 392, 233, 354, 227, 327),
              (205, 322, 207, 291, 216, 268), (226, 246, 242, 232, 255, 231)),
        curve("#31304c", (262, 245), (279, 248, 295, 268, 315, 267),
              (329, 267, 342, 257, 351, 247), (362, 279), (349, 333, 372, 393, 359, 433),
              (326, 442, 278, 441, 254, 424), (245, 349, 253, 282, 262, 245)),
        curve(LEATHER, (250, 238), (246, 268), (277, 273), (255, 293),
              (269, 359, 258, 407, 253, 436), (227, 427), (238, 372),
              (225, 331), (211, 319), (209, 284, 223, 252, 250, 238)),
        curve(LEATHER, (356, 238), (382, 241, 401, 269, 402, 287),
              (397, 309, 386, 319, 373, 316), (376, 353, 391, 401, 365, 430),
              (350, 430), (352, 381, 336, 339, 347, 296), (330, 274), (363, 264), (356, 238)),
        curve(LEATHER_LIGHT, (246, 248), (244, 268), (272, 274), (253, 293), (261, 329), weight=3),
        curve(LEATHER_LIGHT, (360, 248), (365, 264), (337, 277), (350, 292), weight=3),
        curve("#3e345c", (236, 262), (225, 281, 227, 303, 233, 316), weight=5),
        curve(GOLD, (275, 235), (285, 258, 315, 271, 337, 242), weight=2.2),
        glint(309, 260, 7, GOLD),
        *[ellipse(GOLD, (x, y, x + 5, y + 5)) for x, y in
          ((237, 270), (241, 280), (246, 290), (368, 266), (362, 275), (357, 283))],
        curve("#1a172b", (363, 240), (375, 249), (275, 405), (262, 402)),
        curve("#9b5a9a", (369, 246), (269, 399), weight=2.3),
        curve(SKIN_SHADE, (382, 289), (397, 283, 414, 295, 424, 300),
              (435, 292, 450, 275, 459, 278), (471, 287, 445, 314, 434, 325),
              (422, 341, 390, 316, 378, 309), (374, 302, 377, 292, 382, 289)),
        curve(SKIN, (384, 294), (397, 292, 412, 306, 424, 308),
              (436, 304, 449, 285, 457, 282), (462, 289, 441, 312, 432, 320),
              (423, 331, 398, 313, 382, 306), (379, 302, 379, 296, 384, 294)),
    ]


def guitar_art():
    shapes = [
        curve("#170f26", (358, 340), (487, 250), (482, 235), (492, 218), (508, 226),
              (537, 207), (545, 220), (518, 253), (498, 262), (367, 365)),
        curve("#5e3856", (361, 344), (494, 247), (500, 257), (367, 361)),
        curve("#b3677e", (363, 343), (495, 247), (496, 250), (364, 347)),
        curve("#ad336d", (492, 236), (496, 224), (509, 230), (534, 213),
              (540, 220), (517, 247), (500, 256)),
        curve("#281330", (240, 314), (268, 327, 287, 335, 305, 330), (373, 297),
              (360, 342), (396, 352), (364, 378), (388, 431), (330, 410),
              (281, 453), (276, 418), (225, 403), (260, 373), (240, 314)),
        curve("#ab2866", (248, 322), (279, 339, 294, 343, 309, 335), (365, 307),
              (351, 347), (386, 355), (357, 376), (377, 421), (328, 402),
              (287, 440), (283, 412), (236, 400), (267, 375), (248, 322)),
        curve("#e74889", (248, 322), (282, 345, 300, 354, 322, 338), (365, 307),
              (351, 347), (386, 355), (355, 367), (335, 397), (285, 428), (283, 412),
              (237, 400), (274, 370), (248, 322)),
        curve("#ff8bb0", (263, 339), (289, 358, 305, 360, 326, 347), (350, 332),
              weight=2.5),
        curve("#fba6c6", (248, 397), (274, 372), weight=2.6),
        curve("#772a5e", (286, 396), (312, 372), (331, 350), (348, 350),
              (350, 361), (327, 385), (305, 400), (286, 396)),
        curve("#211d33", (302, 368), (312, 361), (324, 377), (314, 384)),
        curve("#211d33", (322, 353), (332, 346), (343, 362), (333, 369)),
        curve("#f6a889", (290, 378), (296, 374), (306, 389), (300, 394)),
        ellipse("#29152d", (334, 382, 343, 391)),
        ellipse(GOLD, (335, 383, 341, 389)),
        ellipse("#29152d", (346, 376, 355, 385)),
        ellipse(GOLD, (347, 377, 353, 383)),
        *[ellipse(GOLD, (x, y, x + 6, y + 6)) for x, y in
          ((495, 231), (504, 228), (514, 224), (524, 218), (529, 225), (522, 233))],
    ]
    for fraction in (0.09, 0.18, 0.29, 0.41, 0.54, 0.68, 0.83, 0.94):
        x, y = 365 + 128 * fraction, 349 - 96 * fraction
        shapes.append(curve("#f8cda985", (x - 5, y - 6), (x + 4, y + 6), weight=1.5))
    for index in range(4):
        shapes.append(curve("#fde2baaa", (290 + 2 * index, 379 + 2 * index),
                            (510 + 2 * index, 239 + 2 * index), weight=0.9))
    return shapes


def hands_art():
    fret = [
        curve(SKIN, (435, 294), (429, 287, 437, 278, 443, 272),
              (447, 257, 450, 251, 453, 254), (457, 257, 451, 268, 450, 272),
              (464, 259), (470, 258, 472, 262, 467, 266), (456, 276),
              (471, 270), (476, 270, 476, 274, 472, 277), (454, 288),
              (456, 295, 445, 300, 435, 294)),
        curve(SKIN_LIGHT, (440, 285), (446, 278, 449, 279, 454, 276), weight=2.5),
        curve("#1d182a", (431, 299), (438, 291), (443, 295), (436, 304)),
        ellipse(GOLD, (435, 296, 440, 301)),
    ]
    picking = [
        curve(SKIN_SHADE, (238, 316), (249, 315, 260, 326, 268, 336),
              (281, 343, 294, 349, 302, 351), (313, 347, 323, 350, 330, 358),
              (337, 366, 328, 370, 320, 366), (322, 371, 317, 375, 309, 371),
              (305, 378, 295, 370, 290, 365), (263, 360, 232, 350, 230, 337),
              (228, 330, 230, 320, 238, 316)),
        curve(SKIN, (238, 322), (248, 322, 256, 330, 265, 341),
              (278, 348, 292, 353, 301, 356), (309, 351, 321, 355, 326, 363),
              (320, 365), (312, 361), (314, 368), (305, 368), (295, 361),
              (268, 356, 239, 347, 234, 337), (232, 330, 234, 324, 238, 322)),
        curve("#18152a", (286, 347), (294, 350), (289, 366), (281, 363)),
        ellipse(GOLD, (285, 351, 290, 356)),
        ellipse(GOLD, (283, 358, 288, 363)),
        curve(AQUA, (315, 362), (327, 370), (319, 372)),
    ]
    return fret, picking


def head_art():
    shapes = [
        ellipse(SKIN_SHADE, (242, 160, 271, 194)),
        ellipse(SKIN_SHADE, (348, 157, 373, 191)),
        curve(SKIN, (256, 146), (256, 113, 283, 100, 313, 102),
              (342, 105, 361, 123, 360, 154), (360, 182, 351, 211, 339, 223),
              (320, 246, 298, 240, 279, 228), (265, 217, 255, 195, 254, 175),
              (251, 164, 254, 156, 256, 146)),
        curve(SKIN_LIGHT, (274, 157), (284, 134, 329, 124, 344, 146),
              (351, 175, 342, 208, 324, 220), (311, 230, 289, 222, 282, 207),
              (274, 192, 273, 174, 274, 157)),
        curve("#331e31", (274, 203), (280, 212, 289, 215, 295, 215),
              (299, 222, 317, 222, 325, 213), (337, 209, 347, 199, 352, 190),
              (349, 206, 341, 220, 329, 229), (317, 243, 294, 237, 284, 225),
              (279, 219, 276, 210, 274, 203)),
        curve("#8e4b50", (297, 204), (307, 198, 316, 198, 329, 200),
              (323, 212, 305, 215, 297, 204)),
        curve("#371725", (300, 205), (308, 205, 320, 205, 326, 201), weight=2.4),
        curve("#f0b185", (306, 210), (311, 210, 316, 209, 319, 207), weight=1.8),
        curve(SKIN_SHADE, (311, 164), (315, 175, 303, 181, 304, 186),
              (306, 190, 316, 189, 321, 185), weight=2.2),
        curve(HAIR, (244, 168), (230, 152, 234, 125, 250, 116),
              (245, 104, 272, 87, 289, 89), (309, 76, 344, 84, 350, 105),
              (380, 111, 385, 144, 363, 179), (353, 167, 357, 147, 341, 130),
              (325, 115, 320, 111, 312, 108), (299, 126, 278, 135, 261, 141),
              (260, 156, 258, 166, 255, 181), (249, 183, 245, 173, 244, 168)),
        curve(HAIR_LIGHT, (244, 141), (244, 113, 285, 91, 319, 95),
              (295, 104, 279, 123, 263, 133), (254, 139, 251, 140, 244, 141)),
        curve("#7e456e", (253, 122), (265, 107, 287, 98, 302, 98), weight=2.5),
        curve(HAIR_LIGHT, (332, 104), (360, 109, 374, 132, 367, 152),
              (359, 127, 346, 121, 332, 104)),
        curve(GOLD, (254, 181), (246, 187, 248, 201, 258, 199), weight=3.2),
        curve(GOLD, (363, 180), (374, 180, 373, 192, 365, 195), weight=3.2),
        curve("#422a37", (253, 153), (275, 158), weight=4),
        curve("#422a37", (350, 155), (363, 151), weight=4),
        curve(GOLD, (296, 156), (306, 150, 315, 150, 325, 155), weight=3.1),
        curve(GOLD, (299, 162), (307, 159, 317, 159, 325, 162), weight=2.9),
    ]
    for dx in (0, 55):
        points = [(263 + dx, 155), (270 + dx, 150, 287 + dx, 151, 303 + dx, 153),
                  (310 + dx, 160, 305 + dx, 176, 294 + dx, 184),
                  (280 + dx, 191, 268 + dx, 182, 265 + dx, 170),
                  (263 + dx, 164, 261 + dx, 159, 263 + dx, 155)]
        shapes.append(curve("#1c263b", *points))
        shapes.append(curve("#31718a", (268 + dx, 159), (279 + dx, 154, 294 + dx, 155, 302 + dx, 158),
                            (306 + dx, 163, 302 + dx, 173, 296 + dx, 175),
                            (282 + dx, 167, 280 + dx, 176, 271 + dx, 171), (268 + dx, 159)))
        shapes.append(curve("#a2fff1", (270 + dx, 159), (292 + dx, 157), (278 + dx, 165), (271 + dx, 167)))
        shapes.append(curve(GOLD, *points, weight=2.4))
    return shapes


def energy_art():
    waves, sparks = [], []
    rng = random.Random(82)
    cx, cy = BRIDGE
    for start, stop in ((-155, -103), (-77, -14), (2, 33), (50, 91), (108, 165)):
        points = [
            (cx + 158 * cos(radians(degree)), cy + 141 * sin(radians(degree)))
            for degree in range(start, stop, 3)
        ]
        waves.extend([
            curve("#7a9dff70", *points, weight=8),
            curve("#81f4db", *points, weight=2.3),
        ])
    for index, bearing in enumerate((-168, -146, -113, -72, -50, -24, 4, 31, 61, 102, 138, 162)):
        angle = radians(bearing)
        reach = rng.randint(167, 230)
        start = rng.randint(66, 106)
        points = []
        for step, fraction in enumerate((0, 0.2, 0.36, 0.64, 0.76, 1)):
            distance = start + (reach - start) * fraction
            tangent = (0, 9, -10, 8, -5, 0)[step]
            points.append((
                cx + cos(angle) * distance - sin(angle) * tangent,
                cy + sin(angle) * distance + cos(angle) * tangent,
            ))
        color = AQUA if index % 3 else "#ff86d7"
        sparks.extend([
            curve("#a17cff55", *points, weight=9),
            curve(color, *points, weight=3.1),
            curve("#fff4ff", *points[1:4], weight=1.25),
        ])
        x, y = points[-1]
        sparks.append(glint(x, y, rng.randint(4, 9), color))
    return waves, sparks


def effect_age(time):
    age = min((time - hit for hit in HITS if time >= hit), default=1)
    return min(age, 0.60)


def energy_layer(name, art, speed, decay, strength, initial_scale=0.58):
    def motion(time):
        age = effect_age(time)
        event = sum(time >= hit for hit in HITS)
        return follow(time, BRIDGE, event * 29 + age * 22)

    def opacity(time):
        return strength * (1 - ease(effect_age(time), 0, decay))

    result = layer(name, art, BRIDGE, motion, opacity)
    result["scale"] = track([
        initial_scale + speed * effect_age(index / FPS) for index in range(DURATION * FPS + 1)
    ])
    return result


def build_scene():
    fret, picking = hands_art()
    waves, sparks = energy_art()
    glow = [
        ellipse("#8a76f240", (280, 333, 344, 397)),
        ellipse("#76eff255", (293, 346, 331, 384)),
        glint(*BRIDGE, 28, AQUA),
        glint(*BRIDGE, 15, "#f2fffa"),
    ]
    layers = [
        layer("Palco e amplificadores", stage_art(), (320, 350)),
        energy_layer("Onda de choque", waves, 1.45, 0.52, 0.92),
        energy_layer("Raios e faíscas", sparks, 1.25, 0.45, 1, initial_scale=0.84),
        layer("Calça e botas", boots_art(), (320, 500)),
        layer("Cabeleira em movimento", rear_hair_art(), HEAD_PIVOT, hair_motion),
        layer("Jaqueta, colar e alça", torso_art(), BODY_PIVOT, body),
        layer("Guitarra elétrica", guitar_art(), BODY_PIVOT, body),
        layer("Mão no braço da guitarra", fret, BODY_PIVOT, body),
        layer("Palhetada", picking, ELBOW, pick_hand),
        layer("Rosto e óculos aviador", head_art(), HEAD_PIVOT, head),
        energy_layer("Impacto nas cordas", glow, 2.0, 0.20, 0.86),
    ]
    return {
        "width": WIDTH, "height": HEIGHT, "fps": FPS, "duration": DURATION,
        "background": "#14142a", "layers": layers,
    }


def write_riff(path, chords=CHORDS):
    """Sintetize power chords com harmônicos amortecidos e saturação."""
    rate = 48000
    samples = array("f", [0]) * (DURATION * rate)
    for index, (frame, midi_note) in enumerate(chords):
        offset = frame * rate // FPS
        next_frame = chords[index + 1][0] if index + 1 < len(chords) else DURATION * FPS
        length = (next_frame - frame) * rate // FPS
        root = 440 * 2 ** ((midi_note - 69) / 12)
        phases = [(tau * root * interval / rate, gain)
                  for interval, gain in ((1, 1), (2 ** (7 / 12), 0.71), (2, 0.42))]
        for sample in range(length):
            time = sample / rate
            fade = min(1, sample / (0.004 * rate), (length - 1 - sample) / (0.035 * rate))
            partials = 0.0
            for rate_per_sample, gain in phases:
                phase = sample * rate_per_sample
                partials += gain * (
                    sin(phase) + 0.40 * exp(-6 * time) * sin(2 * phase + 0.4)
                    + 0.21 * exp(-11 * time) * sin(3 * phase + 0.7)
                    + 0.13 * exp(-18 * time) * sin(5 * phase)
                )
            pitch = partials * (0.82 + 0.28 * exp(-27 * time))
            samples[offset + sample] = 0.47 * fade * exp(-3.25 * time) * tanh(2.05 * pitch)

    with wave.open(str(path), "wb") as riff:
        riff.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        riff.writeframes(pack(f"<{len(samples)}h", *(round(sample * 32767) for sample in samples)))


def main():
    from engine25d import AssetLibrary
    from engine25d.library import ensure_editable

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", type=Path, default=Path("out/rockeiro-sticker.json"))
    output = parser.parse_args().output
    if output.suffix.lower() != ".json":
        parser.error("A saída da cena deve ter a extensão .json.")
    ensure_editable(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    scene = build_scene()
    output.write_text(json.dumps(scene, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    audio = output.with_suffix(".wav")
    write_riff(audio)
    library = AssetLibrary()
    character = library.save_scene_data(output.stem, {**scene, "layers": scene["layers"][1:]},
                                        source=output, kind="character")
    saved = library.save_scene_data(output.stem, scene, source=output, soundtrack=audio)
    print(output, audio, character.descriptor, saved.descriptor, sep="\n")


if __name__ == "__main__":
    main()
