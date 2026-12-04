"""Shared geometry for tilted surfaces and attachments."""
from math import cos, radians, sin

import numpy as np

from .scene import SceneError

AXES = ("x", "y", "z")


def axis_index(value, label):
    if value not in AXES:
        raise SceneError(f"{label} aceita x, y ou z.")
    return AXES.index(value)


def plane_basis(tilt, state):
    pitch, yaw = map(radians, tilt)
    roll = radians(state["rotation"] % 360)
    c, s = cos(roll), sin(roll)

    def rotate(x, y, z):
        return np.array([c * x - s * y, s * x + c * y, z])

    right = rotate(cos(yaw), 0, -sin(yaw))
    down = rotate(sin(yaw) * sin(pitch), cos(pitch), cos(yaw) * sin(pitch))
    normal = np.cross(right, down)
    right *= state["scale"]
    down *= state["scale"]
    return right, down, normal


def surface_coordinate(tilt, surface, point, axis):
    """Intersect the line through point along a world axis with the surface plane."""
    _, _, normal = plane_basis(tilt, surface)
    if abs(normal[axis]) < 1e-9:
        return None
    delta = sum(normal[i] * (surface[key] - point[key]) for i, key in enumerate(AXES))
    return point[AXES[axis]] + delta / normal[axis]
