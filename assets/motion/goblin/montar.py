"""Monta a arte e a cena do goblin. Requer Pillow e rsvg-convert."""
import json
import math
import random
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parent
art = runpy.run_path(str(ROOT.parent / "bruxinha" / "desenhar.py"))
path, oval, detail, sprite = (art[key] for key in ("path", "oval", "detail", "sprite"))
sprite.__globals__["ROOT"] = ROOT
layers = []


def piece(name, pivot, drawing, *, parent=None, **props):
    x, y = pivot
    origin = (195, 500) if parent is None else {"tronco": (195, 345), "cabeca": (202, 302), "braco": (162, 329)}[parent]
    sprite(f"{name}.png", pivot, drawing)
    layers.append({"id": name, "type": "image", "src": f"{name}.png",
                   "x": 3 * (x - origin[0]), "y": 3 * (y - origin[1]),
                   **({"parent": parent} if parent else {}), **props})


def leg(x, color):
    return (f'<g transform="translate({x} 402)">'
            + path("M -28 -21 Q -2 -32 19 -15 L 10 35 L 18 64 Q 53 70 49 89 "
                   "Q 38 103 -3 96 Q -22 93 -20 68 L -36 35Z", color)
            + path("M -29 14 L 12 9 L 9 33 L -31 40Z", "#39323a")
            + path("M -18 70 Q -1 77 20 68 L 32 73 L 23 85 L -19 87Z", "#654339")
            + detail("M 30 80 l 2 9 M 39 80 l 3 7 M -15 76 l 30 -1", "#b39472", 2) + "</g>")


piece("perna-fundo", (228, 402), leg(228, "#445447"))
piece("perna-frente", (173, 402), leg(173, "#78946a"))
body = (
    path("M 146 278 Q 175 257 219 271 Q 248 290 255 324 Q 242 344 237 376 "
         "L 256 419 L 222 412 L 210 429 L 168 418 L 133 428 Q 115 384 121 344 Q 124 300 146 278Z", "#785343")
    + path("M 134 299 Q 151 277 176 278 Q 148 313 154 359 L 142 406 L 129 412 "
           "Q 114 361 134 299Z", "#b17a55", "none")
    + path("M 176 276 L 223 275 L 237 295 L 216 329 L 196 308 L 176 317Z", "#b29160")
    + path("M 216 326 Q 220 346 235 369 L 242 402 L 218 420 L 205 402 Q 219 362 201 325Z", "#543944", "none")
    + path("M 123 374 Q 178 393 238 366 L 244 382 Q 183 408 126 393Z", "#44343b")
    + path("M 183 382 L 207 378 L 210 396 L 185 400Z", "#c6a875")
    + path("M 191 387 L 201 385 L 202 391 L 192 393Z", "#604444", "none")
    + path("M 145 390 L 169 391 L 174 406 Q 166 422 151 416 L 142 405Z", "#9e6a50")
    + detail("M 144 313 l 13 -8 M 141 323 l 14 -7 M 141 333 l 12 -7 M 217 349 l 14 -5 "
             "M 219 356 l 13 -5 M 153 403 l 9 1", "#d4a574", 2.3)
)
piece("tronco", (195, 345), body)
arm = (
    path("M 160 317 Q 183 313 190 337 Q 191 360 189 371 Q 212 383 242 382 "
         "Q 260 379 269 387 L 272 398 L 264 402 L 255 395 Q 259 411 246 411 "
         "L 227 407 Q 194 410 166 394 Q 145 383 146 361 Q 144 336 160 317Z", "#839969")
    + path("M 150 349 Q 159 375 178 387 Q 199 397 240 391 L 246 405 "
           "Q 200 411 170 396 Q 147 384 150 349Z", "#536c57", "none")
    + path("M 153 330 Q 172 312 187 326 L 195 347 L 182 345 L 176 354 L 151 346Z", "#9c674b")
    + path("M 218 380 L 233 381 L 235 407 L 220 406Z", "#d1ad7a")
    + detail("M 222 384 l 7 3 M 223 393 l 8 3 M 248 390 l 10 4 M 246 396 l 7 4", "#5e564c", 2)
)
piece("braco", (162, 329), arm, parent="tronco")
held = (
    path("M 245 390 Q 233 385 232 373 L 240 362 Q 250 354 263 359 "
         "L 277 368 L 278 381 L 263 391Z", "#80544a")
    + path("M 237 372 L 243 362 Q 254 358 263 362 L 269 370 L 253 367Z", "#ae7b5f", "none")
    + path("M 263 361 L 273 351 L 274 346 Q 282 340 286 346 L 285 353 "
           "L 290 355 Q 289 361 281 360 L 270 372Z", "#c3b488")
    + path("M 239 389 Q 241 383 247 383 L 252 388 L 250 395Z", "#839969")
)
piece("alimento", (253, 390), held, parent="braco", opacity=0)
head = (
    path("M 166 217 Q 154 189 91 161 Q 101 201 121 239 Q 139 272 174 259Z", "#849e6d")
    + path("M 105 177 Q 152 205 157 235 Q 139 236 111 188Z", "#af7f79")
    + path("M 227 212 Q 251 180 303 167 Q 292 207 267 238 L 245 245Z", "#607a56")
    + detail("M 295 178 Q 267 195 258 221", "#a67c72", 3)
    + path("M 151 211 Q 161 169 206 176 Q 246 179 258 220 L 261 231 "
           "Q 274 237 291 256 Q 302 267 282 272 L 264 274 "
           "Q 266 298 240 312 Q 207 330 170 308 Q 147 293 145 265Z", "#95aa74")
    + path("M 148 235 Q 165 272 190 281 Q 206 302 247 290 L 261 282 "
           "Q 252 314 214 319 Q 161 322 148 279Z", "#5c7959", "none")
    + path("M 150 218 Q 147 188 166 176 L 162 165 L 184 169 L 194 154 "
           "L 209 167 L 228 159 L 232 172 Q 249 173 252 194 L 234 183 "
           "L 219 190 L 209 180 L 184 196 L 172 190 L 163 214Z", "#37493e")
    + path("M 193 223 Q 209 213 224 222 Q 215 239 199 237Z", "#e6ca75")
    + path("M 240 222 Q 250 217 256 222 Q 251 233 243 234Z", "#e6ca75")
    + oval(216, 228, 4.6, 6, "#272234", "none")
    + oval(251, 225, 3, 4.5, "#272234", "none")
    + detail("M 189 216 Q 204 207 221 214 M 239 214 l 13 -3", "#38483e", 5)
    + detail("M 261 247 Q 275 247 284 256 M 277 265 l 4 -1", "#54664d", 3)
    + path("M 208 279 Q 237 287 260 277 Q 252 293 229 294 Q 217 293 208 279Z", "#3b3038")
    + path("M 221 287 L 218 271 Q 229 274 230 289Z", "#eed7a9")
    + path("M 243 288 Q 244 278 251 274 L 252 285Z", "#eed7a9")
    + detail("M 162 241 l 10 4 M 166 250 l 8 3 M 191 264 l 4 1 m 5 0 l 4 1 m -13 6 l 4 1", "#617a52", 3)
    + oval(133, 226, 8, 12, "none", "#c99e63", 3)
)
piece("cabeca", (202, 302), head, parent="tronco")


