"""Geração procedural de sets 3D via LLM para staging, validação e preview no Blender."""
from __future__ import annotations

import ast
import asyncio
import json
import re
import shutil
import subprocess
import threading
import time
import unicodedata
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

from .. import config
from ..providers import ProviderError, llm, resolve_bin
from .pipeline import render_set_preview
from . import sets as sets_mod
from .sets import SetError, SetManifest, discover_sets, load_set_manifest

AskFn = Callable[[str], Awaitable[str]]
RenderPreviewFn = Callable[..., Path]

MAX_REPAIR_ROUNDS = 2
_VALID_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")
_STOPWORDS = {
    "um", "uma", "uns", "umas", "o", "a", "os", "as",
    "de", "da", "do", "das", "dos", "em", "no", "na", "nos", "nas",
    "com", "para", "por", "e", "ou", "ao", "aos",
    "the", "an", "of", "with", "in", "on", "at", "and",
}


class SetConflictError(SetError):
    """Conflito de nome ao criar ou aprovar um set 3D."""


def default_staging_dir() -> Path:
    """Diretório padrão de rascunhos de sets (data/sets_staging)."""
    return config.DATA_DIR / "sets_staging"


def validate_set_slug(name: str) -> str:
    """Valida um identificador seguro de set (sem traversal)."""
    cleaned = str(name or "").strip()
    if not cleaned or not _VALID_SLUG_RE.match(cleaned) or ".." in cleaned:
        raise SetError(f"Nome de set inválido: '{name}'.")
    return cleaned


def _ascii_tokens(text: str) -> list[str]:
    norm = unicodedata.normalize("NFKD", text)
    ascii_only = "".join(ch for ch in norm if not unicodedata.combining(ch)).lower()
    return re.findall(r"[a-z0-9]+", ascii_only)


def sanitize_set_name(
    nome: str | None,
    descricao: str,
    *,
    existing_names: set[str] | None = None,
) -> str:
    """Normaliza `nome` ou gera um slug a partir de `descricao`."""
    explicit = str(nome or "").strip()
    if explicit:
        tokens = _ascii_tokens(explicit)
        if not tokens:
            raise SetError("Nome de set inválido: use letras ou números.")
        slug = "_".join(tokens)[:48].strip("_")
        if slug[0].isdigit():
            slug = f"set_{slug}"[:48]
        return validate_set_slug(slug)

    tokens = _ascii_tokens(descricao)
    meaningful = [t for t in tokens if t not in _STOPWORDS]
    chosen = (meaningful or tokens)[:4]
    if not chosen:
        raise SetError("Descrição precisa conter palavras válidas para gerar o nome do set.")
    base = "_".join(chosen)[:40].strip("_") or "novo_set"
    if base[0].isdigit():
        base = f"set_{base}"[:40]

    used = existing_names or set()
    candidate = base
    idx = 2
    while candidate in used:
        suffix = f"_{idx}"
        candidate = f"{base[: 48 - len(suffix)]}{suffix}"
        idx += 1
    return validate_set_slug(candidate)


def pick_few_shot_examples(
    sets_root: Path | None = None,
    *,
    preferred: tuple[str, ...] = ("quarto", "cozinha"),
    limit: int = 2,
) -> list[tuple[str, str, str]]:
    """Carrega até 2 sets existentes (manifest.json + build_set.py) para few-shot."""
    root = sets_root or sets_mod.DEFAULT_SETS_DIR
    available = discover_sets(root)
    ordered: list[str] = [s for s in preferred if s in available]
    for s in available:
        if s not in ordered:
            ordered.append(s)

    examples: list[tuple[str, str, str]] = []
    for name in ordered:
        if len(examples) >= limit:
            break
        sdir = root / name
        manifest_file = sdir / "manifest.json"
        script_file = sdir / "build_set.py"
        if manifest_file.is_file() and script_file.is_file():
            examples.append(
                (
                    name,
                    manifest_file.read_text(encoding="utf-8"),
                    script_file.read_text(encoding="utf-8"),
                )
            )
    return examples


def _extract_code_blocks(raw: str, languages: tuple[str, ...]) -> list[str]:
    lang_alt = "|".join(re.escape(l) for l in languages)
    pattern = re.compile(rf"```(?:{lang_alt})\s*\n(.*?)```", re.S | re.I)
    return [m.group(1).strip() for m in pattern.finditer(raw) if m.group(1).strip()]


