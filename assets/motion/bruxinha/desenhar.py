"""Regenera as peças e rigs da bruxinha (Python com Pillow e rsvg-convert)."""

import io
import json
import subprocess
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).parent
INK = "#272234"
RES = 3
VIEWS = ("frente", "tres-quartos", "perfil", "costas")
HATS = ("ameixa", "azul")
SCARVES = ("terracota", "musgo")
BOTTLES = ("turquesa", "violeta")
EXPRESSIONS = ("neutro", "feliz", "surpresa")


def path(d, fill, stroke=INK, width=3):
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>'


def oval(x, y, rx, ry, fill, stroke=INK, width=3):
    return f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>'


def detail(d, color, width=1.5):
    return path(d, "none", color, width)


def sprite(name, pivot, art):
    x, y = (round(coord * RES) for coord in pivot)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{440 * RES}" height="{640 * RES}" '
           f'viewBox="0 0 440 640" stroke-linecap="round" stroke-linejoin="round">{art}</svg>')
    png = subprocess.run(["rsvg-convert"], input=svg.encode(), capture_output=True, check=True).stdout
    with Image.open(io.BytesIO(png)) as image:
        left, top, right, bottom = image.getchannel("A").getbbox()
        dx, dy = max(x - left, right - x) + 2, max(y - top, bottom - y) + 2
        image.crop((x - dx, y - dy, x + dx, y + dy)).save(ROOT / name, optimize=True)


def bottle(x, y, color, small=False):
    body = (
        path("M -5 -14 L -5 -23 L 5 -23 L 5 -14 C 13 -12 18 -5 17 4 C 16 15 6 20 -4 18 "
             "C -15 16 -19 7 -16 -2 C -14 -9 -10 -12 -5 -14Z", "#e0d4ba")
        + path("M -14 -3 Q -7 -9 2 -5 Q 8 -2 15 -7 C 22 13 5 23 -8 16 Q -21 11 -14 -3Z", color)
        + path("M -15 7 Q -4 17 13 9 Q 8 19 -4 17 Q -12 16 -15 7Z", "#27223455", "none")
        + path("M -7 -26 L 7 -26 L 6 -21 L -6 -21Z", "#aa7957")
        + oval(-8, -1, 3.2, 4.5, "#fff5e6", "none")
        + oval(8, 11, 1.8, 1.9, "#fff5e6", "none")
    )
    return f'<g transform="translate({x} {y}) scale({0.73 if small else 1})">{body}</g>'


def sleeve(x, y, cuff=False):
    art = (
        path("M -12 -9 Q 9 -15 15 0 L 16 31 Q 12 41 -8 40 L -16 17 Q -22 0 -12 -9Z", "#dfc6a9")
        + path("M 9 -7 Q 14 5 12 30 L 5 37 L 15 35 L 17 11 Q 17 -4 9 -7Z", "#ac8d7d", "none")
        + detail("M -9 4 Q -11 17 -5 27 M 0 25 Q 4 28 5 34", "#9e7e71")
    )
    if cuff:
        art += (path("M -10 34 Q 1 38 15 32 L 16 40 Q 5 46 -9 43Z", "#f5dfba")
                + path("M -7 42 Q 3 37 13 42 C 23 55 8 63 -2 59 Q -10 55 -7 42Z", "#382d43"))
    return f'<g transform="translate({x} {y})">{art}</g>'


def boot(x, y, direction):
    return (f'<g transform="translate({x} {y}) scale({direction} 1)">'
            + path("M -6 -7 L 7 -6 L 6 43 L -7 43Z", "#353045")
            + path("M -11 32 Q 0 28 12 34 L 10 55 Q 10 59 19 60 Q 25 63 23 72 "
                   "Q 11 80 -8 74 Q -16 70 -13 59Z", "#534350")
            + path("M -10 67 Q 6 73 23 67 L 22 73 Q 8 79 -9 74Z", "#31283a", "none")
            + detail("M -9 39 Q 1 41 10 38 M -7 45 L -9 57", "#93808a", 2) + "</g>")


