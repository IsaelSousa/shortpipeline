"""Schema e validação de roteiros JSON do motor Cena 3D."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from engine25d.scene import SceneError, load_scene_data

from .camera import CAMERA_MOVEMENTS
from .sets import SetError, SetManifest, load_set_manifest, resolve_set_dir, validate_camera_point, validate_collision_boxes

PROCEDURAL_MODELS = (
    "caneca", "lanterna", "livro", "caixa", "celular", "garrafa", "vaso",
    "bolsa", "lencol_dobrado", "cadeira", "chave",
)
HAND_ANCHORS = ("left_hand", "right_hand", "hand")
CHARACTER_VIEWS = ("auto", "front", "three_quarter", "profile", "back")


class Scene3DError(ValueError):
    """Erro de validação no JSON de cena 3D."""


@dataclass(frozen=True)
class CameraShot:
    inicio: float
    fim: float
    preset: str | None
    posicao: tuple[float, float, float]
    alvo: tuple[float, float, float]
    lens: float
    movimento: str
    intensidade: float
    angulo_graus: float
    deslocamento: tuple[float, float, float] | None
    alvo_personagem: str | None
    posicao_final: tuple[float, float, float] | None
    alvo_final: tuple[float, float, float] | None
    dof: bool = True
    fstop: float | None = None
    luz: str | None = None
    iluminacao: dict[str, Any] | None = None


@dataclass(frozen=True)
class CharacterActionSpec:
    tempo: float
    acao: str
    duracao: float | None
    intensidade: float


@dataclass(frozen=True)
class CharacterMoveSpec:
    inicio: float
    fim: float
    marca: str | None
    destino: tuple[float, float, float]


@dataclass(frozen=True)
class CharacterGazeSpec:
    inicio: float
    fim: float
    alvo: str


@dataclass(frozen=True)
class CharacterSpec:
    id: str
    marca: str | None
    posicao: tuple[float, float, float]
    direcao: tuple[float, float, float]
    style: dict[str, Any]
    pose: str
    acoes: tuple[CharacterActionSpec, ...]
    movimentos: tuple[CharacterMoveSpec, ...]
    view: str = "auto"
    olhar: tuple[CharacterGazeSpec, ...] = ()
    estatico: bool = False
    inicio: float | None = None
    fim: float | None = None


@dataclass(frozen=True)
class PropAttachment:
    tipo: str  # "marca" | "mao"
    marca: str | None
    posicao: tuple[float, float, float]
    personagem: str | None
    mao: str | None
    offset: tuple[float, float, float]
    rotacao_graus: tuple[float, float, float]


@dataclass(frozen=True)
class PropSpec:
    id: str
    tipo: str  # "procedural" | "gltf"
    modelo: str | None
    arquivo: Path | None
    anexo: PropAttachment
    cor: str
    escala: float
    emissivo: bool
    luz_ativa: bool
    inicio: float | None = None  # visible from this time (s); None = scene start
    fim: float | None = None  # hidden after this time (s); None = scene end
    luz_cor: str | None = None
    luz_energia: float | None = None
    animacao: tuple[dict[str, Any], ...] = ()
    dados: dict[str, Any] | None = None


@dataclass(frozen=True)
class SceneSpec:
    id: str
    set_name: str
    set_dir: Path
    manifest: SetManifest
    luz: str
    duracao: float
    cameras: tuple[CameraShot, ...]
    personagens: tuple[CharacterSpec, ...]
    objetos: tuple[PropSpec, ...]
    raw_dict: dict[str, Any]
    audio: Path | None = None
    variacao: str | None = None
    word_timings: tuple[dict[str, Any], ...] = ()
    iluminacao: dict[str, Any] | None = None


@dataclass(frozen=True)
class ProjectSpec:
    version: int
    titulo: str
    width: int
    height: int
    fps: int
    cenas: tuple[SceneSpec, ...]


def _obj(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise Scene3DError(f"{label} deve ser um objeto.")
    return value


def _num(value: Any, label: str, lo: float = -1e6, hi: float = 1e6) -> float:
    if type(value) not in (int, float) or not math.isfinite(float(value)):
        raise Scene3DError(f"{label} deve ser um número válido.")
    val = float(value)
    if not lo <= val <= hi:
        raise Scene3DError(f"{label}={val} fora do intervalo [{lo}, {hi}].")
    return val


def _int(value: Any, label: str, lo: int, hi: int) -> int:
    if type(value) is not int or not lo <= value <= hi:
        raise Scene3DError(f"{label} deve ser um inteiro entre {lo} e {hi}.")
    return value


def _vec3(value: Any, label: str, *, default_z: float = 0.0) -> tuple[float, float, float]:
    if not isinstance(value, list) or len(value) not in (2, 3):
        raise Scene3DError(f"{label} deve ter 2 ou 3 números.")
    coords = [_num(v, label) for v in value]
    if len(coords) == 2:
        coords.append(default_z)
    return (coords[0], coords[1], coords[2])


def _parse_cameras(raw_cams: Any, duracao: float, manifest: SetManifest, label: str) -> tuple[CameraShot, ...]:
    if not isinstance(raw_cams, list) or not raw_cams:
        raise Scene3DError(f"{label}.cameras deve ser uma lista não vazia.")

    shots: list[CameraShot] = []
    for idx, entry in enumerate(raw_cams):
        clabel = f"{label}.cameras[{idx}]"
        c = _obj(entry, clabel)
        inicio = _num(c.get("inicio", c.get("tempo", 0.0 if idx == 0 else None)), f"{clabel}.inicio", 0.0, duracao)
        if "fim" in c:
            fim = _num(c["fim"], f"{clabel}.fim", 0.0, duracao)
        elif "duracao" in c:
            fim = min(duracao, inicio + _num(c["duracao"], f"{clabel}.duracao", 0.05, duracao))
        elif idx + 1 < len(raw_cams):
            next_c = _obj(raw_cams[idx + 1], f"{label}.cameras[{idx + 1}]")
            fim = _num(next_c.get("inicio", next_c.get("tempo")), f"{label}.cameras[{idx + 1}].inicio", 0.0, duracao)
        else:
            fim = duracao
        if fim <= inicio:
            raise Scene3DError(f"{clabel}: fim ({fim}) deve ser maior que inicio ({inicio}).")
        if shots and inicio < shots[-1].fim - 1e-6:
            raise Scene3DError(f"{clabel}: inicio ({inicio}) sobrepõe câmera anterior (fim={shots[-1].fim}).")

        preset_name = c.get("preset")
        if preset_name is not None:
            if not isinstance(preset_name, str) or preset_name not in manifest.cameras:
                avail = ", ".join(sorted(manifest.cameras))
                raise Scene3DError(f"{clabel}.preset '{preset_name}' não existe no set '{manifest.name}' ({avail}).")
            preset = manifest.cameras[preset_name]
            posicao = _vec3(c["posicao"], f"{clabel}.posicao") if "posicao" in c else preset.posicao
            alvo = _vec3(c["alvo"], f"{clabel}.alvo") if "alvo" in c else preset.alvo
            lens = _num(c.get("lens", preset.lens), f"{clabel}.lens", 10.0, 200.0)
        else:
            if "posicao" not in c or "alvo" not in c:
                raise Scene3DError(f"{clabel} precisa de 'preset' ou de 'posicao' e 'alvo'.")
            posicao = _vec3(c["posicao"], f"{clabel}.posicao")
            alvo = _vec3(c["alvo"], f"{clabel}.alvo")
            lens = _num(c.get("lens", 36.0), f"{clabel}.lens", 10.0, 200.0)

        try:
            validate_camera_point(posicao, lens, manifest.limites_camera, clabel)
        except SetError as exc:
            raise Scene3DError(str(exc)) from exc

        movimento = c.get("movimento", "fixa")
        if not isinstance(movimento, str) or movimento not in CAMERA_MOVEMENTS:
            raise Scene3DError(
                f"{clabel}.movimento inválido ('{movimento}'). Use: {', '.join(sorted(CAMERA_MOVEMENTS))}."
            )

        posicao_final = _vec3(c["posicao_final"], f"{clabel}.posicao_final") if "posicao_final" in c else None
        if posicao_final is not None:
            try:
                validate_camera_point(posicao_final, lens, manifest.limites_camera, f"{clabel}.posicao_final")
            except SetError as exc:
                raise Scene3DError(str(exc)) from exc
        alvo_final = _vec3(c["alvo_final"], f"{clabel}.alvo_final") if "alvo_final" in c else None
        deslocamento = _vec3(c["deslocamento"], f"{clabel}.deslocamento") if "deslocamento" in c else None
        intensidade = _num(c.get("intensidade", c.get("fator", 0.35)), f"{clabel}.intensidade", 0.0, 2.0)
        max_orbit_deg = 360.0 if movimento == "orbita" else 45.0
        angulo_graus = _num(c.get("angulo_graus", 18.0), f"{clabel}.angulo_graus", -max_orbit_deg, max_orbit_deg)
        alvo_personagem = c.get("alvo_personagem")
        if movimento == "segue" and (not isinstance(alvo_personagem, str) or not alvo_personagem.strip()):
            raise Scene3DError(f"{clabel}: movimento 'segue' exige 'alvo_personagem'.")
        dof = c.get("dof", True)
        if type(dof) is not bool:
            raise Scene3DError(f"{clabel}.dof deve ser booleano.")
        fstop = _num(c["fstop"], f"{clabel}.fstop", 1.0, 22.0) if c.get("fstop") is not None else None
        shot_luz = c.get("luz")
        if shot_luz is not None:
            if not isinstance(shot_luz, str) or shot_luz not in manifest.presets_luz:
                avail = ", ".join(sorted(manifest.presets_luz))
                raise Scene3DError(f"{clabel}.luz '{shot_luz}' não existe no set '{manifest.name}' ({avail}).")
        shot_ilum = dict(_obj(c["iluminacao"], f"{clabel}.iluminacao")) if c.get("iluminacao") is not None else None

        shots.append(
            CameraShot(
                inicio=inicio,
                fim=fim,
                preset=preset_name,
                posicao=posicao,
                alvo=alvo,
                lens=lens,
                movimento=movimento,
                intensidade=intensidade,
                angulo_graus=angulo_graus,
                deslocamento=deslocamento,
                alvo_personagem=alvo_personagem.strip() if isinstance(alvo_personagem, str) and alvo_personagem.strip() else None,
                posicao_final=posicao_final,
                alvo_final=alvo_final,
                dof=dof,
                fstop=fstop,
                luz=shot_luz,
                iluminacao=shot_ilum,
            )
        )
    return tuple(shots)


def _validate_engine25d_character(char_spec: dict[str, Any], duracao: float, fps: int, label: str) -> None:
    """Valida style, pose e ações do personagem usando o próprio validador do engine25d."""
    style = dict(char_spec["style"])
    if style.get("view") == "auto":
        style.pop("view", None)
    layer = {
        "type": "character",
        "id": char_spec["id"],
        "x": 0,
        "y": 0,
        "scale": 1.0,
        "pose": char_spec["pose"],
        "still": bool(char_spec.get("estatico", False)),
        "style": style,
    }
    events = []
    for a in char_spec["acoes"]:
        action_val: dict[str, Any] = {"name": a["acao"], "strength": a["intensidade"]}
        if a["duracao"] is not None:
            action_val["duration"] = a["duracao"]
        events.append({"time": a["tempo"], "character": char_spec["id"], "action": action_val})
    scene_dict = {
        "width": 640,
        "height": 960,
        "fps": fps,
        "duration": duracao,
        "layers": [layer],
        "events": events,
    }
    try:
        load_scene_data(scene_dict, Path(__file__))
    except SceneError as exc:
        raise Scene3DError(f"{label} inválido no engine25d: {exc}") from exc


def _parse_characters(
    raw_chars: Any,
    shared_cast: dict[str, dict[str, Any]],
    duracao: float,
    fps: int,
    manifest: SetManifest,
    label: str,
) -> tuple[CharacterSpec, ...]:
    if not isinstance(raw_chars, list) or not raw_chars:
        raise Scene3DError(f"{label}.personagens deve ser uma lista não vazia.")

    chars: list[CharacterSpec] = []
    seen_ids: set[str] = set()
    for idx, entry in enumerate(raw_chars):
        plabel = f"{label}.personagens[{idx}]"
        p = _obj(entry, plabel)
        cid = p.get("id")
        if not isinstance(cid, str) or not cid.strip():
            raise Scene3DError(f"{plabel}.id é obrigatório.")
        cid = cid.strip()
        if cid in seen_ids:
            raise Scene3DError(f"{plabel}.id duplicado na cena: '{cid}'.")
        seen_ids.add(cid)

        marca_name = p.get("marca")
        if marca_name is not None:
            if not isinstance(marca_name, str) or marca_name not in manifest.marcas:
                avail = ", ".join(sorted(manifest.marcas))
                raise Scene3DError(f"{plabel}.marca '{marca_name}' não existe no set '{manifest.name}' ({avail}).")
            marca = manifest.marcas[marca_name]
            posicao = _vec3(p["posicao"], f"{plabel}.posicao") if "posicao" in p else marca.posicao
            direcao = _vec3(p["direcao"], f"{plabel}.direcao") if "direcao" in p else marca.direcao
        elif "posicao" in p:
            posicao = _vec3(p["posicao"], f"{plabel}.posicao")
            direcao = _vec3(p.get("direcao", [0.0, -1.0, 0.0]), f"{plabel}.direcao")
        else:
            raise Scene3DError(f"{plabel} precisa de 'marca' ou 'posicao'.")

        # Herda style do elenco compartilhado se omitido na cena
        base_cast = shared_cast.get(cid, {})
        style = dict(base_cast.get("style", {}))
        if "style" in p:
            style.update(_obj(p["style"], f"{plabel}.style"))
        if not style:
            raise Scene3DError(f"{plabel} precisa de 'style' (inline ou no elenco global).")
        style = {**style, "ground_shadow": False}

        view = p.get("view", style.get("view", base_cast.get("view", "auto")))
        if not isinstance(view, str) or view not in CHARACTER_VIEWS:
            raise Scene3DError(f"{plabel}.view inválido ('{view}'). Use: {', '.join(CHARACTER_VIEWS)}.")
        style.pop("view", None)

        pose = p.get("pose", base_cast.get("pose", "idle"))
        if not isinstance(pose, str) or pose not in ("idle", "guard", "sentado", "deitado"):
            raise Scene3DError(f"{plabel}.pose inválida ('{pose}'). Use 'idle', 'guard', 'sentado' ou 'deitado'.")

        raw_estatico = p.get("estatico", base_cast.get("estatico", False))
        if type(raw_estatico) is not bool:
            raise Scene3DError(f"{plabel}.estatico deve ser booleano.")
        estatico = raw_estatico

        c_inicio = _num(p["inicio"], f"{plabel}.inicio", 0.0, duracao) if p.get("inicio") is not None else None
        c_fim = _num(p["fim"], f"{plabel}.fim", 0.0, duracao) if p.get("fim") is not None else None
        if c_inicio is not None and c_fim is not None and c_fim <= c_inicio:
            raise Scene3DError(f"{plabel}.fim ({c_fim}) deve ser maior que inicio ({c_inicio}).")

        raw_actions = p.get("acoes", [])
        if not isinstance(raw_actions, list):
            raise Scene3DError(f"{plabel}.acoes deve ser uma lista.")
        acoes: list[CharacterActionSpec] = []
        raw_actions_dicts: list[dict[str, Any]] = []
        for aidx, act in enumerate(raw_actions):
            alabel = f"{plabel}.acoes[{aidx}]"
            a = _obj(act, alabel)
            tempo = _num(a.get("tempo", a.get("inicio", 0.0)), f"{alabel}.tempo", 0.0, duracao)
            acao = a.get("acao", a.get("nome"))
            if not isinstance(acao, str) or not acao.strip():
                raise Scene3DError(f"{alabel}.acao é obrigatório.")
            dur_act = _num(a["duracao"], f"{alabel}.duracao", 0.05, 60.0) if "duracao" in a else None
            intensidade = _num(a.get("intensidade", a.get("strength", 1.0)), f"{alabel}.intensidade", 0.0, 2.0)
            acoes.append(CharacterActionSpec(tempo=tempo, acao=acao.strip(), duracao=dur_act, intensidade=intensidade))
            raw_actions_dicts.append({"tempo": tempo, "acao": acao.strip(), "duracao": dur_act, "intensidade": intensidade})

        raw_moves = p.get("movimentos", [])
        if not isinstance(raw_moves, list):
            raise Scene3DError(f"{plabel}.movimentos deve ser uma lista.")
        movimentos: list[CharacterMoveSpec] = []
        for midx, mv in enumerate(raw_moves):
            mlabel = f"{plabel}.movimentos[{midx}]"
            m = _obj(mv, mlabel)
            m_ini = _num(m.get("inicio"), f"{mlabel}.inicio", 0.0, duracao)
            m_fim = _num(m.get("fim"), f"{mlabel}.fim", 0.0, duracao)
            if m_fim <= m_ini:
                raise Scene3DError(f"{mlabel}: fim ({m_fim}) deve ser maior que inicio ({m_ini}).")
            m_marca = m.get("marca")
            if m_marca is not None:
                if not isinstance(m_marca, str) or m_marca not in manifest.marcas:
                    raise Scene3DError(f"{mlabel}.marca '{m_marca}' não existe no set '{manifest.name}'.")
                destino = manifest.marcas[m_marca].posicao
            elif "destino" in m:
                destino = _vec3(m["destino"], f"{mlabel}.destino")
            else:
                raise Scene3DError(f"{mlabel} precisa de 'marca' ou 'destino'.")
            movimentos.append(CharacterMoveSpec(inicio=m_ini, fim=m_fim, marca=m_marca, destino=destino))

        raw_gaze = p.get("olhar")
        olhar: list[CharacterGazeSpec] = []
        if raw_gaze is not None:
            gaze_items = [raw_gaze] if isinstance(raw_gaze, dict) else raw_gaze
            if not isinstance(gaze_items, list):
                raise Scene3DError(f"{plabel}.olhar deve ser um objeto ou lista de objetos.")
            for gidx, g_entry in enumerate(gaze_items):
                glabel = f"{plabel}.olhar[{gidx}]"
                g = _obj(g_entry, glabel)
                g_alvo = g.get("alvo")
                if not isinstance(g_alvo, str) or not g_alvo.strip():
                    raise Scene3DError(f"{glabel}.alvo é obrigatório.")
                g_ini = _num(g.get("inicio", g.get("tempo", 0.0)), f"{glabel}.inicio", 0.0, duracao)
                if "fim" in g:
                    g_fim = _num(g["fim"], f"{glabel}.fim", 0.0, duracao)
                elif "duracao" in g:
                    g_fim = min(duracao, g_ini + _num(g["duracao"], f"{glabel}.duracao", 0.05, 600.0))
                else:
                    g_fim = duracao
                if g_fim <= g_ini:
                    raise Scene3DError(f"{glabel}: fim ({g_fim}) deve ser maior que inicio ({g_ini}).")
                olhar.append(CharacterGazeSpec(inicio=g_ini, fim=g_fim, alvo=g_alvo.strip()))

        _validate_engine25d_character(
            {"id": cid, "pose": pose, "estatico": estatico, "style": style, "acoes": raw_actions_dicts},
            duracao,
            fps,
            plabel,
        )

        chars.append(
            CharacterSpec(
                id=cid,
                marca=marca_name,
                posicao=posicao,
                direcao=direcao,
                style=style,
                pose=pose,
                acoes=tuple(acoes),
                movimentos=tuple(movimentos),
                view=view,
                olhar=tuple(olhar),
                estatico=estatico,
                inicio=c_inicio,
                fim=c_fim,
            )
        )
    return tuple(chars)


def _parse_prop_animation(raw: Any, label: str) -> tuple[dict[str, Any], ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise Scene3DError(f"{label} deve ser uma lista.")
    keys: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw):
        klabel = f"{label}[{idx}]"
        k = _obj(entry, klabel)
        key: dict[str, Any] = {"tempo": _num(k.get("tempo"), f"{klabel}.tempo", 0.0, 3600.0)}
        if keys and key["tempo"] <= keys[-1]["tempo"]:
            raise Scene3DError(f"{klabel}.tempo deve ser crescente.")
        for field in ("posicao", "rotacao_graus"):
            if k.get(field) is not None:
                key[field] = _vec3(k[field], f"{klabel}.{field}")
        if k.get("escala") is not None:
            esc = k["escala"]
            key["escala"] = _vec3(esc if isinstance(esc, list) else [esc] * 3, f"{klabel}.escala")
        keys.append(key)
    return tuple(keys)


def _parse_props(
    raw_props: Any,
    char_ids: set[str],
    manifest: SetManifest,
    base_dir: Path,
    label: str,
) -> tuple[PropSpec, ...]:
    if raw_props is None:
        return ()
    if not isinstance(raw_props, list):
        raise Scene3DError(f"{label}.objetos deve ser uma lista.")

    props: list[PropSpec] = []
    seen_ids: set[str] = set()
    for idx, entry in enumerate(raw_props):
        olabel = f"{label}.objetos[{idx}]"
        o = _obj(entry, olabel)
        oid = o.get("id")
        if not isinstance(oid, str) or not oid.strip():
            raise Scene3DError(f"{olabel}.id é obrigatório.")
        oid = oid.strip()
        if oid in seen_ids:
            raise Scene3DError(f"{olabel}.id duplicado: '{oid}'.")
        seen_ids.add(oid)

        tipo = o.get("tipo", "procedural")
        if tipo not in ("procedural", "gltf"):
            raise Scene3DError(f"{olabel}.tipo inválido ('{tipo}'). Use 'procedural' ou 'gltf'.")

        modelo = o.get("modelo")
        arquivo: Path | None = None
        if tipo == "procedural":
            if not isinstance(modelo, str) or modelo not in PROCEDURAL_MODELS:
                raise Scene3DError(
                    f"{olabel}.modelo '{modelo}' inválido. Disponíveis: {', '.join(PROCEDURAL_MODELS)}."
                )
        else:
            raw_file = o.get("arquivo")
            if not isinstance(raw_file, str) or not raw_file.strip():
                raise Scene3DError(f"{olabel}.arquivo é obrigatório para tipo 'gltf'.")
            candidate = Path(raw_file)
            arquivo = candidate if candidate.is_absolute() else (base_dir / candidate).resolve()
            if not arquivo.is_file():
                raise Scene3DError(f"{olabel}.arquivo não encontrado: {arquivo}")
            if arquivo.suffix.lower() not in (".glb", ".gltf"):
                raise Scene3DError(f"{olabel}.arquivo deve ser .glb ou .gltf.")

        anexo_raw = _obj(o.get("anexo"), f"{olabel}.anexo")
        anexo_tipo = anexo_raw.get("tipo")
        if anexo_tipo not in ("marca", "mao"):
            raise Scene3DError(f"{olabel}.anexo.tipo deve ser 'marca' ou 'mao'.")
        offset = _vec3(anexo_raw.get("offset", [0.0, 0.0, 0.0]), f"{olabel}.anexo.offset")
        rotacao_graus = _vec3(anexo_raw.get("rotacao_graus", [0.0, 0.0, 0.0]), f"{olabel}.anexo.rotacao_graus")

        if anexo_tipo == "marca":
            m_name = anexo_raw.get("marca")
            if m_name is not None:
                if not isinstance(m_name, str) or m_name not in manifest.marcas:
                    raise Scene3DError(f"{olabel}.anexo.marca '{m_name}' não existe no set '{manifest.name}'.")
                base_pos = manifest.marcas[m_name].posicao
            elif "posicao" in anexo_raw:
                base_pos = _vec3(anexo_raw["posicao"], f"{olabel}.anexo.posicao")
            else:
                raise Scene3DError(f"{olabel}.anexo (marca) precisa de 'marca' ou 'posicao'.")
            anexo = PropAttachment(
                tipo="marca",
                marca=m_name,
                posicao=(base_pos[0] + offset[0], base_pos[1] + offset[1], base_pos[2] + offset[2]),
                personagem=None,
                mao=None,
                offset=offset,
                rotacao_graus=rotacao_graus,
            )
        else:
            p_id = anexo_raw.get("personagem")
            if not isinstance(p_id, str) or p_id not in char_ids:
                raise Scene3DError(
                    f"{olabel}.anexo.personagem '{p_id}' não existe nesta cena ({', '.join(sorted(char_ids))})."
                )
            mao = anexo_raw.get("mao", "right_hand")
            if not isinstance(mao, str) or mao not in HAND_ANCHORS:
                raise Scene3DError(f"{olabel}.anexo.mao inválida ('{mao}'). Use {', '.join(HAND_ANCHORS)}.")
            anexo = PropAttachment(
                tipo="mao",
                marca=None,
                posicao=(0.0, 0.0, 0.0),
                personagem=p_id,
                mao=mao,
                offset=offset,
                rotacao_graus=rotacao_graus,
            )

        cor = str(o.get("cor", "#D65D45"))
        escala = _num(o.get("escala", 1.0), f"{olabel}.escala", 0.05, 20.0)
        emissivo = bool(o.get("emissivo", False))
        luz_ativa = bool(o.get("luz_ativa", modelo == "lanterna"))
        luz_cor = str(o["luz_cor"]).strip() if o.get("luz_cor") is not None else None
        luz_energia = _num(o["luz_energia"], f"{olabel}.luz_energia", 0.0, 10000.0) if o.get("luz_energia") is not None else None
        inicio = _num(o["inicio"], f"{olabel}.inicio", 0.0, 3600.0) if o.get("inicio") is not None else None
        fim = _num(o["fim"], f"{olabel}.fim", 0.0, 3600.0) if o.get("fim") is not None else None
        if inicio is not None and fim is not None and fim <= inicio:
            raise Scene3DError(f"{olabel}.fim deve ser maior que inicio.")
        dados = _obj(o["dados"], f"{olabel}.dados") if o.get("dados") is not None else None
        if dados is not None and "colisoes" in dados:
            try:
                validate_collision_boxes(dados["colisoes"], f"{olabel}.dados.colisoes", named=False)
            except SetError as exc:
                raise Scene3DError(str(exc)) from exc
        animacao = _parse_prop_animation(o.get("animacao"), f"{olabel}.animacao")
        if animacao and anexo_tipo != "marca":
            raise Scene3DError(f"{olabel}.animacao só vale para anexo 'marca'.")
        props.append(
            PropSpec(
                id=oid,
                tipo=tipo,
                modelo=modelo,
                arquivo=arquivo,
                anexo=anexo,
                cor=cor,
                escala=escala,
                emissivo=emissivo,
                luz_ativa=luz_ativa,
                inicio=inicio,
                fim=fim,
                luz_cor=luz_cor,
                luz_energia=luz_energia,
                animacao=animacao,
                dados=dados,
            )
        )
    return tuple(props)


def load_project_data(
    data: dict[str, Any],
    *,
    base_dir: Path | None = None,
    sets_root: Path | None = None,
) -> ProjectSpec:
    """Valida um dicionário de roteiro Cena 3D (1 ou N cenas)."""
    root = _obj(data, "projeto")
    base = (base_dir or Path.cwd()).resolve()

    version = _int(root.get("version", 1), "version", 1, 10)
    titulo = str(root.get("titulo", "Cena 3D"))
    width = _int(root.get("width", 1080), "width", 120, 4096)
    height = _int(root.get("height", 1920), "height", 120, 4096)
    fps = _int(root.get("fps", 30), "fps", 1, 120)

    shared_cast: dict[str, dict[str, Any]] = {}
    if "personagens" in root and "cenas" in root:
        cast_obj = _obj(root["personagens"], "personagens")
        for cid, cval in cast_obj.items():
            shared_cast[cid] = _obj(cval, f"personagens.{cid}")

    if "cenas" in root:
        raw_scenes = root["cenas"]
        if not isinstance(raw_scenes, list) or not raw_scenes:
            raise Scene3DError("cenas deve ser uma lista não vazia.")
    elif "set" in root:
        raw_scenes = [root]
    else:
        raise Scene3DError("JSON deve conter 'cenas' ou 'set'.")

    scenes: list[SceneSpec] = []
    seen_scene_ids: set[str] = set()
    for idx, raw_scene in enumerate(raw_scenes):
        slabel = f"cenas[{idx}]"
        s = _obj(raw_scene, slabel)
        try:
            validate_collision_boxes(s.get("colisoes", []), f"{slabel}.colisoes")
        except SetError as exc:
            raise Scene3DError(str(exc)) from exc
        sid = str(s.get("id", f"cena_{idx + 1:02d}")).strip() or f"cena_{idx + 1:02d}"
        if sid in seen_scene_ids:
            raise Scene3DError(f"{slabel}.id duplicado: '{sid}'.")
        seen_scene_ids.add(sid)

        set_ref = s.get("set")
        try:
            set_dir = resolve_set_dir(set_ref, base_dir=base, sets_root=sets_root)
            manifest = load_set_manifest(set_dir)
        except SetError as exc:
            raise Scene3DError(f"{slabel}.set inválido: {exc}") from exc

        luz = s.get("luz", manifest.luz_padrao)
        if not isinstance(luz, str) or luz not in manifest.presets_luz:
            avail = ", ".join(sorted(manifest.presets_luz))
            raise Scene3DError(f"{slabel}.luz '{luz}' não existe no set '{manifest.name}' ({avail}).")
        scene_ilum = dict(_obj(s["iluminacao"], f"{slabel}.iluminacao")) if s.get("iluminacao") is not None else None

        variacao = s.get("variacao")
        if variacao is not None:
            if not isinstance(variacao, str) or variacao not in manifest.variacoes:
                avail = ", ".join(sorted(manifest.variacoes)) or "(nenhuma)"
                raise Scene3DError(f"{slabel}.variacao '{variacao}' não existe no set '{manifest.name}' ({avail}).")

        duracao = _num(s.get("duracao"), f"{slabel}.duracao", 0.1, 600.0)
        cameras = _parse_cameras(s.get("cameras"), duracao, manifest, slabel)
        personagens = _parse_characters(s.get("personagens"), shared_cast, duracao, fps, manifest, slabel)
        char_ids = {c.id for c in personagens}
        objetos = _parse_props(s.get("objetos"), char_ids, manifest, base, slabel)
        prop_ids = {o.id for o in objetos}

        for shot in cameras:
            if shot.movimento == "segue" and shot.alvo_personagem not in char_ids:
                raise Scene3DError(
                    f"{slabel}: câmera 'segue' referencia personagem inexistente '{shot.alvo_personagem}'."
                )
            if shot.alvo_personagem is not None and shot.alvo_personagem not in (char_ids | prop_ids):
                raise Scene3DError(
                    f"{slabel}: câmera referencia alvo_personagem inexistente '{shot.alvo_personagem}'."
                )

        for ch in personagens:
            valid_gaze = (char_ids - {ch.id}) | prop_ids | set(manifest.marcas) | {"camera"}
            for g in ch.olhar:
                if g.alvo == ch.id:
                    raise Scene3DError(f"{slabel}.personagens[{ch.id}].olhar: personagem não pode olhar para si mesmo.")
                if g.alvo not in valid_gaze:
                    raise Scene3DError(
                        f"{slabel}.personagens[{ch.id}].olhar: alvo '{g.alvo}' não existe na cena."
                    )

        raw_timings = s.get("word_timings", s.get("timings", s.get("palavras")))
        word_timings: list[dict[str, Any]] = []
        if raw_timings is not None:
            if not isinstance(raw_timings, list):
                raise Scene3DError(f"{slabel}.timings deve ser uma lista de palavras.")
            for widx, w in enumerate(raw_timings):
                w_obj = _obj(w, f"{slabel}.timings[{widx}]")
                w_st = _num(w_obj.get("start"), f"{slabel}.timings[{widx}].start", 0.0, duracao + 5.0)
                w_en = _num(w_obj.get("end"), f"{slabel}.timings[{widx}].end", 0.0, duracao + 5.0)
                word_timings.append({"text": str(w_obj.get("text", "")), "start": w_st, "end": max(w_st, w_en)})

        raw_audio = s.get("audio")
        audio_path: Path | None = None
        if raw_audio is not None:
            if not isinstance(raw_audio, str) or not raw_audio.strip():
                raise Scene3DError(f"{slabel}.audio deve ser um caminho válido.")
            cand = Path(raw_audio)
            audio_path = cand if cand.is_absolute() else (base / cand).resolve()
            if not audio_path.is_file():
                raise Scene3DError(f"{slabel}.audio não encontrado: {audio_path}")

        scenes.append(
            SceneSpec(
                id=sid,
                set_name=manifest.name,
                set_dir=set_dir,
                manifest=manifest,
                luz=luz,
                duracao=duracao,
                cameras=cameras,
                personagens=personagens,
                objetos=objetos,
                raw_dict=s,
                audio=audio_path,
                variacao=variacao,
                word_timings=tuple(word_timings),
                iluminacao=scene_ilum,
            )
        )

    return ProjectSpec(
        version=version,
        titulo=titulo,
        width=width,
        height=height,
        fps=fps,
        cenas=tuple(scenes),
    )


def load_project_spec(
    path: str | Path,
    *,
    sets_root: Path | None = None,
) -> ProjectSpec:
    """Lê e valida um arquivo JSON de cena 3D."""
    p = Path(path).resolve()
    if not p.is_file():
        raise Scene3DError(f"Arquivo de cena não encontrado: {p}")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise Scene3DError(f"Erro ao ler JSON {p}: {exc}") from exc
    return load_project_data(data, base_dir=p.parent, sets_root=sets_root)