def parse_generated_set_files(raw: str) -> tuple[dict[str, Any], str]:
    """Extrai (manifest_dict, build_set_py) da resposta textual da IA."""
    text = str(raw or "").strip()
    if not text:
        raise SetError("Resposta vazia da IA.")

    json_blocks = _extract_code_blocks(text, ("json",))
    py_blocks = _extract_code_blocks(text, ("python", "py"))

    manifest_dict: dict[str, Any] | None = None
    script_code: str | None = None

    for block in json_blocks:
        try:
            obj = json.loads(block)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            if "manifest" in obj and isinstance(obj["manifest"], dict) and (
                "build_set_py" in obj or "build_set" in obj or "script_code" in obj
            ):
                manifest_dict = obj["manifest"]
                script_code = str(obj.get("build_set_py") or obj.get("build_set") or obj.get("script_code") or "").strip()
                break
            if any(k in obj for k in ("presets_luz", "cameras", "marcas", "paleta")):
                manifest_dict = obj
                break

    if script_code is None and py_blocks:
        script_code = next((b for b in py_blocks if "def build_set" in b), py_blocks[0])

    # Fallback se a IA retornou um único JSON sem cercas (ou sem bloco python separado)
    if manifest_dict is None:
        start = text.find("{")
        if start >= 0:
            try:
                obj, _ = json.JSONDecoder().raw_decode(text[start:])
                if isinstance(obj, dict):
                    if "manifest" in obj and isinstance(obj["manifest"], dict):
                        manifest_dict = obj["manifest"]
                        if script_code is None:
                            script_code = str(
                                obj.get("build_set_py") or obj.get("build_set") or obj.get("script_code") or ""
                            ).strip() or None
                    elif any(k in obj for k in ("presets_luz", "cameras", "marcas")):
                        manifest_dict = obj
            except json.JSONDecodeError:
                pass

    if manifest_dict is None:
        raise SetError("Resposta da IA não contém um manifest.json válido em bloco ```json.")
    if not script_code:
        raise SetError("Resposta da IA não contém o código build_set.py em bloco ```python.")
    return manifest_dict, script_code


def normalize_generated_manifest(raw_manifest: dict[str, Any], name: str) -> dict[str, Any]:
    """Ajusta metadados fixos do manifesto mantendo a estrutura definida pela IA."""
    out = dict(raw_manifest)
    out["version"] = 1
    out["name"] = name
    out["script"] = "build_set.py"
    out.pop("blend", None)
    if not str(out.get("license") or "").strip():
        out["license"] = "CC0 / procedural"
    paleta = out.get("paleta")
    if isinstance(paleta, dict) and not paleta.get("ink"):
        out["paleta"] = {**paleta, "ink": "#271f33"}
    return out


def validate_generated_set(set_dir: Path, expected_name: str) -> SetManifest:
    """Valida manifesto com o loader oficial + convenções de sets Cena 3D e sintaxe Python."""
    manifest = load_set_manifest(set_dir)
    if manifest.name != expected_name:
        raise SetError(f"manifest.name '{manifest.name}' deve ser '{expected_name}'.")
    if manifest.builder_kind != "script":
        raise SetError("Set procedural gerado deve usar 'script': 'build_set.py'.")

    missing_lights = {"dia", "entardecer", "noite"} - set(manifest.presets_luz)
    if missing_lights:
        raise SetError(
            f"manifest.presets_luz deve incluir 'dia', 'entardecer' e 'noite' (faltando: {sorted(missing_lights)})."
        )
    if len(manifest.cameras) < 4:
        raise SetError(
            f"manifest.cameras deve ter ao menos 4 câmeras (encontradas: {len(manifest.cameras)})."
        )
    if len(manifest.marcas) < 2:
        raise SetError(
            f"manifest.marcas deve ter ao menos 2 marcas no chão (encontradas: {len(manifest.marcas)})."
        )
    if len(manifest.variacoes) < 2 or "padrao" not in manifest.variacoes:
        raise SetError("manifest.variacoes deve incluir 'padrao' e ao menos 1 variação alternativa.")

    for pk, pv in manifest.paleta.items():
        if pk == "ink":
            if not isinstance(pv, str) or not _HEX_COLOR_RE.match(pv.strip()):
                raise SetError(f"manifest.paleta.ink inválido: {pv!r}")
        else:
            if not isinstance(pv, list) or len(pv) != 3 or any(
                not isinstance(c, str) or not _HEX_COLOR_RE.match(c.strip()) for c in pv
            ):
                raise SetError(f"manifest.paleta.{pk} deve ser [sombra_hex, meio_hex, brilho_hex].")

    script_text = manifest.builder_path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(script_text, filename=str(manifest.builder_path))
    except SyntaxError as exc:
        raise SetError(f"Erro de sintaxe em build_set.py (linha {exc.lineno}): {exc.msg}") from exc

    has_build_set = any(
        isinstance(node, ast.FunctionDef) and node.name == "build_set"
        for node in tree.body
    )
    if not has_build_set:
        raise SetError("build_set.py precisa definir a função de topo `build_set(helpers, *, preset_cfg, paleta, optional_props=())`.")

    return manifest


