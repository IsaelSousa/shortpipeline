"""Tests for two-stage Cena 3D cache invalidation (character export vs Blender render)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from shortpipeline.scene3d import cache as cache_mod
from shortpipeline.scene3d import pipeline as pipeline_mod
from shortpipeline.scene3d.character_export import bleed_transparent_rgb
from shortpipeline.scene3d.schema import load_project_data


def _two_scene_project() -> dict:
    return {
        "version": 1,
        "titulo": "Teste Cache 2 Estágios",
        "width": 540,
        "height": 960,
        "fps": 10,
        "personagens": {
            "ana": {"pose": "idle", "style": {"body": "feminine", "outfit": "jacket"}},
            "bob": {"pose": "sentado", "style": {"body": "masculine", "outfit": "clown"}},
        },
        "cenas": [
            {
                "id": "cena_idle",
                "set": "sala",
                "luz": "dia",
                "duracao": 0.3,
                "cameras": [{"inicio": 0.0, "fim": 0.3, "preset": "aberto", "movimento": "fixa"}],
                "personagens": [{"id": "ana", "marca": "centro", "acoes": []}],
            },
            {
                "id": "cena_sentado",
                "set": "sala",
                "luz": "dia",
                "duracao": 0.3,
                "cameras": [{"inicio": 0.0, "fim": 0.3, "preset": "aberto", "movimento": "fixa"}],
                "personagens": [{"id": "bob", "marca": "centro", "acoes": []}],
            },
        ],
    }


def _mock_blender_and_ffmpeg(monkeypatch, blender_calls: list[str]) -> None:
    def fake_run(cmd, **_kwargs):
        job_idx = cmd.index("--job") + 1
        job = json.loads(Path(cmd[job_idx]).read_text(encoding="utf-8"))
        blender_calls.append(job["scene_id"])
        out_dir = Path(job["render_frames_dir"])
        out_dir.mkdir(parents=True, exist_ok=True)
        for f in range(1, job["frame_count"] + 1):
            Image.new("RGB", (16, 16), (10, 20, 30)).save(out_dir / f"frame_{f:04d}.png")
        Path(job["stats_path"]).write_text(
            json.dumps({"scene_id": job["scene_id"], "frame_count": job["frame_count"], "total_render_s": 0.1, "preview": True}),
            encoding="utf-8",
        )

    def fake_encode(frames_dir: Path, output_mp4: Path, *, fps: int, crf: int = 18) -> None:
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        output_mp4.write_bytes(b"fake-mp4")

    def fake_concat(mp4_paths: list[Path], output_mp4: Path) -> None:
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        output_mp4.write_bytes(b"fake-final-mp4")

    monkeypatch.setattr(pipeline_mod.subprocess, "run", fake_run)
    monkeypatch.setattr(pipeline_mod, "_encode_scene_mp4", fake_encode)
    monkeypatch.setattr(pipeline_mod, "_concat_mp4s", fake_concat)
    monkeypatch.setattr(pipeline_mod, "resolve_blender_bin", lambda _b=None: "/usr/bin/blender")


def test_pose_code_change_reexports_but_skips_blender_when_output_unchanged(tmp_path: Path, monkeypatch):
    blender_calls: list[str] = []
    _mock_blender_and_ffmpeg(monkeypatch, blender_calls)

    export_calls: list[str] = []
    orig_export = pipeline_mod.export_character_sequence

    def spy_export(scene_spec, char_spec, output_dir, **kwargs):
        export_calls.append(f"{scene_spec.id}:{char_spec.id}")
        res = orig_export(scene_spec, char_spec, output_dir, **kwargs)
        # Simulate a pose-code change on the second pass that only alters 'sentado' characters
        if char_spec.pose == "sentado" and fake_char_file.read_text(encoding="utf-8") == "v2":
            p = Path(output_dir) / "frame_0001.png"
            with Image.open(p) as im:
                arr = np.array(im)
                arr[0, 0] = [255, 0, 0, 255]
                Image.fromarray(arr, mode="RGBA").save(p, compress_level=1)
        return res

    fake_char_file = tmp_path / "fake_character.py"
    fake_char_file.write_text("v1", encoding="utf-8")
    monkeypatch.setattr(cache_mod, "CHARACTER_EXPORT_FILES", (fake_char_file,))
    monkeypatch.setattr(pipeline_mod, "export_character_sequence", spy_export)

    spec = load_project_data(_two_scene_project())
    cache_dir = tmp_path / "cache"

    rep1 = pipeline_mod.render_project(spec, tmp_path / "out1.mp4", preview=True, cache_dir=cache_dir, max_workers=1)
    assert [r.cache_hit for r in rep1.scenes] == [False, False]
    assert set(export_calls) == {"cena_idle:ana", "cena_sentado:bob"}
    assert set(blender_calls) == {"cena_idle", "cena_sentado"}

    # Changing only character/pose code triggers re-export of both,
    # but only 'cena_sentado' (whose exported output changed) re-renders in Blender.
    export_calls.clear()
    blender_calls.clear()
    fake_char_file.write_text("v2", encoding="utf-8")

    rep2 = pipeline_mod.render_project(spec, tmp_path / "out2.mp4", preview=True, cache_dir=cache_dir, max_workers=1)
    assert set(export_calls) == {"cena_idle:ana", "cena_sentado:bob"}
    assert [r.cache_hit for r in rep2.scenes] == [True, False]
    assert blender_calls == ["cena_sentado"]


def test_lighting_change_reuses_cached_characters(tmp_path: Path, monkeypatch):
    blender_calls: list[str] = []
    _mock_blender_and_ffmpeg(monkeypatch, blender_calls)

    export_calls: list[str] = []
    orig_export = pipeline_mod.export_character_sequence

    def spy_export(scene_spec, char_spec, output_dir, **kwargs):
        export_calls.append(f"{scene_spec.id}:{char_spec.id}")
        return orig_export(scene_spec, char_spec, output_dir, **kwargs)

    monkeypatch.setattr(pipeline_mod, "export_character_sequence", spy_export)

    data = _two_scene_project()
    data["cenas"] = [data["cenas"][0]]
    cache_dir = tmp_path / "cache"

    rep1 = pipeline_mod.render_project(
        load_project_data(data), tmp_path / "out1.mp4", preview=True, cache_dir=cache_dir, max_workers=1
    )
    assert rep1.scenes[0].cache_hit is False
    assert export_calls == ["cena_idle:ana"]
    assert blender_calls == ["cena_idle"]

    export_calls.clear()
    blender_calls.clear()
    data["cenas"][0]["luz"] = "noite"

    rep2 = pipeline_mod.render_project(
        load_project_data(data), tmp_path / "out2.mp4", preview=True, cache_dir=cache_dir, max_workers=1
    )
    assert rep2.scenes[0].cache_hit is False
    assert export_calls == []
    assert blender_calls == ["cena_idle"]


def test_bleed_transparent_rgb_matches_full_canvas_and_edge_pixels():
    def ref_bleed(image: Image.Image, iterations: int = 3) -> Image.Image:
        arr = np.array(image, dtype=np.uint8)
        rgb = arr[..., :3]
        filled = arr[..., 3] > 0
        for _ in range(iterations):
            if filled.all():
                break
            pad_rgb = np.pad(rgb, ((1, 1), (1, 1), (0, 0)), mode="edge")
            pad_ok = np.pad(filled, ((1, 1), (1, 1)), mode="constant", constant_values=False)
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny = slice(1 + dy, 1 + dy + rgb.shape[0])
                nx = slice(1 + dx, 1 + dx + rgb.shape[1])
                take = (~filled) & pad_ok[ny, nx]
                if take.any():
                    rgb[take] = pad_rgb[ny, nx][take]
                    filled[take] = True
        return Image.fromarray(arr, mode="RGBA")

    arr = np.zeros((32, 32, 4), dtype=np.uint8)
    arr[0, 0] = [200, 40, 10, 255]
    arr[31, 31] = [10, 220, 50, 255]
    arr[15, 16] = [80, 90, 240, 128]
    img = Image.fromarray(arr, mode="RGBA")

    assert np.array_equal(np.asarray(bleed_transparent_rgb(img)), np.asarray(ref_bleed(img)))

    empty = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    assert np.array_equal(np.asarray(bleed_transparent_rgb(empty)), np.asarray(empty))
