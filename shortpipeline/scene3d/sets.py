"""Carregamento e validação de manifestos de sets 3D em assets/sets/<nome>/."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class SetError(ValueError):
    """Erro de estrutura ou manifesto de set 3D."""


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SETS_DIR = REPO_ROOT / "assets" / "sets"


@dataclass(frozen=True)
class Marca:
    name: str
    posicao: tuple[float, float, float]
    direcao: tuple[float, float, float]
    descricao: str = ""


@dataclass(frozen=True)
class CameraPreset:
    name: str
    posicao: tuple[float, float, float]
    alvo: tuple[float, float, float]
    lens: float


@dataclass(frozen=True)
class CameraLimits:
    x: tuple[float, float]
    y: tuple[float, float]
    z: tuple[float, float]
    lens: tuple[float, float]


@dataclass(frozen=True)
class SetManifest:
    version: int
    name: str
    description: str
    license: str
    set_dir: Path
    builder_kind: str  # "script" | "blend"
    builder_path: Path
    tags: tuple[str, ...]
    paleta: dict[str, Any]
    marcas: dict[str, Marca]
    cameras: dict[str, CameraPreset]
    limites_camera: CameraLimits
    luz_padrao: str
    presets_luz: dict[str, dict[str, Any]]
    preview_path: Path | None
    variacoes: dict[str, dict[str, Any]] = field(default_factory=dict)
    colisoes: tuple[dict[str, Any], ...] = ()


def validate_collision_boxes(value: Any, label: str, *, named: bool = True) -> tuple[dict[str, Any], ...]:
    """Valida proxies de colisão em metros, com rotação em torno de Z."""
    if not isinstance(value, list):
        raise SetError(f"{label} deve ser uma lista de caixas.")
    result = []
    for idx, item in enumerate(value):
        path = f"{label}[{idx}]"
        box = _as_dict(item, path)
        identifier = box.get("id")
        if named and (not isinstance(identifier, str) or not identifier.strip()):
            raise SetError(f"{path}.id é obrigatório.")
        center, size = (box.get(key) for key in ("centro", "tamanho"))
        if any(not isinstance(v, list) or len(v) != 3 for v in (center, size)):
            raise SetError(f"{path} precisa de centro e tamanho em 3 eixos.")
        center = _as_vec3(center, f"{path}.centro")
        size = _as_vec3(size, f"{path}.tamanho")
        if min(size) <= 0:
            raise SetError(f"{path}.tamanho precisa ser positivo nos três eixos.")
        result.append({"id": identifier, "centro": center, "tamanho": size,
                       "angulo": _as_float(box.get("angulo", 0), f"{path}.angulo")})
    return tuple(result)


def resolve_set_variation(manifest: SetManifest, variacao: str | None = None) -> tuple[dict[str, Any], tuple[str, ...]]:
    """Retorna (paleta_mesclada, props_opcionais) para uma variação do set."""
    paleta = dict(manifest.paleta)
    if variacao is None:
        base = manifest.variacoes.get("padrao")
        props = tuple(base.get("props_opcionais", ())) if isinstance(base, dict) else ()
        return paleta, props
    if variacao not in manifest.variacoes:
        avail = ", ".join(sorted(manifest.variacoes)) or "(nenhuma)"
        raise SetError(f"Variação '{variacao}' não existe no set '{manifest.name}' ({avail}).")
    var_cfg = manifest.variacoes[variacao]
    for k, v in (var_cfg.get("paleta") or {}).items():
        paleta[k] = v
    return paleta, tuple(var_cfg.get("props_opcionais") or ())


def _as_dict(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SetError(f"{label} deve ser um objeto JSON.")
    return value


def _as_float(value: Any, label: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(float(value)):
        raise SetError(f"{label} deve ser um número finito.")
    return float(value)


def _as_vec3(value: Any, label: str, *, default_z: float = 0.0) -> tuple[float, float, float]:
    if not isinstance(value, list) or len(value) not in (2, 3):
        raise SetError(f"{label} deve ter 2 ou 3 números.")
    coords = [_as_float(v, label) for v in value]
    if len(coords) == 2:
        coords.append(default_z)
    return (coords[0], coords[1], coords[2])


def _normalize_dir(vec: tuple[float, float, float], label: str) -> tuple[float, float, float]:
    mag = math.sqrt(vec[0] ** 2 + vec[1] ** 2 + vec[2] ** 2)
    if mag < 1e-6:
        raise SetError(f"{label} não pode ter comprimento zero.")
    return (vec[0] / mag, vec[1] / mag, vec[2] / mag)


def _as_range(value: Any, label: str) -> tuple[float, float]:
    if not isinstance(value, list) or len(value) != 2:
        raise SetError(f"{label} deve ser [min, max].")
    lo = _as_float(value[0], f"{label}[0]")
    hi = _as_float(value[1], f"{label}[1]")
    if lo >= hi:
        raise SetError(f"{label}: mínimo ({lo}) deve ser menor que máximo ({hi}).")
    return (lo, hi)


def clamp_camera_point(
    pos: tuple[float, float, float], limits: CameraLimits
) -> tuple[float, float, float]:
    """Limita uma coordenada 3D de câmera aos limites permitidos do set."""
    return (
        max(limits.x[0], min(limits.x[1], pos[0])),
        max(limits.y[0], min(limits.y[1], pos[1])),
        max(limits.z[0], min(limits.z[1], pos[2])),
    )


def validate_camera_point(
    pos: tuple[float, float, float],
    lens: float,
    limits: CameraLimits,
    label: str,
) -> None:
    """Valida se posição e lente da câmera respeitam os limites do set."""
    for axis, val, bounds in (("x", pos[0], limits.x), ("y", pos[1], limits.y), ("z", pos[2], limits.z)):
        if not bounds[0] - 1e-6 <= val <= bounds[1] + 1e-6:
            raise SetError(
                f"{label}.{axis}={val:.3f} fora dos limites do set [{bounds[0]}, {bounds[1]}]."
            )
    if not limits.lens[0] - 1e-6 <= lens <= limits.lens[1] + 1e-6:
        raise SetError(
            f"{label}.lens={lens:.1f} fora dos limites [{limits.lens[0]}, {limits.lens[1]}]."
        )


def resolve_set_dir(
    set_ref: str | Path,
    *,
    base_dir: Path | None = None,
    sets_root: Path | None = None,
) -> Path:
    """Resolve um nome de set (em assets/sets/<nome>) ou caminho explícito."""
    if not isinstance(set_ref, (str, Path)) or not str(set_ref).strip():
        raise SetError("Nome ou caminho do set não pode ser vazio.")
    raw = Path(set_ref)
    if raw.is_absolute() and raw.is_dir():
        return raw.resolve()
    if base_dir is not None:
        rel = (base_dir / raw).resolve()
        if rel.is_dir() and (rel / "manifest.json").is_file():
            return rel
    root = sets_root or DEFAULT_SETS_DIR
    candidate = (root / raw).resolve()
    if candidate.is_dir():
        return candidate
    raise SetError(f"Set 3D '{set_ref}' não encontrado em {root}.")


def discover_sets(sets_root: Path | None = None) -> list[str]:
    """Lista os nomes dos sets válidos disponíveis."""
    root = sets_root or DEFAULT_SETS_DIR
    if not root.is_dir():
        return []
    return sorted(
        entry.name
        for entry in root.iterdir()
        if entry.is_dir() and (entry / "manifest.json").is_file()
    )


def load_set_manifest(set_dir: str | Path) -> SetManifest:
    """Lê e valida manifest.json de um diretório de set."""
    directory = Path(set_dir).resolve()
    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file():
        raise SetError(f"Manifesto não encontrado em {manifest_path}.")
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SetError(f"Erro ao ler {manifest_path}: {exc}") from exc

    data = _as_dict(raw, "manifest")
    version = data.get("version", 1)
    if type(version) is not int or version < 1:
        raise SetError("manifest.version deve ser inteiro >= 1.")
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise SetError("manifest.name é obrigatório.")
    description = str(data.get("description", ""))
    license_name = str(data.get("license", "CC0 / procedural"))

    script_rel = data.get("script")
    blend_rel = data.get("blend")
    if bool(script_rel) == bool(blend_rel):
        raise SetError("manifest deve informar exatamente um entre 'script' e 'blend'.")
    if script_rel:
        builder_kind = "script"
        builder_path = (directory / str(script_rel)).resolve()
    else:
        builder_kind = "blend"
        builder_path = (directory / str(blend_rel)).resolve()
    if not builder_path.is_file():
        raise SetError(f"Arquivo construtor do set não encontrado: {builder_path}")

    tags_raw = data.get("tags", [])
    if not isinstance(tags_raw, list) or not tags_raw or any(not isinstance(t, str) or not t.strip() for t in tags_raw):
        raise SetError("manifest.tags deve ser uma lista não vazia de strings.")
    tags = tuple(t.strip() for t in tags_raw)

    paleta = _as_dict(data.get("paleta", {}), "manifest.paleta")

    limites_raw = _as_dict(data.get("limites_camera"), "manifest.limites_camera")
    limites = CameraLimits(
        x=_as_range(limites_raw.get("x"), "manifest.limites_camera.x"),
        y=_as_range(limites_raw.get("y"), "manifest.limites_camera.y"),
        z=_as_range(limites_raw.get("z"), "manifest.limites_camera.z"),
        lens=_as_range(limites_raw.get("lens", [20.0, 100.0]), "manifest.limites_camera.lens"),
    )

    marcas_raw = _as_dict(data.get("marcas"), "manifest.marcas")
    if not marcas_raw:
        raise SetError("manifest.marcas precisa definir pelo menos uma marca no chão.")
    marcas: dict[str, Marca] = {}
    for m_name, m_val in marcas_raw.items():
        m_obj = _as_dict(m_val, f"manifest.marcas.{m_name}")
        pos = _as_vec3(m_obj.get("posicao"), f"manifest.marcas.{m_name}.posicao", default_z=0.0)
        dir_raw = _as_vec3(m_obj.get("direcao", [0.0, -1.0, 0.0]), f"manifest.marcas.{m_name}.direcao", default_z=0.0)
        direction = _normalize_dir(dir_raw, f"manifest.marcas.{m_name}.direcao")
        marcas[m_name] = Marca(
            name=m_name,
            posicao=pos,
            direcao=direction,
            descricao=str(m_obj.get("descricao", "")),
        )

    cameras_raw = _as_dict(data.get("cameras"), "manifest.cameras")
    if "aberto" not in cameras_raw:
        raise SetError("manifest.cameras deve incluir ao menos a câmera padrão 'aberto'.")
    cameras: dict[str, CameraPreset] = {}
    for c_name, c_val in cameras_raw.items():
        c_obj = _as_dict(c_val, f"manifest.cameras.{c_name}")
        pos = _as_vec3(c_obj.get("posicao"), f"manifest.cameras.{c_name}.posicao")
        alvo = _as_vec3(c_obj.get("alvo"), f"manifest.cameras.{c_name}.alvo")
        lens = _as_float(c_obj.get("lens", 36.0), f"manifest.cameras.{c_name}.lens")
        validate_camera_point(pos, lens, limites, f"manifest.cameras.{c_name}")
        cameras[c_name] = CameraPreset(name=c_name, posicao=pos, alvo=alvo, lens=lens)

    presets_raw = _as_dict(data.get("presets_luz"), "manifest.presets_luz")
    if not presets_raw:
        raise SetError("manifest.presets_luz precisa definir ao menos um preset.")
    presets_luz = {k: _as_dict(v, f"manifest.presets_luz.{k}") for k, v in presets_raw.items()}
    luz_padrao = data.get("luz_padrao", next(iter(presets_luz)))
    if not isinstance(luz_padrao, str) or luz_padrao not in presets_luz:
        raise SetError(f"manifest.luz_padrao '{luz_padrao}' não existe em presets_luz.")

    variacoes: dict[str, dict[str, Any]] = {}
    if "variacoes" in data and data["variacoes"] is not None:
        vars_raw = _as_dict(data["variacoes"], "manifest.variacoes")
        for v_name, v_val in vars_raw.items():
            v_obj = _as_dict(v_val, f"manifest.variacoes.{v_name}")
            pal_ov = _as_dict(v_obj.get("paleta", {}), f"manifest.variacoes.{v_name}.paleta")
            for pk, pv in pal_ov.items():
                if pk == "ink":
                    if not isinstance(pv, str) or not pv.strip():
                        raise SetError(f"manifest.variacoes.{v_name}.paleta.ink deve ser hex string.")
                elif not isinstance(pv, list) or len(pv) != 3 or any(not isinstance(c, str) for c in pv):
                    raise SetError(f"manifest.variacoes.{v_name}.paleta.{pk} deve ser [sombra, meio, brilho].")
            props_op = v_obj.get("props_opcionais", [])
            if not isinstance(props_op, list) or any(not isinstance(p, str) or not p.strip() for p in props_op):
                raise SetError(f"manifest.variacoes.{v_name}.props_opcionais deve ser lista de strings.")
            variacoes[v_name] = {
                "label": str(v_obj.get("label", v_name)),
                "paleta": pal_ov,
                "props_opcionais": [p.strip() for p in props_op],
            }

    preview_candidate = directory / "preview.jpg"
    preview_path = preview_candidate if preview_candidate.is_file() else None

    return SetManifest(
        version=version,
        name=name.strip(),
        description=description,
        license=license_name,
        set_dir=directory,
        builder_kind=builder_kind,
        builder_path=builder_path,
        tags=tags,
        paleta=paleta,
        marcas=marcas,
        cameras=cameras,
        limites_camera=limites,
        luz_padrao=luz_padrao,
        presets_luz=presets_luz,
        preview_path=preview_path,
        variacoes=variacoes,
        colisoes=validate_collision_boxes(data.get("colisoes", []), "manifest.colisoes"),
    )
