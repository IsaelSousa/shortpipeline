"""Motor Cena 3D: cenários 3D no Blender + personagens 2.5D do engine25d."""
from __future__ import annotations

from typing import Any

from .sets import (
    CameraLimits,
    CameraPreset,
    Marca,
    SetManifest,
    clamp_camera_point,
    discover_sets,
    load_set_manifest,
    resolve_set_dir,
)

__all__ = [
    "CameraLimits",
    "CameraPreset",
    "CameraShot",
    "CharacterActionSpec",
    "CharacterMoveSpec",
    "CharacterSpec",
    "Marca",
    "ProjectSpec",
    "PropAttachment",
    "PropSpec",
    "Scene3DError",
    "SceneSpec",
    "SetManifest",
    "clamp_camera_point",
    "direct_scene3d",
    "discover_sets",
    "load_project_data",
    "load_project_spec",
    "load_set_manifest",
    "render_project",
    "resolve_set_dir",
]


def __getattr__(name: str) -> Any:
    if name in {
        "CameraShot",
        "CharacterActionSpec",
        "CharacterMoveSpec",
        "CharacterSpec",
        "ProjectSpec",
        "PropAttachment",
        "PropSpec",
        "Scene3DError",
        "SceneSpec",
        "load_project_data",
        "load_project_spec",
    }:
        from . import schema

        return getattr(schema, name)
    if name == "render_project":
        from . import pipeline

        return pipeline.render_project
    if name == "direct_scene3d":
        from . import director

        return director.direct_scene3d
    raise AttributeError(name)