def keys(*values, ease="ease-in-out"):
    return [{"time": t, "value": value, "ease": ease} for t, value in values]


def track(prop, *values):
    return {prop: {"mode": "add", "keys": keys(*values)}}


rig = {"layers": layers, "clips": {
    "passo": {"duration": .86, "tracks": {
        "perna-frente": track("rotation", (0, 0), (.22, -21), (.65, 21), (.86, 0)),
        "perna-fundo": track("rotation", (0, 0), (.22, 21), (.65, -21), (.86, 0)),
        "tronco": track("y", (0, 0), (.22, -17), (.43, 0), (.65, -17), (.86, 0)),
        "braco": track("rotation", (0, 0), (.22, 9), (.65, -9), (.86, 0))}},
    "farejar": {"duration": 1.3, "tracks": {
        "cabeca": track("rotation", (0, 0), (.32, -14), (.53, -8), (.73, -15), (.97, -5), (1.3, 0)),
        "tronco": track("rotation", (0, 0), (.35, -5), (.78, -4), (1.3, 0))}},
    "pegar": {"duration": 2.15, "tracks": {
        "tronco": {**track("rotation", (0, 0), (.65, 24), (1.13, 23), (1.76, -3), (2.15, 0)),
                   **track("y", (0, 0), (.65, 56), (1.13, 48), (1.76, 0), (2.15, 0))},
        "braco": track("rotation", (0, 0), (.53, 1), (.89, -8), (1.56, -42), (2.15, -33)),
        "cabeca": track("rotation", (0, 0), (.67, 14), (1.06, 13), (1.57, 3), (2.15, 0))}}
}}
(ROOT / "rig.json").write_text(json.dumps(rig, indent=2) + "\n")

rng = random.Random(18)


def poly(points, fill):
    return {"type": "polygon", "points": points, "fill": fill}


def ellipse(box, fill):
    return {"type": "ellipse", "box": box, "fill": fill}


def line(points, fill, weight):
    return {"type": "line", "points": points, "fill": fill, "weight": weight}


def plane(name, shapes, z, **props):
    return {"id": name, "type": "shapes", "width": 1040, "height": 740, "z": z,
            "shapes": shapes, **props}


