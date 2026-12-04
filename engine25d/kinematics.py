"""Shared planar two-link solver for authored rigs and scene constraints."""
from math import acos, atan2, cos, degrees, sin


def planar_angles(heading, distance, first, second, bend, *, margin=0):
    """Return the first heading and the relative joint angle without stretching."""
    reach = max(abs(first - second) + margin, min(first + second - margin, distance))
    cosine = (reach**2 - first**2 - second**2) / (2 * first * second)
    turn = bend * acos(max(-1.0, min(1.0, cosine)))
    rotation = heading - atan2(second * sin(turn), first + second * cos(turn))
    return degrees(rotation), degrees(turn)
