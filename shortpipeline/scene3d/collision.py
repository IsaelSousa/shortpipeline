"""Diagnóstico de bloqueio de passagem para cenas com obstáculos sólidos.

Caixas estáticas podem ser declaradas em `colisoes` no set ou na cena.
Props usam os modelos sólidos conhecidos ou `dados.colisoes` em coordenadas locais.
A checagem usa o volume do corpo e deixa livres mãos e objetos segurados.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil, cos, hypot, radians, sin
from typing import TYPE_CHECKING

from .camera import eval_character_world_pos, smoothstep

if TYPE_CHECKING:
    from .schema import ProjectSpec, SceneSpec

Vec3 = tuple[float, float, float]


@dataclass(frozen=True)
class SolidBox:
    center: Vec3
    size: Vec3
    yaw: float = 0.0

    def overlaps_body(self, foot: Vec3, radius: float, height: float) -> bool:
        cx, cy, cz = self.center
        hx, hy, hz = (v / 2 for v in self.size)
        x, y, z = foot
        if z >= cz + hz or z + height <= cz - hz:
            return False
        dx, dy = x - cx, y - cy
        c, s = cos(self.yaw), sin(self.yaw)
        local_x, local_y = c * dx + s * dy, -s * dx + c * dy
        distance = hypot(max(0, abs(local_x) - hx), max(0, abs(local_y) - hy))
        return distance < radius


@dataclass(frozen=True)
class Collision:
    scene: str
    character: str
    obstacle: str
    start: float
    end: float


# Rigid box around the leaf in the procedural door's hinge coordinates.
MODEL_SOLIDS = {
    "porta": (SolidBox((.44, 0, 1.03), (.88, .045, 2.06)),),
    "caixa": (SolidBox((0, 0, .10), (.28, .22, .20)),),
    "cadeira": (
        SolidBox((0, 0, .40), (.40, .38, .038)),
        SolidBox((0, .16, .61), (.36, .04, .41)),
    ),
}


def keyed_transform(keys, field, t, default):
    """Avalia uma propriedade animada do prop como no renderer, com smoothstep."""
    points = [(float(k["tempo"]), k[field]) for k in keys if k.get(field) is not None]
    if not points or t <= points[0][0]:
        return points[0][1] if points else default
    for (t0, a), (t1, b) in zip(points, points[1:]):
        if t <= t1:
            progress = smoothstep((t - t0) / max(1e-6, t1 - t0))
            return tuple(x + (y - x) * progress for x, y in zip(a, b))
    return points[-1][1]


def _box(raw):
    return SolidBox(tuple(raw["centro"]), tuple(raw["tamanho"]), radians(raw.get("angulo", 0)))


def _transformed(box, position, angle, scale):
    x, y, z = (v * f for v, f in zip(box.center, scale))
    a, b, h = position
    c, s = cos(angle), sin(angle)
    return SolidBox(
        (a + x * c - y * s, b + x * s + y * c, h + z),
        tuple(v * f for v, f in zip(box.size, scale)),
        angle + box.yaw,
    )


def scene_collisions(scene: SceneSpec, *, fps: int) -> list[Collision]:
    """Retorna intervalos de interseção, amostrando inclusive entre quadros."""
    static = [(raw["id"], _box(raw)) for raw in (*scene.manifest.colisoes, *scene.raw_dict.get("colisoes", ()))]
    animated = []
    for prop in scene.objetos:
        if prop.anexo.tipo != "marca":
            continue
        declarations = (prop.dados or {}).get("colisoes")
        solids = tuple(map(_box, declarations)) if declarations is not None else MODEL_SOLIDS.get(prop.modelo, ())
        if solids:
            animated.append((prop, solids))

    actors = [
        (ch, [(m.inicio, m.fim, m.destino) for m in ch.movimentos],
         float(ch.style.get("height", 1.0)))
        for ch in scene.personagens
    ]
    # Blend envelopes are sampled twice between consecutive rendered positions.
    # An overlap register is closed on the first sample where the path is clear.
    rate = fps * 3
    active = {}
    found = []
    for sample in range(ceil(scene.duracao * rate)):
        t = sample / rate
        frame_time = (sample // 3) / fps
        boxes = list(static)
        for prop, solids in animated:
            if not _visible(prop, frame_time, fps):
                continue
            pos = keyed_transform(prop.animacao, "posicao", t, prop.anexo.posicao)
            rotation = keyed_transform(prop.animacao, "rotacao_graus", t, prop.anexo.rotacao_graus)
            scale = keyed_transform(prop.animacao, "escala", t, (1, 1, 1))
            boxes.extend((prop.id, _transformed(b, pos, radians(rotation[2]),
                                               tuple(f * prop.escala for f in scale))) for b in solids)
        now = set()
        for ch, path, size in actors:
            if not _visible(ch, frame_time, fps):
                continue
            foot = eval_character_world_pos(ch.posicao, path, t)
            height = size * {
                "deitado": .38,
                "deitado_lado": .42,
                "sentado": 1.24,
                "agachado": 1.08,
                "ajoelhado": .98,
            }.get(ch.pose, 1.70)
            radius = size * .16
            for obstacle, bounds in boxes:
                if bounds.overlaps_body(foot, radius, height):
                    now.add((ch.id, obstacle))
        for key in active.keys() - now:
            found.append(Collision(scene.id, *key, active.pop(key), t))
        for key in now - active.keys():
            active[key] = t
    found.extend(Collision(scene.id, *key, start, scene.duracao) for key, start in active.items())
    return sorted(found, key=lambda hit: (hit.start, hit.character, hit.obstacle))


def _visible(spec, frame_time, fps):
    # Corresponds to the render's half-open frame window (including its floor rule).
    begin = int(spec.inicio * fps) / fps if spec.inicio is not None else 0.0
    end = int(spec.fim * fps) / fps if spec.fim is not None else float("inf")
    return begin <= frame_time < end


def project_collisions(project: ProjectSpec) -> list[Collision]:
    return [hit for scene in project.cenas for hit in scene_collisions(scene, fps=project.fps)]


def main():
    import argparse
    from .schema import load_project_spec

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    args = parser.parse_args()
    project = load_project_spec(args.project)
    hits = project_collisions(project)
    for hit in hits:
        print(f"{hit.scene}: {hit.character} × {hit.obstacle} ({hit.start:.3f}–{hit.end:.3f} s)")
    print(f"{len(project.cenas)} cenas, {len(hits)} intervalos de colisão.")
    raise SystemExit(bool(hits))


if __name__ == "__main__":
    main()