def rock_wall(top, color, highlight):
    edge = [[i, top + rng.randint(-48, 48)] for i in range(0, 1041, 80)]
    edges = [poly([[0, 0], [1040, 0], *reversed(edge)], color)]
    for x, y in edge[1:-1]:
        w, d = rng.randint(13, 43), rng.randint(30, 164)
        edges.extend([poly([[x-w, y-23],[x+w,y-4],[x+4,y+d],[x-7,y+d//2]], color),
                      poly([[x,y-10],[x+15,y+5],[x+4,y+d]], highlight)])
    return edges


def fungi(x, y, size):
    result = []
    for dx, height, w in ((0, size, size*.46), (size*.55, size*.72, size*.35),
                          (-size*.48, size*.55, size*.23)):
        a, b = round(x+dx), round(y-height)
        for radius in (w*3, w*2, w*1.4):
            result.append(ellipse([a-radius,b-radius,a+radius,b+radius], "#58dcad12"))
        result.extend([line([[a,b],[a-3,y]], "#688b77", 5),
                       ellipse([a-w,b-w*.38,a+w,b+w*.22], "#3b8b7a"),
                       ellipse([a-w*.92,b-w*.50,a+w*.78,b+w*.08], "#77c7a1"),
                       ellipse([a-w*.38,b-w*.4,a+w*.2,b-w*.22], "#b1e3b0")])
    return result


far = [ellipse([-55,53,1088,917], "#34434a"), ellipse([175,119,863,825], "#465655"),
       poly([[198,622],[305,284],[474,151],[674,172],[791,306],[830,637]], "#24343c")]
far += rock_wall(149, "#202933", "#303745")
floor = [poly([[0,505],[191,473],[434,490],[655,456],[905,486],[1040,449],
               [1040,740],[0,740]], "#514c45"),
         poly([[0,595],[242,523],[540,517],[715,479],[1040,482],[1040,740],[0,740]], "#676251")]
for _ in range(105):
    x, y = rng.randrange(0,1040), rng.randrange(504,740)
    r = rng.randrange(3,25)
    floor.append(poly([[x,y],[x+r,y-4],[x+r+8,y+2],[x+2,y+4]],
                      rng.choice(["#575449","#736c57","#4a4943","#7e765c"])))
food = [
    ellipse([763,568,951,605], "#28282d99"),
    poly([[793,582],[804,554],[841,540],[875,549],[906,578],[884,591],[842,595]], "#594240"),
    poly([[803,568],[824,549],[844,545],[873,560],[884,577],[850,584],[825,580]], "#80544a"),
    line([[863,564],[881,550],[904,545]], "#b4a17d", 8),
    ellipse([899,538,916,552], "#c3b488"),
    ellipse([903,546,916,556], "#b4a17d"),
    poly([[816,571],[831,557],[848,566],[837,575]], "#a7775b"),
]
foreground = rock_wall(39, "#141c27", "#28333e")
foreground.extend(poly(points, fill) for points, fill in (
    ([[0,0],[102,0],[79,99],[81,228],[49,341],[39,494],[112,740],[0,740]], "#18212b"),
    ([[1040,0],[941,0],[970,147],[963,224],[1001,400],[980,547],[922,740],[1040,740]], "#19232c"),
    ([[0,675],[66,623],[129,632],[178,693],[246,740],[0,740]], "#202d34"),
    ([[1040,653],[985,616],[945,627],[885,675],[840,740],[1040,740]], "#222e35")))
foreground += fungi(96, 719, 61) + fungi(975, 695, 39)
travel = keys((0,-274), (.44,-274), (3.88,204), (7.2,204), ease="linear")
scene = {"width": 1040, "height": 740, "fps": 30, "duration": 7.2, "background": "#1c2630",
         "camera": {"x": keys((0,-40),(7.2,38)), "vignette": .23},
         "layers": [
             plane("galeria", far, 420, scale=1.52),
             plane("piso", floor, 110, scale=1.14),
             plane("fungos", fungi(360,542,44)+fungi(938,544,56)+fungi(184,560,29), 70),
             plane("restos", food, 11, x=-43, y=-16),
             {"type":"shapes","id":"sombra","width":255,"height":46,
              "shapes":[ellipse([4,4,251,42], "#24232d88")],"y":219,"z":2,"x":travel},
             {"type":"rig","id":"goblin","src":"rig.json","x":travel,"y":217,"scale":.43},
             plane("entrada", foreground, -75)],
         "events":[{"time":.44+i*.86,"play":{"clip":"goblin/passo"}} for i in range(4)]
         + [{"time":3.89,"play":{"clip":"goblin/farejar"}},
            {"time":5.04,"play":{"clip":"goblin/pegar","hold":True}},
            {"time":6.14,"set":[{"target":"restos","opacity":0},
                                {"target":"goblin/alimento","opacity":1}]}]}
(ROOT / "caverna.json").write_text(json.dumps(scene, indent=2) + "\n")
