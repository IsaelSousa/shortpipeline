"""Correções de uma cena na revisão humana, sobre o storyboard já gerado."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..providers import ProviderError, llm
from . import animated as motion
from . import animated_e25d as engine25d
from . import animated_scene3d as scene3d
from .core import Ctx


def scene_ids(folder: Path, engine: str, count: int) -> list[str]:
    files = {"cena3d": (folder / "scene3d" / "project.json", "cenas"),
             "motion": (folder / "storyboard.json", "scenes")}
    ids = []
    if engine in files:
        path, key = files[engine]
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            ids = [str(scene.get("id") or "") if isinstance(scene, dict) else ""
                   for scene in raw.get(key) or []]
        except (OSError, ValueError, AttributeError, TypeError):
            pass
    return [ids[i] or str(i + 1) if i < len(ids) else str(i + 1) for i in range(count)]


def _write_json(path: Path, data: dict) -> None:
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        temp_path = Path(temp.name)
        try:
            json.dump(data, temp, ensure_ascii=False, indent=2)
            temp.close()
            temp_path.replace(path)
        finally:
            temp_path.unlink(missing_ok=True)


async def _edit_scene3d(c: Ctx, index: int, instruction: str) -> str:
    path = c.dir / "scene3d" / "project.json"
    project = json.loads(path.read_text(encoding="utf-8"))
    old = project["cenas"][index]
    if instruction:
        prompt = (
            "Aplique a instrução de direção apenas a esta cena Cena 3D. Retorne o objeto JSON da cena completa, "
            "com as mesmas chaves de esquema. Preserve id, duração, falas e sincronização. "
            "Os outros elementos do projeto serão preservados.\n"
            f"Sets disponíveis:\n{scene3d.format_sets_catalog()}\n"
            f"Opções:\n{scene3d.format_valid_options()}\n"
            f"Instrução: {instruction}\nCena atual: {json.dumps(old, ensure_ascii=False)}"
        )
        updated = llm.extract_json(await c.text("roteiro", prompt, timeout=scene3d.LLM_TIMEOUT))
        updated.update(id=old["id"], duracao=old["duracao"])
        if "audio" in old:
            updated["audio"] = old["audio"]
        else:
            updated.pop("audio", None)
        project["cenas"][index] = updated
        from ..scene3d import load_project_data
        spec = load_project_data(project, base_dir=path.parent)
        _write_json(path, project)
        c.save(scene3d={**(c.data.get("scene3d") or {}), "saved_at": time.time(),
                        "sets": list(dict.fromkeys(scene.set_name for scene in spec.cenas))})
    return old["id"]


async def _edit_motion(c: Ctx, index: int, instruction: str) -> str:
    project = motion.load_storyboard(c)
    old = project["scenes"][index]
    if instruction:
        prompt = motion.prompts.SCENE_FIX_PROMPT.format(
            catalog=motion.catalog.prompt_catalog(), problem="", fix=instruction,
            where="", keep="Narração, duração e identidade das cenas", scene=motion._compact(old))
        updated = llm.extract_json(await c.text("roteiro", prompt))
        updated.update(id=old["id"], start=old["start"], end=old["end"], narration=old.get("narration", ""))
        trial = {**project, "scenes": [*project["scenes"]]}
        trial["scenes"][index] = updated
        trial, _ = motion.schema.repair(trial)
        validated = motion.schema.validate(trial).model_dump(by_alias=True, exclude_none=True)
        project["scenes"][index] = validated["scenes"][index]
        motion.schema.validate(project)
        _write_json(motion.storyboard_path(c), project)
        c.save(storyboard={**(c.data.get("storyboard") or {}), "saved_at": time.time()})
    return old["id"]


def _invalidate_scene(folder: Path, engine: str, index: int, scene_id: str) -> None:
    if engine == "engine25d":
        for variant in ("preview", "final"):
            (folder / "e25d" / variant / f"s{index + 1:02d}.mp4").unlink(missing_ok=True)
    elif engine == "cena3d":
        for path in (folder / "scene3d" / "cache").glob("*/done.json"):
            if path.parent.name.partition("__")[0] == scene_id:
                path.unlink(missing_ok=True)
    else:
        for variant in ("preview", "final"):
            for path in (folder / "motion" / variant).glob("*.mp4"):
                match = re.fullmatch(r"(.+)-[0-9a-f]{16}\.mp4", path.name)
                if match and match[1] == scene_id:
                    path.unlink(missing_ok=True)


async def prepare_scene_edit(c: Ctx) -> None:
    edit = c.data["qa_edit"]
    if edit.get("applied"):
        return
    index, instruction = edit["index"], edit["instruction"]
    engine = (c.ch.get("animated") or {}).get("engine") or "motion"
    c.detail(f"preparando cena {index + 1}")
    if engine == "cena3d":
        scene_id = await _edit_scene3d(c, index, instruction)
    elif engine == "engine25d":
        if instruction:
            bible = (c.data.get("e25d") or {}).get("bible")
            if not bible:
                raise ProviderError("A direção visual desta cena está indisponível.")
            await engine25d._build_scene(c, index, bible, engine25d.e25d.guide(c.cfg["providers"]), extra=instruction)
        scene_id = str(index + 1)
    else:
        scene_id = await _edit_motion(c, index, instruction)
    _invalidate_scene(c.dir, engine, index, scene_id)
    c.save(qa_edit={**edit, "applied": True})


def finish_scene_edit(c: Ctx) -> None:
    index = str(c.data["qa_edit"]["index"] + 1)
    review = dict(c.data.get("qa_review") or {})
    review[index] = {**(review.get(index) or {}), "state": "redone"}
    qa = dict(c.data.get("qa") or {})
    previous_score = qa.get("score") if qa.get("score") is not None else qa.get("previous_score")
    c.save(qa={**qa, "score": None, "previous_score": previous_score, "visual_reviewed": False},
           qa_review=review, qa_edit=None)
