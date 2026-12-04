"""World-space spotlight shading and perspective projection of planar artwork."""
from dataclasses import dataclass
from math import cos, radians, sin

import numpy as np
from PIL import Image, ImageChops

from .composition import Ref
from .scene import SceneError, Track, _color, _coordinates, _number, _object, _track
from .surfaces import AXES, axis_index, plane_basis, surface_coordinate


@dataclass(frozen=True)
class Spotlight:
    at: Ref
    target: Ref
    offset: tuple
    target_offset: tuple
    angle: Track
    intensity: Track
    color: tuple
    reach: float


@dataclass(frozen=True)
class Occluder:
    at: Ref
    radius: float = 0
    points: tuple = ()
    softness: float = 0


@dataclass(frozen=True)
class ContactShadow:
    at: Ref
    surface: Ref
    axis: int
    radius: float
    aspect: float
    height: float
    opacity: float
    color: tuple

    def footprint(self, frame):
        source = frame.anchor(self.at)
        surface = frame.states[self.surface.node]
        if not source["opacity"] or not source["scale"] or not surface["scale"]:
            return None
        layer = frame.layers[frame.nodes[self.surface.node].index]
        radius = self.radius * source["scale"]
        if radius < 1e-6:
            return None
        coordinate = surface_coordinate(layer.tilt, surface, source, self.axis)
        if coordinate is None:
            return None
        axis = AXES[self.axis]
        separation = abs(coordinate - source[axis]) / self.height
        if separation >= 1:
            return None
        center = [coordinate if key == axis else source[key] for key in AXES]
        return (center, radius * (1 + 0.65 * separation), self.aspect,
                self.opacity * source["opacity"] * (1 - separation) ** 2, self.color)


def load_contact_shadows(data, composition, layers):
    if not isinstance(data, list):
        raise SceneError("contact_shadows deve ser uma lista.")
    shadows = []
    for index, value in enumerate(data):
        label = f"contact_shadows[{index}]"
        spec = _object(value, label)
        source = composition.reference(spec.get("at"), f"{label}.at")
        target = composition.reference(spec.get("surface"), f"{label}.surface")
        node = composition.nodes[target.node]
        if (target.anchor or node.index is None or node.space != "world" or not hasattr(layers[node.index], "tilt")
                or composition.nodes[source.node].space != "world"):
            raise SceneError(f"{label} precisa de origem e superfície do mundo.")
        shadows.append(ContactShadow(
            source, target, axis_index(spec.get("axis", "y"), f"{label}.axis"),
            _number(spec.get("radius", 24), f"{label}.radius", 0.1, 5000),
            _number(spec.get("aspect", 0.58), f"{label}.aspect", 0.05, 20),
            _number(spec.get("height", 45), f"{label}.height", 0.1, 5000),
            _number(spec.get("opacity", 0.62), f"{label}.opacity", 0, 1),
            _color(spec.get("color", "#110e1b"), f"{label}.color", "RGB"),
        ))
    return tuple(shadows)