def build(view):
    front = view == "frente"
    back, side = view == "costas", view == "perfil"
    center = 214 if side else 206
    head = (center, 252)
    body = (center, 360)
    layers = []

    def part(ident, pivot, art=None, *, parent=None, file=None, **fields):
        filename = file or f"{view}-{ident}.png"
        if art is not None:
            sprite(filename, pivot, art)
        origin = positions[parent] if parent else (206, 540)
        positions[ident] = pivot
        layers.append({"id": ident, "type": "image" if art is not None or file else "group",
                       **({"src": filename} if art is not None or file else {}),
                       **({"parent": parent} if parent else {}),
                       "x": (pivot[0] - origin[0]) * RES, "y": (pivot[1] - origin[1]) * RES, **fields})

    positions = {}
    far = (center + (-33 if side else -48 if front else 49), 300)
    near = (center + (-42 if not back else -47), 297)
    part("braco-distante", far, sleeve(*far, True), rotation=17 if back or front else -12)
    for name, dx, direction in (("perna-distante", 14 if side else 24, 1),
                                ("perna-proxima", -7 if side else -21, -1 if back or front else 1)):
        leg = (center + dx, 462)
        part(name, leg, boot(*leg, direction))
    part("corpo", body)
    shift = center - 206
    outfit = (
        path("M 168 278 Q 207 264 244 281 L 249 344 Q 251 390 281 452 "
             "Q 280 463 263 470 Q 246 481 227 475 Q 211 484 196 477 "
             "Q 178 480 166 471 Q 149 472 134 460 Q 153 422 160 357Z", "#34415e")
        + path("M 142 450 Q 153 462 163 456 Q 172 470 186 464 Q 197 474 210 466 "
               "Q 223 474 237 463 Q 251 470 264 455 L 278 454 L 279 467 "
               "Q 270 472 265 469 Q 256 479 247 475 Q 236 487 225 480 "
               "Q 214 491 202 482 Q 192 488 183 479 Q 168 483 163 473 Q 145 478 137 464Z", "#f0d8b7")
        + path("M 178 363 Q 174 407 151 451 Q 165 457 173 450 Q 186 404 191 369Z", "#566687", "none")
        + path("M 223 371 Q 228 418 248 460 Q 260 458 268 449 Q 244 412 238 370Z", "#252f4a", "none")
        + detail("M 194 381 Q 194 421 185 453 M 217 402 Q 221 430 230 453 M 163 429 L 158 438", "#8390a6", 1.8)
        + path("M 167 298 Q 208 307 241 295 L 246 341 Q 217 356 163 345Z", "#4e607e")
        + detail("M 183 310 L 180 339 M 187 342 Q 216 345 237 335", "#8696a9")
        + path("M 163 346 Q 209 356 247 338 L 252 350 Q 219 369 160 358Z", "#966952")
        + detail("M 167 350 Q 210 360 246 343", "#e0ac79")
        + path("M 202 350 L 219 350 L 219 363 L 202 363Z", "#d4a16b")
        + path("M 207 354 L 215 354 L 215 359 L 207 359Z", "#4a3543", "none")
    )
    transform = f'translate({shift} 0)'
    if side:
        transform += " translate(206 0) scale(.76 1) translate(-206 0)"
    part("vestido", body, f'<g transform="{transform}">{outfit}</g>', parent="corpo")
    for name, x, y, color in (("frasco-cinto-e", center - (32 if side else 49), 376, "#ab6cab"),
                              ("frasco-cinto-d", center + (43 if side else 54), 369, "#54b5a9")):
        part(name, (x, y - 17), bottle(x, y, color, small=True), parent="corpo")
    part("cabeca", head)
    hair = (
        path("M 148 190 Q 161 157 205 159 Q 252 156 270 201 Q 272 221 262 235 "
             "Q 270 249 279 250 Q 267 262 250 252 L 254 267 L 232 258 L 223 272 "
             "L 207 258 L 194 272 L 181 255 L 168 264 L 167 248 L 150 256 L 156 236 "
             "Q 142 229 148 190Z", "#5b756b")
        + path("M 150 205 Q 175 212 182 236 L 170 255 L 163 237 Q 151 232 150 205Z", "#3b564f", "none")
        + path("M 219 189 Q 248 198 254 229 L 245 254 L 228 237 Q 236 221 219 189Z", "#3c544d", "none")
        + detail("M 158 205 Q 167 217 165 235 M 177 199 Q 192 214 186 244 L 179 254 "
                 "M 202 203 Q 216 227 208 251 M 228 197 Q 247 213 245 236 "
                 "M 260 217 Q 255 235 267 247", "#293f3a", 2)
        + detail("M 170 194 Q 180 203 183 213 M 192 200 Q 202 214 202 226 M 232 205 L 240 220",
                 "#91a68c", 2)
    )
    part("cabelo", head, hair if back or front else f'<g transform="translate({-7 if side else -12} 0)">{hair}</g>',
         parent="cabeca")
    if not back:
        face = (
            path("M 180 193 Q 210 174 243 190 L 256 217 L 270 229 Q 272 236 258 238 "
                 "Q 250 259 229 261 Q 198 260 184 236Z", "#f5c9a5")
            + path("M 192 214 Q 202 240 221 250 Q 238 255 255 244 Q 247 263 226 260 "
                   "Q 197 255 187 239Z", "#d98b78", "none")
            + oval(245, 237, 7, 3.8, "#e99988", "none")
            + path("M 156 197 Q 177 168 209 181 Q 250 175 255 201 "
                   "L 244 215 L 239 202 L 221 219 L 217 207 L 202 222 L 201 209 "
                   "Q 198 231 186 248 Q 185 233 177 224 L 169 240Z", "#597467")
            + detail("M 171 201 Q 183 194 199 195 M 208 190 Q 224 185 240 193", "#93a88c", 2)
            + path("M 171 212 Q 152 202 143 192 Q 143 214 160 231 Q 170 236 175 227Z", "#ecab99")
            + detail("M 150 205 Q 161 215 166 223", "#a96168", 2)
        )
        if front:
            face = (
                path("M 160 212 Q 148 209 138 196 Q 140 219 154 230 L 166 229Z", "#ecab99")
                + path("M 252 212 Q 263 207 274 194 Q 271 218 257 230 L 246 229Z", "#ecab99")
                + detail("M 146 208 L 155 221 M 266 207 L 258 221", "#a96168", 2)
                + path("M 162 200 Q 179 176 206 184 Q 235 178 251 200 L 251 226 "
                       "Q 249 256 207 265 Q 168 258 162 228Z", "#f5c9a5")
                + path("M 164 227 Q 173 250 206 257 Q 230 255 247 239 Q 242 257 207 264 "
                       "Q 174 260 164 237Z", "#d98b78", "none")
                + oval(175, 236, 7, 3.8, "#e99988", "none")
                + oval(237, 236, 7, 3.8, "#e99988", "none")
                + detail("M 207 223 Q 201 231 208 232", "#ae6c69", 1.8)
                + path("M 154 193 Q 182 166 210 177 Q 246 167 258 197 L 247 223 "
                       "L 234 199 Q 231 210 215 216 L 219 201 Q 204 207 188 217 L 192 202 "
                       "Q 177 206 166 224 L 162 210 L 156 224Z", "#597467")
                + detail("M 169 198 Q 183 188 201 187 M 211 193 Q 227 185 242 191", "#93a88c", 2)
            )
        elif not side:
            face = face.replace("L 256 217 L 270 229 Q 272 236 258 238",
                                "Q 258 211 254 218 L 261 228 Q 262 232 255 234")
        off = 3 if side else 0
        eye_positions = (185, 227) if front else (246,) if side else (217, 246)
        mouth_offset = -33 if front else 0

        def mouth_at_center(art):
            return f'<g transform="translate({mouth_offset} 0)">{art}</g>'

        part("rosto", head, f'<g transform="translate({off} 0)">{face}</g>', parent="cabeca")
        for mood in EXPRESSIONS:
            eyes = ""
            for x in eye_positions:
                if mood == "feliz":
                    eyes += detail(f"M {x-4} 224 Q {x} 216 {x+4} 222", INK, 2.5)
                else:
                    eyes += oval(x, 223, 3.8, 6.4 if mood == "surpresa" else 4.8, INK, "none")
                    eyes += oval(x-1, 221, 1.1, 1.5, "#fff4d9", "none")
                eyes += detail(f"M {x-5} {213 if mood == 'surpresa' else 215} q 5 -3 9 -1", INK)
            mouth = {"neutro": detail("M 234 242 q 5 3 10 0", "#743e4a", 2),
                     "feliz": path("M 230 240 Q 239 245 249 239 Q 244 254 235 248Z", "#803e51", INK, 1.5),
                     "surpresa": oval(240, 243, 4.5, 5, "#803e51", INK, 1.5)}[mood]
            filename = f"{view}-expressao-{mood}.png"
            sprite(filename, head, f'<g transform="translate({off} 0)">{eyes}{mouth_at_center(mouth)}</g>')
            part(f"expressao-{mood}", head, parent="cabeca", file=filename, opacity=int(mood == "neutro"))

        eyes_closed = "".join(detail(f"M {x-4} 223 q 4 4 8 0", INK, 2.5)
                              for x in eye_positions)
        blink = eyes_closed + mouth_at_center(detail("M 234 242 q 5 3 10 0", "#743e4a", 2))
        talk_eyes = "".join(oval(x, 223, 3.8, 4.8, INK, "none")
                            for x in eye_positions)
        speech = talk_eyes + mouth_at_center(oval(239, 242, 5, 3.8, "#803e51", INK, 1.5))
        for ident, drawing in (("piscar", blink), ("fala", speech)):
            part(ident, head, f'<g transform="translate({off} 0)">{drawing}</g>',
                 parent="cabeca", opacity=0)

    for name, main, shadow, shine in (("ameixa", "#574567", "#342a49", "#8f7296"),
                                     ("azul", "#385571", "#242f50", "#7299a8")):
        tip = 247 if side else (195 if back else 221)
        hat = (
            path("M 82 193 C 111 175 147 166 192 166 C 238 160 281 165 318 182 "
                 "Q 348 196 320 201 Q 284 206 244 199 Q 169 199 115 212 Q 78 220 76 208 Q 74 201 82 193Z", shadow)
            + path(f"M 156 175 C 173 145 176 121 181 96 Q {tip-8} 50 {tip} 39 "
                   f"C {tip+12} 43 {tip-2} 91 229 113 Q 246 139 261 170 Q 219 190 156 175Z", main)
            + path(f"M {tip} 44 Q {tip-4} 102 226 129 Q 243 153 254 171 L 232 176 "
                   f"Q 224 140 204 121 Q 201 93 {tip} 44Z", shadow, "none")
            + path("M 147 161 Q 158 145 158 124 Q 169 128 177 155 L 169 169Z", "#745976")
            + path("M 248 160 Q 262 133 276 128 Q 278 153 267 171Z", "#745976")
            + detail("M 158 142 L 163 156 M 269 140 L 264 154", "#d59496", 2)
            + path("M 160 162 Q 209 171 252 155 L 260 171 Q 212 188 154 178Z", shine)
            + detail("M 164 169 Q 208 178 251 163", "#d2a5b0", 2)
            + path("M 81 195 Q 127 174 166 177 Q 207 185 258 169 Q 300 171 325 186 "
                   "Q 339 193 325 195 Q 271 189 235 192 Q 178 192 113 206 Q 79 214 78 206Z", main)
            + detail("M 100 196 Q 120 186 140 184 M 175 188 L 163 197 M 240 183 Q 257 182 277 183", shine, 2)
        )
        if side:
            hat = f'<g transform="translate(28 0) scale(.89 1)">{hat}</g>'
        sprite(f"{view}-chapeu-{name}.png", head, hat)
    part("chapeu", head, file=f"{view}-chapeu-ameixa.png", parent="cabeca")

    scarf = (center, 288 if not back else 275)
    for name, color, dark, light in (("terracota", "#a96359", "#784851", "#d08972"),
                                      ("musgo", "#748265", "#495748", "#a2a680")):
        scarf_art = (
            path("M 155 253 Q 184 236 232 243 Q 255 244 264 256 Q 273 265 264 276 "
                 "Q 266 291 258 296 Q 262 305 266 320 Q 240 323 217 298 "
                 "Q 181 305 154 290 Q 144 284 150 274 Q 140 265 155 253Z", color)
            + path("M 153 273 Q 185 285 231 272 Q 251 267 265 269 L 261 280 "
                   "Q 238 285 212 295 Q 169 299 152 286Z", dark, "none")
            + detail("M 154 272 Q 186 285 226 272 Q 246 265 264 269 M 214 298 Q 245 286 258 293", INK, 2.5)
            + detail("M 160 259 Q 185 251 211 253 M 157 283 Q 175 292 196 290 M 242 298 L 253 307", light, 2)
        )
        if not back:
            scarf_art = f'<g transform="translate(0 13)">{scarf_art}</g>'
        if side:
            scarf_art = f'<g transform="translate(46 0) scale(.84 1)">{scarf_art}</g>'
        sprite(f"{view}-cachecol-{name}.png", scarf, scarf_art)
    part("cachecol", scarf, file=f"{view}-cachecol-terracota.png", parent="corpo")

    if not back:
        near = (center + (4 if side else 37), 299)
    elbow = (near[0], near[1] + 34)
    palm = (elbow[0], elbow[1] + 48)
    part("braco", near, sleeve(*near), rotation=(39 if back else -43), parent="corpo")
    part("antebraco", elbow, sleeve(*elbow, True), rotation=(32 if back else -34), parent="braco")
    for name, color in (("turquesa", "#53c1bf"), ("violeta", "#b276b9")):
        sprite(f"{view}-pocao-{name}.png", palm, bottle(palm[0], palm[1] + 8, color))
    part("pocao", palm, file=f"{view}-pocao-turquesa.png", parent="antebraco", rotation=(-71 if back else 77))
    part("mao", palm, oval(palm[0] - 5, palm[1] - 2, 8, 8, "#392d45"), parent="antebraco",
         anchors={"frasco": {"x": 3 * RES, "y": 5 * RES}})

    def channel(*values, prop="rotation"):
        return {prop: {"mode": "add", "keys": [
            {"time": t, "value": value, "ease": "ease-in-out"} for t, value in values]}}

    direction = 1 if back else -1
    clips = {
        "parada": {"duration": 2, "tracks": {
            "corpo": channel((0, 0), (1, -5 * RES), (2, 0), prop="y"),
            "cabeca": channel((0, 0), (1, 1.8), (2, 0)),
            "frasco-cinto-e": channel((0, 0), (0.85, -5), (2, 0)),
        }},
        "levantar-frasco": {"duration": 2.4, "tracks": {
            "braco": channel((0, 0), (0.65, 31 * direction), (1.5, 28 * direction), (2.4, 0)),
            "antebraco": channel((0, 0), (0.65, 23 * direction), (1.5, 20 * direction), (2.4, 0)),
            "pocao": channel((0, 0), (0.65, -54 * direction), (1.5, -48 * direction), (2.4, 0)),
            "cabeca": channel((0, 0), (0.7, -5 * direction), (1.05, 3 * direction), (2.4, 0)),
            "cachecol": channel((0, 0), (0.7, -4 * direction), (1.1, 2 * direction), (2.4, 0)),
            "frasco-cinto-d": channel((0, 0), (0.7, -7), (1.15, 5), (2.4, 0)),
        }},
        "caminhar": {"duration": 0.9, "tracks": {
            "perna-proxima": channel((0, 0), (0.225, -24), (0.675, 24), (0.9, 0)),
            "perna-distante": channel((0, 0), (0.225, 24), (0.675, -24), (0.9, 0)),
            "corpo": channel((0, 0), (0.225, -5 * RES), (0.45, 0), (0.675, -5 * RES), (0.9, 0), prop="y"),
            "braco-distante": channel((0, 0), (0.225, 18), (0.675, -18), (0.9, 0)),
            "braco": channel((0, 0), (0.225, -8), (0.675, 8), (0.9, 0)),
            "frasco-cinto-e": channel((0, 0), (0.225, -11), (0.675, 11), (0.9, 0)),
        }},
    }
    if not back:
        def overlay(ident, duration, keys):
            points = [{"time": t, "value": v} for t, v in keys]
            tracks = {ident: {"opacity": {"mode": "set", "keys": points}}}
            for mood in EXPRESSIONS:
                tracks[f"expressao-{mood}"] = {"opacity": {"mode": "multiply", "keys": [
                    {"time": t, "value": 1 - v} for t, v in keys]}}
            clips["piscar" if ident == "piscar" else "falar"] = {"duration": duration, "tracks": tracks}

        overlay("piscar", 1, [(0, 0), (0.35, 0), (0.4, 1), (0.48, 0), (1, 0)])
        overlay("fala", 1.2, [(0, 0), (0.1, 1), (0.24, 0), (0.34, 1), (0.45, 0), (0.58, 1),
                             (0.72, 0), (0.84, 1), (0.96, 0), (1.2, 0)])
        clips["falar"]["tracks"]["cabeca"] = channel((0, 0), (0.35, -2), (0.8, 2), (1.2, 0))
    (ROOT / f"{view}.json").write_text(json.dumps({"layers": layers, "clips": clips}, indent=2) + "\n")


if __name__ == "__main__":
    for orientation in VIEWS:
        build(orientation)
