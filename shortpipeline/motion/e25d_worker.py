"""Roda dentro do Python do 2.5DEngine (não importa nada do ShortPipeline).

    python e25d_worker.py check SCENE.json OUT_DIR TIME [TIME ...]
        valida a cena e grava um PNG pequeno em cada tempo; imprime JSON {"ok", "frames"} ou {"ok": false, "error"}
    python e25d_worker.py render SCENE.json OUT.mp4 [MAX_SIDE]
        exporta o MP4 sem áudio
"""

import json
import sys
from pathlib import Path


def main() -> int:
    from engine25d import export_video, load_scene, render_frame

    cmd, scene_path = sys.argv[1], Path(sys.argv[2])
    try:
        scene = load_scene(scene_path)
    except Exception as e:  # SceneError e erros de JSON viram texto para a IA corrigir
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        return 0
    if cmd == "check":
        out = Path(sys.argv[3])
        out.mkdir(parents=True, exist_ok=True)
        frames = []
        try:
            for raw in sys.argv[4:]:
                t = min(max(0.0, float(raw)), scene.duration)
                dest = out / f"{scene_path.stem}-{t:06.2f}.png"
                render_frame(scene, t, max_side=480).convert("RGB").save(dest)
                frames.append(str(dest))
        except Exception as e:
            print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
            return 0
        print(json.dumps({"ok": True, "frames": frames}))
        return 0
    if cmd == "character":
        from PIL import Image

        dest, mode, frame = sys.argv[3], sys.argv[4], int(sys.argv[5])
        if mode == "png":
            render_frame(scene, frame / scene.fps, transparent=True).save(dest)
            return 0
        count = round(scene.fps * scene.duration)
        columns = 8 if mode == "previa" else 4
        frames = range(count) if mode == "previa" else [round(i * (count - 1) / 11) for i in range(12)]
        rows = (len(frames) + columns - 1) // columns
        sheet = Image.new("RGBA", (scene.width * columns, scene.height * rows))
        for i, n in enumerate(frames):
            image = render_frame(scene, n / scene.fps, transparent=mode == "folha")
            sheet.paste(image, (i % columns * scene.width, i // columns * scene.height))
        sheet.save(dest, compress_level=3)
        return 0
    if cmd == "render":
        max_side = int(sys.argv[4]) if len(sys.argv) > 4 else None
        export_video(scene, sys.argv[3], max_side=max_side, crf=18)
        return 0
    print(f"comando desconhecido: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
