"""CLI do motor Cena 3D: `uv run python -m shortpipeline.scene3d ...`."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .pipeline import render_project, render_set_preview
from .schema import Scene3DError, load_project_spec
from .sets import SetError, discover_sets, load_set_manifest, resolve_set_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m shortpipeline.scene3d",
        description="Motor Cena 3D: cenários Blender Eevee + personagens 2.5D do engine25d.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_render = sub.add_parser("render", help="Renderiza um roteiro JSON para MP4.")
    p_render.add_argument("cena_json", type=Path, help="Caminho para o arquivo JSON da cena/projeto.")
    p_render.add_argument("-o", "--output", required=True, type=Path, help="Arquivo MP4 de saída.")
    p_render.add_argument("--preview", action="store_true", help="Perfil preview (540x960 @ 15fps).")
    p_render.add_argument("--no-cache", action="store_true", help="Ignora cache e re-renderiza tudo.")
    p_render.add_argument("--workers", type=int, default=None, help="Número máximo de cenas em paralelo.")
    p_render.add_argument("--cache-dir", type=Path, default=None, help="Diretório customizado de cache.")
    p_render.add_argument("--blender", type=str, default=None, help="Caminho para o executável do Blender.")

    p_val = sub.add_parser("validate", help="Valida um roteiro JSON sem renderizar.")
    p_val.add_argument("cena_json", type=Path, help="Caminho para o JSON.")

    p_prev = sub.add_parser("preview-set", help="Gera preview.jpg para um ou todos os sets.")
    p_prev.add_argument("set_name", nargs="?", default=None, help="Nome do set (ou todos se omitido).")
    p_prev.add_argument("-o", "--output", type=Path, default=None, help="Caminho de saída (apenas 1 set).")
    p_prev.add_argument("--blender", type=str, default=None, help="Caminho para o executável do Blender.")

    args = parser.parse_args(argv)

    try:
        if args.command == "validate":
            spec = load_project_spec(args.cena_json)
            print(
                f"OK: '{spec.titulo}' ({len(spec.cenas)} cena(s), "
                f"{sum(c.duracao for c in spec.cenas):.1f}s total)"
            )
            return 0

        if args.command == "preview-set":
            targets = [args.set_name] if args.set_name else discover_sets()
            if not targets:
                print("Nenhum set encontrado em assets/sets/.", file=sys.stderr)
                return 1
            for name in targets:
                set_dir = resolve_set_dir(name)
                load_set_manifest(set_dir)
                out = render_set_preview(name, args.output if len(targets) == 1 else None, blender_bin=args.blender)
                print(f"Preview gerado: {out}")
            return 0

        if args.command == "render":
            report = render_project(
                args.cena_json,
                args.output,
                preview=args.preview,
                use_cache=not args.no_cache,
                cache_dir=args.cache_dir,
                max_workers=args.workers,
                blender_bin=args.blender,
            )
            mode = "preview" if report.preview else "final"
            print(
                f"Vídeo {mode} ({report.width}x{report.height}@{report.fps}fps) salvo em {report.output_mp4} "
                f"em {report.total_wall_s:.2f}s"
            )
            for s in report.scenes:
                status = "CACHE" if s.cache_hit else "RENDER"
                avg = s.stats.get("avg_frame_s")
                avg_str = f" | média={avg:.3f}s/quadro" if isinstance(avg, (int, float)) else ""
                print(f"  - [{status}] {s.scene_id} (set={s.set_name}, key={s.cache_key}){avg_str}")
            return 0
    except (Scene3DError, SetError, RuntimeError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