def _format_examples(examples: list[tuple[str, str, str]]) -> str:
    if not examples:
        return "(sem exemplos locais disponíveis)"
    parts: list[str] = []
    for ex_name, manifest_txt, script_txt in examples:
        parts.append(
            f"### Exemplo existente: `{ex_name}`\n"
            f"#### {ex_name}/manifest.json\n```json\n{manifest_txt.strip()}\n```\n"
            f"#### {ex_name}/build_set.py\n```python\n{script_txt.strip()}\n```"
        )
    return "\n\n".join(parts)


_HELPERS_DOC = """API do parâmetro `helpers` (`SetHelpers` do motor Cena 3D, Blender 5.3):
- `helpers.math`, `helpers.bpy`, `helpers.bmesh`, `helpers.Vector`, `helpers.Euler`, `helpers.hex_to_linear(hex)`
- `helpers.make_toon_material(name, shadow_hex, mid_hex, high_hex, stops=(0.16, 0.19, 0.54, 0.58))`
- `helpers.make_emissive_material(name, color_hex, strength=1.5)`
- `helpers.make_box(name, size, location, material, *, bevel=0.012, rotation=(0.0, 0.0, 0.0), outline=True, outline_thickness=0.010, cast_shadow=True)`
- `helpers.make_cylinder(name, radius1, radius2, depth, location, material, *, segments=24, rotation=(0.0, 0.0, 0.0), cap_ends=True, outline=True, outline_thickness=0.010, cast_shadow=True)`
- `helpers.make_sphere(name, radius, location, material, *, segments=20, rings=12, outline=True, outline_thickness=0.008, cast_shadow=True)`
  (ATENÇÃO: `make_sphere` NÃO aceita `rotation` nem `bevel`; `make_cylinder` NÃO aceita `bevel`.)"""


