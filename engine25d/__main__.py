import argparse
from pathlib import Path

from . import export_video, load_scene, render_frame


def main() -> None:
    parser = argparse.ArgumentParser(description="Crie vídeos animados 2.5D a partir de cenas JSON.")
    commands = parser.add_subparsers(dest="command", required=True)

    render = commands.add_parser("render", help="Exporta a cena em MP4.")
    render.add_argument("scene", type=Path, help="Arquivo JSON da cena.")
    render.add_argument("-o", "--output", type=Path, required=True, help="Caminho do MP4.")
    render.add_argument("--audio", type=Path, help="Trilha de áudio opcional.")
    render.add_argument("--crf", type=int, default=20, help="Qualidade H.264, de 0 a 51 (padrão 20).")

    frame = commands.add_parser("frame", help="Exporta um quadro em PNG.")
    frame.add_argument("scene", type=Path, help="Arquivo JSON da cena.")
    frame.add_argument("-o", "--output", type=Path, required=True, help="Caminho do PNG.")
    frame.add_argument("--time", type=float, default=0, help="Tempo do quadro em segundos.")

    preview = commands.add_parser("preview", help="Abre uma prévia interativa da cena.")
    preview.add_argument("scene", type=Path, help="Arquivo JSON da cena.")
    preview.add_argument("--audio", type=Path, help="Trilha adicional para ouvir na prévia.")

    web = commands.add_parser("web", help="Abre o editor da timeline no navegador local.")
    web.add_argument("scene", type=Path, nargs="?", default=Path("examples/composicao.json"))
    web.add_argument("--port", type=int, default=8765, help="Porta local do editor web.")
    web.add_argument("--projects", type=Path, help="Pasta das cenas, rascunhos e montagem do editor web.")
    web.add_argument("--audio", type=Path, help="Trilha adicional para prévia e exportação.")

    character = commands.add_parser("character", help="Abre o editor visual de personagens.")
    character.add_argument("--preset", type=Path, help="Preset para abrir no editor.")
    character.add_argument("-o", "--output", type=Path, help="Caminho JSON para salvar o preset.")

    asset = commands.add_parser("asset", help="Salva, lista ou reutiliza assets da biblioteca.")
    asset.add_argument("--library", type=Path, help="Diretório da biblioteca.")
    operations = asset.add_subparsers(dest="asset_command", required=True)
    save = operations.add_parser("save", help="Salva um preset, personagem animado ou cena.")
    save.add_argument("kind", choices=("character", "scene"))
    save.add_argument("source", type=Path)
    save.add_argument("--name", help="Nome do asset na biblioteca.")
    save.add_argument("--audio", type=Path, help="Inclui uma trilha ao salvar uma cena.")
    listing = operations.add_parser("list", help="Lista assets e suas revisões.")
    listing.add_argument("--kind", choices=("character", "scene"))
    use = operations.add_parser("use", help="Cria uma cópia editável de um asset.")
    use.add_argument("asset", type=Path, help="Pasta do asset ou caminho para asset.json.")
    use.add_argument("-o", "--output", type=Path, required=True, help="Nova pasta para a cópia.")

    args = parser.parse_args()
    try:
        if args.command == "asset":
            from .library import AssetLibrary

            library = AssetLibrary(args.library)
            if args.asset_command == "save":
                print(library.save(args.kind, args.source, name=args.name, soundtrack=args.audio).descriptor)
            elif args.asset_command == "list":
                for item in library.list(args.kind):
                    print(f"{item.kind}\t{item.name}\t{item.revision}\t{item.descriptor}")
            else:
                print(library.use(args.asset, args.output))
            return
        if args.command == "preview":
            from .preview import preview_scene

            preview_scene(args.scene, args.audio)
            return
        if args.command == "web":
            from .web import serve

            serve(args.scene, args.port, soundtrack=args.audio, projects=args.projects)
            return
        if args.command == "character":
            from .character_editor import edit_character

            edit_character(args.preset, args.output)
            return
        scene = load_scene(args.scene)
        if args.command == "render":
            from .library import AssetLibrary

            print(f"Renderizando {scene.frame_count} quadros ({scene.width}×{scene.height}, {scene.fps} fps).", flush=True)
            saved = AssetLibrary().save("scene", args.scene, soundtrack=args.audio)
            export_video(scene, args.output, audio=args.audio, crf=args.crf)
            print(f"Asset da cena: {saved.descriptor}")
        else:
            if args.output.suffix.lower() != ".png":
                raise ValueError("A saída de quadro deve ter a extensão .png.")
            image = render_frame(scene, args.time)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            image.save(args.output, format="PNG")
    except (ValueError, RuntimeError, OSError) as error:
        parser.exit(1, f"Erro: {error}\n")
    print(args.output)


if __name__ == "__main__":
    main()