def shade_contacts(image, plane, left, top, contacts):
    rgb = image.convert("RGB")
    width, height = image.size
    cols, rows = max(1, (width + 3) // 4), max(1, (height + 3) // 4)
    u, v = plane.local_grid(left, top, width, height, cols, rows)
    scale = np.linalg.norm(plane.right)
    for center, radius, aspect, opacity, color in contacts:
        vector = center - plane.origin
        cu = (vector @ plane.right) / scale ** 2
        cv = (vector @ plane.down) / scale ** 2
        distance = ((u - cu) * scale / radius) ** 2 + ((v - cv) * scale / (radius * aspect)) ** 2
        coverage = opacity * np.maximum(0, 1 - distance) ** 2
        if np.any(coverage):
            mask = Image.fromarray(np.rint(255 * coverage).astype(np.uint8)).resize(
                image.size, Image.Resampling.BILINEAR)
            rgb.paste(color, (0, 0, width, height), mask)
    rgb.putalpha(image.getchannel("A"))
    return rgb


@dataclass(frozen=True)
class Lighting:
    ambient: float
    lights: tuple[Spotlight, ...]
    blockers: tuple[Occluder, ...]

    def frame(self, composition_frame, time):
        lights = []
        for light in self.lights:
            intensity = light.intensity.at(time)
            if not intensity:
                continue
            start = anchor_position(composition_frame, light.at) + light.offset
            target = anchor_position(composition_frame, light.target) + light.target_offset
            direction = target - start
            length = np.linalg.norm(direction)
            if length:
                angle = radians(light.angle.at(time))
                lights.append((start, direction / length, cos(angle), cos(angle * 0.76),
                               light.reach, intensity * np.asarray(light.color) / 255))
        blockers = []
        polygons = []
        for blocker in self.blockers:
            anchor = composition_frame.anchor(blocker.at)
            if anchor["opacity"] and anchor["scale"]:
                center = anchor_position(composition_frame, blocker.at)
                if blocker.points:
                    angle = radians(anchor["rotation"] % 360)
                    c, s = cos(angle), sin(angle)
                    points = np.asarray(blocker.points) @ np.array([[c, s], [-s, c]]) * anchor["scale"]
                    polygons.append((center, points, blocker.softness * anchor["scale"], anchor["opacity"]))
                else:
                    blockers.append((center, blocker.radius * anchor["scale"], anchor["opacity"]))
        return LightFrame(self.ambient, lights, blockers, polygons)


def anchor_position(frame, ref):
    state = frame.anchor(ref)
    return np.array([state[key] for key in ("x", "y", "z")], dtype=float)


def load_lighting(value, composition, duration):
    spec = _object(value, "lighting")
    lights = []
    blockers = []
    for field in ("lights", "blockers"):
        if not isinstance(spec.get(field, []), list):
            raise SceneError(f"lighting.{field} deve ser uma lista.")

    def reference(raw, label):
        ref = composition.reference(raw, label)
        if composition.nodes[ref.node].space != "world":
            raise SceneError(f"{label} deve apontar para um plano do mundo.")
        return ref

    for index, raw in enumerate(spec.get("lights", [])):
        label = f"lighting.lights[{index}]"
        raw = _object(raw, label)
        lights.append(Spotlight(
            reference(raw.get("at"), f"{label}.at"),
            reference(raw.get("target"), f"{label}.target"),
            _coordinates(raw.get("offset", [0, 0, 0]), 3, f"{label}.offset"),
            _coordinates(raw.get("target_offset", [0, 0, 0]), 3, f"{label}.target_offset"),
            _track(raw.get("angle", 24), f"{label}.angle", duration, (1, 85)),
            _track(raw.get("intensity", 1), f"{label}.intensity", duration, (0, 8)),
            _color(raw.get("color", "#ffffff"), f"{label}.color", "RGB"),
            _number(raw.get("range", 600), f"{label}.range", 1, 1e6),
        ))
    for index, raw in enumerate(spec.get("blockers", [])):
        label = f"lighting.blockers[{index}]"
        raw = _object(raw, label)
        ref = reference(raw.get("at"), f"{label}.at")
        if "points" in raw:
            points = raw["points"]
            if "radius" in raw or not isinstance(points, list) or not 3 <= len(points) <= 96:
                raise SceneError(f"{label}.points precisa de 3 a 96 vértices e substitui radius.")
            points = tuple(_coordinates(point, 2, f"{label}.points[{i}]") for i, point in enumerate(points))
            if len(set(points)) != len(points):
                raise SceneError(f"{label}.points não pode repetir vértices.")
            blockers.append(Occluder(ref, points=points,
                                     softness=_number(raw.get("softness", 3), f"{label}.softness", 0, 1000)))
        else:
            blockers.append(Occluder(ref, radius=_number(raw.get("radius"), f"{label}.radius", 0.1, 1e5)))
    return Lighting(_number(spec.get("ambient", 0.3), "lighting.ambient", 0, 1),
                    tuple(lights), tuple(blockers))


@dataclass
class LightFrame:
    ambient: float
    lights: list
    blockers: list
    polygons: list

    @staticmethod
    def polygon_shadow(ray, start, center, points, softness):
        ray_z = ray[..., 2]
        fraction = np.divide(center[2] - start[2], ray_z, out=np.zeros_like(ray_z), where=np.abs(ray_z) > 1e-9)
        x = start[0] - center[0] + ray[..., 0] * fraction
        y = start[1] - center[1] + ray[..., 1] * fraction
        inside = np.zeros(x.shape, dtype=bool)
        boundary = np.full(x.shape, np.inf) if softness else None
        for (ax, ay), (bx, by) in zip(points, np.roll(points, -1, axis=0)):
            dx, dy = bx - ax, by - ay
            if dy:
                inside ^= ((ay > y) != (by > y)) & (x < ax + (y - ay) * dx / dy)
            if boundary is not None:
                progress = np.clip(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0, 1)
                np.minimum(boundary, (x - ax - progress * dx) ** 2 + (y - ay - progress * dy) ** 2,
                           out=boundary)
        coverage = np.clip(0.5 + np.where(inside, 1, -1) * np.sqrt(boundary) / softness, 0, 1) if softness else inside
        return coverage * ((fraction > 0) & (fraction < 1 - 1e-6))

    def shade(self, image, plane, left, top, ambient):
        ambient = self.ambient if ambient is None else ambient
        if not self.lights:
            table = [round(value * ambient) for value in range(256)]
            return image.point(table * 3 + list(range(256)))
        width, height = image.size
        # Evaluate lighting on a coarse grid and interpolate it over the raster.
        cols, rows = max(1, (width + 3) // 4), max(1, (height + 3) // 4)
        u, v = plane.local_grid(left, top, width, height, cols, rows)
        points = plane.origin + u[..., None] * plane.right + v[..., None] * plane.down
        normal = plane.normal
        lightmap = np.full((rows, cols, 3), ambient)
        for start, direction, outer, inner, reach, color in self.lights:
            ray = points - start
            distance = np.linalg.norm(ray, axis=2)
            unit = ray / np.maximum(distance[..., None], 1e-6)
            cone = np.clip((unit @ direction - outer) / (inner - outer), 0, 1)
            cone = cone * cone * (3 - 2 * cone)
            if not np.any(cone):
                continue
            falloff = np.maximum(0, 1 - distance / reach)
            incidence = np.abs(unit @ normal)
            visibility = 1
            for center, radius, opacity in self.blockers:
                from_light = center - start
                along = unit @ from_light
                perpendicular = np.sqrt(np.maximum(0, from_light @ from_light - along * along))
                shadow = np.clip((radius - perpendicular) / (radius * 0.18), 0, 1)
                visibility = visibility * (1 - opacity * shadow * ((along > 0) & (along < distance - radius)))
            for center, vertices, softness, opacity in self.polygons:
                visibility = visibility * (1 - opacity * self.polygon_shadow(ray, start, center, vertices, softness))
            amount = cone * falloff * falloff * incidence * visibility
            lightmap += amount[..., None] * color
        mask = Image.fromarray(np.rint(np.clip(lightmap, 0, 1) * 255).astype(np.uint8)).resize(
            image.size, Image.Resampling.BILINEAR)
        result = ImageChops.multiply(image.convert("RGB"), mask)
        result.putalpha(image.getchannel("A"))
        return result


@dataclass
class Plane:
    origin: np.ndarray
    right: np.ndarray
    down: np.ndarray
    normal: np.ndarray
    matrix: np.ndarray
    inverse: np.ndarray

    def local_grid(self, left, top, width, height, cols, rows):
        sx, sy = np.meshgrid(left + (np.arange(cols) + 0.5) * width / cols,
                             top + (np.arange(rows) + 0.5) * height / rows)
        inv = self.inverse
        denom = inv[2, 0] * sx + inv[2, 1] * sy + inv[2, 2]
        safe = np.where(np.abs(denom) > 1e-10, denom, np.inf)
        return ((inv[0, 0] * sx + inv[0, 1] * sy + inv[0, 2]) / safe,
                (inv[1, 0] * sx + inv[1, 1] * sy + inv[1, 2]) / safe)

    def bounds(self, width, height):
        corners = np.array([[0, 0, 1], [width, 0, 1], [0, height, 1], [width, height, 1]]) @ self.matrix.T
        if np.any(corners[:, 2] < 1):
            return None
        screen = corners[:, :2] / corners[:, 2:]
        return (*screen.min(axis=0), *screen.max(axis=0))

    def coefficients(self, left, top):
        mapping = self.inverse.copy()
        mapping[:, 2] += mapping[:, 0] * left + mapping[:, 1] * top
        denom = mapping[2, 2]
        if abs(denom) < 1e-10:
            return None
        return tuple((mapping / denom).ravel()[:8])


def project_plane(layer, state, camera, focal_length, size, resolution):
    right, down, normal = plane_basis(layer.tilt, state)
    origin = np.array([state[key] for key in ("x", "y", "z")]) - layer.pivot[0] * right - layer.pivot[1] * down
    eye = np.array([camera["x"], camera["y"], camera["z"] - focal_length])
    angle = radians(camera["rotation"] % 360)
    c, s = cos(angle), sin(angle)
    depth = np.array([0, 0, 1])
    focal = focal_length * camera["zoom"] * resolution
    projection = np.array([
        np.array([c, s, 0]) * focal + depth * (size[0] / 2),
        np.array([-s, c, 0]) * focal + depth * (size[1] / 2),
        depth,
    ])
    matrix = projection @ np.column_stack((right, down, origin - eye))
    try:
        inverse = np.linalg.inv(matrix)
    except np.linalg.LinAlgError:
        return None
    return Plane(origin, right, down, normal, matrix, inverse)