def build_generation_prompt(
    descricao: str,
    name: str,
    *,
    examples: list[tuple[str, str, str]],
) -> str:
    """Monta o prompt de geração de manifest.json + build_set.py com few-shot examples."""
    ex_block = _format_examples(examples)
    return f"""Você é um artista técnico especialista em Blender 5.3 procedural e no motor Cena 3D do ShortPipeline.
Crie um NOVO set 3D chamado `{name}` a partir desta descrição:
"{descricao}"

REGRAS ESTRITAS DO SET CENA 3D:
1. Sistema de coordenadas (enquadramento vertical 9:16):
   - O topo do piso fica em `z = 0.0` (ex.: caixa do chão com altura `0.12` centrada em `z = -0.06`, `outline=False`).
   - Personagens têm ~1.6m de altura e ficam em pé sobre `z = 0.0` nas `marcas` (normalmente entre `x` em `[-1.1, 1.1]` e `y` em `[-0.8, 0.6]`), olhando para a câmera (`-Y`, ex.: `direcao: [0.0, -1.0, 0.0]`). Mantenha o espaço ao redor de cada marca livre de móveis altos para não atravessar personagens!
   - As câmeras ficam em `Y` negativo (`y` entre `-1.4` e `-4.8`) olhando para `+Y`. NUNCA coloque parede frontal em `Y` negativo bloqueando as câmeras!
   - Paredes laterais (se houver) ficam fora da área útil (ex.: `x ≈ -1.8` / `+1.8`), parede de fundo em `y ≈ +1.9` a `+2.4`, e teto (se houver) em `z >= 3.3` — sempre ACIMA da câmera `de_cima` (ex.: `de_cima` em `z ≈ 2.75`) para o teto não tampar a visão de cima!
2. `manifest.json`:
   - Campos obrigatórios: `"version": 1`, `"name": "{name}"`, `"description"`, `"license": "CC0 / procedural"`, `"script": "build_set.py"`, `"tags"` (lista não vazia).
   - `"paleta"`: dicionário com `"ink": "#271f33"` e cores em 3 tons `[sombra_hex, meio_hex, brilho_hex]` usadas pelo `build_set.py`.
   - `"variacoes"`: incluir `"padrao"` (com `"paleta": {{}}`, `"props_opcionais": []`) e pelo menos mais 1–2 variações temáticas com overrides de paleta e `"props_opcionais"` implementados em `build_set.py`.
   - `"marcas"`: pelo menos 3 marcas no chão (`z: 0.0`), incluindo `"centro"`, com `direcao` não-nula e `descricao` clara.
   - `"cameras"`: pelo menos 4 câmeras (obrigatório ter `"aberto"`, `"dois"`, `"de_cima"`, e ao menos 1 `"close_<marca>"`). TODAS as câmeras devem estar estritamente dentro de `"limites_camera"`.
   - `"limites_camera"`: `{{"x": [min, max], "y": [min, max], "z": [min, max], "lens": [24.0, 85.0]}}`.
   - `"luz_padrao"`: `"dia"` (ou `"noite"` se fizer sentido para a descrição).
   - `"presets_luz"`: OBRIGATÓRIO definir os 3 presets `"dia"`, `"entardecer"` e `"noite"`, cada um com `"world_color"`, `"world_strength"`, `"sun"`, `"lights"`, `"emissive"` e `"character_lighting"`.
3. `build_set.py`:
   - Assinatura exata: `def build_set(helpers, *, preset_cfg: dict, paleta: dict, optional_props: tuple[str, ...] | list[str] = ()) -> None:`
   - Use apenas `helpers.*` e `math` (não faça `import bpy` nem `import mathutils` no módulo).
   - Use `helpers.make_toon_material(...)` com `*paleta["chave"]` e `helpers.make_emissive_material(...)` lendo `preset_cfg.get("emissive", {{}}).get(...)` com valores padrão seguros.
   - Crie geometria rica, coerente e reconhecível para "{descricao}" usando `make_box`, `make_cylinder` e `make_sphere` com `bevel` e `outline`/`outline_thickness` consistentes (sem outline no piso plano/paredes de fundo).
   - Implemente os `optional_props` das variações dentro de `if "<prop>" in opt_set:`.

{_HELPERS_DOC}

EXEMPLOS REAIS DE SETS DO PROJETO (siga exatamente o mesmo estilo e nível de detalhe):

{ex_block}

FORMATO DA RESPOSTA:
Responda com EXATAMENTE dois blocos de código nesta ordem: primeiro ```json para `manifest.json`, depois ```python para `build_set.py`. Não inclua outros blocos nem explicações longas."""


def build_repair_prompt(
    *,
    descricao: str,
    name: str,
    error_text: str,
    manifest_text: str,
    script_text: str,
) -> str:
    """Monta prompt de reparo com o erro/traceback do Blender ou da validação."""
    return f"""O set 3D `{name}` ("{descricao}") falhou na validação ou na renderização headless no Blender 5.3.

ERRO / TRACEBACK:
```
{error_text[-4000:]}
```

{_HELPERS_DOC}

REGRAS IMPORTANTES:
- `manifest.json` deve ter `"name": "{name}"`, `"script": "build_set.py"`, 3 presets em `"presets_luz"` (`"dia"`, `"entardecer"`, `"noite"`), `>= 4` câmeras (incluindo `"aberto"`) dentro de `"limites_camera"`, `>= 2` marcas, `"variacoes"` com `"padrao"` + alternativa, e cores `[sombra, meio, brilho]`.
- `build_set.py` deve definir `def build_set(helpers, *, preset_cfg: dict, paleta: dict, optional_props: tuple[str, ...] | list[str] = ()) -> None:` e rodar sem erros no Blender 5.3.

`manifest.json` ATUAL:
```json
{manifest_text[:12000]}
```

`build_set.py` ATUAL:
```python
{script_text[:12000]}
```

Corrija o problema e responda com EXATAMENTE dois blocos: ```json (manifest.json completo) e ```python (build_set.py completo)."""


def resolve_llm_attempts(cfg: dict[str, Any] | None = None) -> list[tuple[str, str]]:
    """Lista pares (provider, model) configurados no projeto para chamadas de LLM."""
    cfg = cfg or config.load()
    attempts: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def _add(provider: Any, model: Any) -> None:
        p = str(provider or "").strip()
        m = str(model or "").strip()
        if p in llm.PROVIDERS and (p, m) not in seen:
            seen.add((p, m))
            attempts.append((p, m))

    channels = cfg.get("channels") or {}
    ordered_channels = sorted(channels.values(), key=lambda c: (0 if c.get("enabled", True) else 1))
    for ch in ordered_channels:
        models = ch.get("models") or {}
        for stage_key in ("roteiro", "critica", "ideia", "selecao"):
            entry = models.get(stage_key) or {}
            _add(entry.get("provider"), entry.get("model"))
            _add(entry.get("fallback_provider"), entry.get("fallback_model"))

    for prov in ("claude", "codex", "agy"):
        _add(prov, "")
    return attempts


def has_configured_llm(cfg: dict[str, Any] | None = None) -> bool:
    """Retorna True se há pelo menos um provedor LLM com CLI disponível no sistema."""
    cfg = cfg or config.load()
    providers_cfg = cfg.get("providers") or {}
    for prov, _ in resolve_llm_attempts(cfg):
        bin_name = (providers_cfg.get(prov) or {}).get("bin") or prov
        try:
            resolve_bin(bin_name)
            return True
        except ProviderError:
            continue
    return False


async def ask_configured_llm(prompt: str, *, cfg: dict[str, Any] | None = None, timeout: int | None = None) -> str:
    """Chama o LLM configurado no ShortPipeline com fallback automático entre provedores."""
    cfg = cfg or config.load()
    providers_cfg = cfg.get("providers") or {}
    timeout_s = timeout or int((cfg.get("general") or {}).get("llm_timeout") or 300)
    last_err: Exception | None = None
    for prov, model in resolve_llm_attempts(cfg):
        bin_name = (providers_cfg.get(prov) or {}).get("bin") or prov
        try:
            resolve_bin(bin_name)
        except ProviderError as exc:
            last_err = exc
            continue
        try:
            return await llm.generate(prov, model, prompt, timeout=timeout_s, providers_cfg=providers_cfg)
        except ProviderError as exc:
            last_err = exc
    raise ProviderError(str(last_err or "Nenhum provedor LLM configurado/disponível."))


def _format_blender_error(exc: Exception) -> str:
    if isinstance(exc, subprocess.CalledProcessError):
        parts = [f"Blender retornou código {exc.returncode}."]
        if exc.stderr:
            parts.append(f"STDERR:\n{exc.stderr}")
        if exc.stdout:
            parts.append(f"STDOUT:\n{exc.stdout}")
        return "\n".join(parts)
    return str(exc)


async def generate_set_to_staging(
    descricao: str,
    *,
    nome: str | None = None,
    ask_fn: AskFn | None = None,
    repair_fn: AskFn | None = None,
    render_fn: RenderPreviewFn | None = None,
    staging_root: Path | None = None,
    sets_root: Path | None = None,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Gera manifest.json + build_set.py em data/sets_staging/<name>, valida e renderiza preview.jpg."""
    desc = str(descricao or "").strip()
    if not desc:
        raise SetError("A descrição do set não pode ser vazia.")

    prod_root = sets_root or sets_mod.DEFAULT_SETS_DIR
    stg_root = staging_root or default_staging_dir()
    stg_root.mkdir(parents=True, exist_ok=True)

    existing_prod = set(discover_sets(prod_root))
    name = sanitize_set_name(nome, desc, existing_names=existing_prod if not (nome and nome.strip()) else None)
    if nome and nome.strip() and name in existing_prod:
        raise SetConflictError(f"Set '{name}' já existe em assets/sets/. Escolha outro nome.")

    staging_dir = stg_root / name
    staging_dir.mkdir(parents=True, exist_ok=True)

    ask = ask_fn or ask_configured_llm
    fixer = repair_fn or ask
    do_render = render_fn or render_set_preview

    def _emit(step: str, detail: str, progress: int, *, attempt: int = 0) -> None:
        if on_progress:
            on_progress({"step": step, "detail": detail, "progress": progress, "attempt": attempt})

    examples = pick_few_shot_examples(prod_root)
    gen_prompt = build_generation_prompt(desc, name, examples=examples)

    _emit("llm", "Gerando manifest.json e build_set.py com a IA…", 15, attempt=0)
    raw_response = await ask(gen_prompt)

    manifest_text = ""
    script_text = ""
    last_error = ""

    for repair_round in range(MAX_REPAIR_ROUNDS + 1):
        try:
            raw_manifest, script_text = parse_generated_set_files(raw_response)
            norm_manifest = normalize_generated_manifest(raw_manifest, name)
            manifest_text = json.dumps(norm_manifest, ensure_ascii=False, indent=2)

            (staging_dir / "manifest.json").write_text(manifest_text, encoding="utf-8")
            (staging_dir / "build_set.py").write_text(script_text.rstrip() + "\n", encoding="utf-8")

            _emit("validate", "Validando manifesto e convenções Cena 3D…", min(85, 35 + repair_round * 20), attempt=repair_round)
            manifest = validate_generated_set(staging_dir, name)

            _emit("render", "Renderizando preview.jpg no Blender headless…", min(92, 55 + repair_round * 15), attempt=repair_round)
            preview_path = staging_dir / "preview.jpg"
            preview_path.unlink(missing_ok=True)
            await asyncio.to_thread(
                do_render,
                name,
                preview_path,
                camera="aberto",
                luz=manifest.luz_padrao,
                sets_root=stg_root,
            )
            if not preview_path.is_file() or preview_path.stat().st_size == 0:
                raise RuntimeError("Blender concluiu sem gerar preview.jpg.")

            _emit("done", "Rascunho pronto para revisão!", 100, attempt=repair_round)
            return {
                "name": name,
                "staging_dir": staging_dir,
                "manifest": manifest,
                "preview_path": preview_path,
                "repairs_used": repair_round,
            }
        except Exception as exc:
            last_error = _format_blender_error(exc)
            if repair_round >= MAX_REPAIR_ROUNDS:
                raise SetError(
                    f"Falha ao gerar set '{name}' após {MAX_REPAIR_ROUNDS} tentativa(s) de reparo: {last_error}"
                ) from exc

            next_round = repair_round + 1
            _emit(
                "repair",
                f"Corrigindo erro na IA (tentativa {next_round}/{MAX_REPAIR_ROUNDS})…",
                45 + next_round * 15,
                attempt=next_round,
            )
            repair_prompt = build_repair_prompt(
                descricao=desc,
                name=name,
                error_text=last_error,
                manifest_text=manifest_text or raw_response,
                script_text=script_text,
            )
            raw_response = await fixer(repair_prompt)

    raise AssertionError("inalcançável")


def list_staging_sets(staging_root: Path | None = None) -> list[tuple[Path, SetManifest]]:
    """Lista rascunhos válidos em data/sets_staging/."""
    root = staging_root or default_staging_dir()
    items: list[tuple[Path, SetManifest]] = []
    for name in discover_sets(root):
        sdir = root / name
        try:
            manifest = load_set_manifest(sdir)
        except SetError:
            continue
        items.append((sdir, manifest))
    return items


def approve_staging_set(
    name: str,
    *,
    staging_root: Path | None = None,
    sets_root: Path | None = None,
) -> tuple[Path, SetManifest]:
    """Valida e move um rascunho de staging para assets/sets/<name>."""
    slug = validate_set_slug(name)
    stg_root = staging_root or default_staging_dir()
    prod_root = sets_root or sets_mod.DEFAULT_SETS_DIR

    src_dir = (stg_root / slug).resolve()
    if not src_dir.is_dir() or not (src_dir / "manifest.json").is_file():
        raise SetError(f"Rascunho '{slug}' não encontrado em staging.")

    manifest = validate_generated_set(src_dir, slug)
    if not (src_dir / "preview.jpg").is_file():
        raise SetError(f"Rascunho '{slug}' não possui preview.jpg.")

    prod_root.mkdir(parents=True, exist_ok=True)
    dest_dir = (prod_root / slug).resolve()
    if dest_dir.exists():
        raise SetConflictError(f"Set '{slug}' já existe em assets/sets/.")

    shutil.move(str(src_dir), str(dest_dir))
    return dest_dir, load_set_manifest(dest_dir)


def discard_staging_set(name: str, *, staging_root: Path | None = None) -> None:
    """Remove um rascunho da pasta de staging."""
    slug = validate_set_slug(name)
    stg_root = staging_root or default_staging_dir()
    src_dir = (stg_root / slug).resolve()
    if not src_dir.is_dir():
        raise SetError(f"Rascunho '{slug}' não encontrado em staging.")
    shutil.rmtree(src_dir)


# ------------------------------------------------------------------ jobs em background

@dataclass
class SetGenerationJob:
    job_id: str
    name: str
    descricao: str
    status: str = "queued"  # queued | running | done | failed
    step: str = "queued"
    detail: str = "Na fila…"
    progress: int = 0
    attempt: int = 0
    max_repairs: int = MAX_REPAIR_ROUNDS
    logs: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None
    set_data: dict[str, Any] | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "name": self.name,
            "descricao": self.descricao,
            "status": self.status,
            "step": self.step,
            "detail": self.detail,
            "progress": self.progress,
            "attempt": self.attempt,
            "max_repairs": self.max_repairs,
            "logs": list(self.logs),
            "error": self.error,
            "set": self.set_data,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


_JOBS_LOCK = threading.Lock()
_JOBS: dict[str, SetGenerationJob] = {}


def get_generation_job(job_id: str) -> dict[str, Any] | None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        return job.to_dict() if job else None


def list_generation_jobs(limit: int = 20) -> list[dict[str, Any]]:
    with _JOBS_LOCK:
        jobs = sorted(_JOBS.values(), key=lambda j: j.created_at, reverse=True)[:limit]
        return [j.to_dict() for j in jobs]


def _append_job_log(job: SetGenerationJob, message: str, level: str = "info") -> None:
    job.logs.append({"ts": time.time(), "level": level, "message": message})
    job.updated_at = time.time()


def start_generation_job(
    descricao: str,
    *,
    nome: str | None = None,
    ask_fn: AskFn | None = None,
    repair_fn: AskFn | None = None,
    render_fn: RenderPreviewFn | None = None,
    staging_root: Path | None = None,
    sets_root: Path | None = None,
    serialize_fn: Callable[[Path, SetManifest], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Inicia a geração de set em thread de background e retorna o estado inicial do job."""
    desc = str(descricao or "").strip()
    if not desc:
        raise SetError("A descrição do set não pode ser vazia.")

    prod_root = sets_root or sets_mod.DEFAULT_SETS_DIR
    stg_root = staging_root or default_staging_dir()
    existing_prod = set(discover_sets(prod_root))
    name = sanitize_set_name(nome, desc, existing_names=existing_prod if not (nome and nome.strip()) else None)
    if nome and nome.strip() and name in existing_prod:
        raise SetConflictError(f"Set '{name}' já existe em assets/sets/.")

    job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    job = SetGenerationJob(
        job_id=job_id,
        name=name,
        descricao=desc,
        status="queued",
        step="queued",
        detail="Preparando geração do set…",
        progress=5,
    )
    _append_job_log(job, f"Iniciando geração do set '{name}'")

    with _JOBS_LOCK:
        _JOBS[job_id] = job
        initial = job.to_dict()

    def _on_progress(ev: dict[str, Any]) -> None:
        with _JOBS_LOCK:
            job.status = "running"
            job.step = ev.get("step", job.step)
            job.detail = ev.get("detail", job.detail)
            job.progress = int(ev.get("progress", job.progress))
            job.attempt = int(ev.get("attempt", job.attempt))
            _append_job_log(job, job.detail)

    def _runner() -> None:
        try:
            with _JOBS_LOCK:
                job.status = "running"
                job.updated_at = time.time()
            result = asyncio.run(
                generate_set_to_staging(
                    desc,
                    nome=name,
                    ask_fn=ask_fn,
                    repair_fn=repair_fn,
                    render_fn=render_fn,
                    staging_root=stg_root,
                    sets_root=prod_root,
                    on_progress=_on_progress,
                )
            )
            sdir: Path = result["staging_dir"]
            manifest: SetManifest = result["manifest"]
            serialized = serialize_fn(sdir, manifest) if serialize_fn else None
            with _JOBS_LOCK:
                job.status = "done"
                job.step = "done"
                job.progress = 100
                job.detail = "Rascunho pronto para revisão!"
                job.set_data = serialized
                _append_job_log(job, f"Set '{name}' pronto em staging.")
        except Exception as exc:
            with _JOBS_LOCK:
                job.status = "failed"
                job.step = "failed"
                job.error = str(exc)
                job.detail = f"Falhou: {str(exc)[:180]}"
                _append_job_log(job, str(exc), level="error")

    thread = threading.Thread(target=_runner, name=f"set-gen-{job_id}", daemon=True)
    thread.start()
    return initial
