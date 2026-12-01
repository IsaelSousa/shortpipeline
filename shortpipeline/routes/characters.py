"""Editor e exportação de personagens ilustrados do ShortPipeline."""

from pathlib import Path
from tempfile import TemporaryDirectory
import json
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator

from .. import config
from ..motion import character_assets as assets, e25d
from ..providers import ProviderError, run

router = APIRouter(prefix="/api/personagens")


class CharacterSheet(BaseModel):
    version: Literal[1] = 1
    personagem: Literal["bruxinha"] = "bruxinha"
    vista: Literal["frente", "tres-quartos", "perfil", "costas"] = "tres-quartos"
    acao: Literal["parada", "levantar-frasco", "caminhar", "piscar", "falar"] = "parada"
    expressao: Literal["neutro", "feliz", "surpresa"] = "neutro"
    intensidade: float = Field(default=1, ge=0, le=1)
    chapeu: Literal["ameixa", "azul"] = "ameixa"
    cachecol: Literal["terracota", "musgo"] = "terracota"
    pocao: Literal["turquesa", "violeta"] = "turquesa"
    camera: Literal["corpo", "rosto"] = "corpo"
    velocidade: float = Field(default=1, ge=0.25, le=2)

    @model_validator(mode="after")
    def check_view(self):
        if self.vista == "costas" and self.acao in assets.FACE_ACTIONS:
            raise ValueError("Escolha uma vista com o rosto visível para essa ação.")
        return self


@router.get("")
def catalog():
    return {
        "id": assets.CHARACTER, "nome": "Bruxinha das Poções",
        "vistas": assets.VIEWS, "acoes": assets.ACTIONS,
        "expressoes": assets.EXPRESSIONS, "pecas": assets.PARTS, "acoes_faciais": assets.FACE_ACTIONS,
        "ficha": CharacterSheet().model_dump(),
    }


def build_scene(sheet: CharacterSheet, folder: Path, *, export=False) -> dict:
    rig = json.loads((assets.ROOT / f"{sheet.vista}.json").read_text())
    parts = {"chapeu": sheet.chapeu, "cachecol": sheet.cachecol, "pocao": sheet.pocao}
    for layer in rig["layers"]:
        ident = layer["id"]
        if ident in parts:
            layer["src"] = f"{sheet.vista}-{ident}-{parts[ident]}.png"
        if layer.get("type") == "image":
            layer["src"] = str(assets.ROOT / layer["src"])
        if ident.startswith("expressao-"):
            mood = ident.removeprefix("expressao-")
            # Blend from neutral to the selected face.
            layer["opacity"] = {sheet.expressao: sheet.intensidade,
                                "neutro": 1 if sheet.expressao == "neutro" else 1 - sheet.intensidade}.get(mood, 0)
    rig_file = folder / "rig.json"
    rig_file.write_text(json.dumps(rig))
    close = sheet.camera == "rosto"
    return {
        "width": 3072 if export else 312, "height": 4096 if export else 416, "fps": 30,
        "duration": assets.ACTIONS[sheet.acao][1], "background": "#f3e9d9",
        "layers": [{"type": "rig", "id": assets.CHARACTER, "src": rig_file.name,
                    "x": 0, "y": (630 if close else 172) * (4096 / 416 if export else 1),
                    "scale": (0.55 if close else 0.23) * (4096 / 416 if export else 1)}],
        "events": [{"time": 0, "play": {"clip": f"{assets.CHARACTER}/{sheet.acao}"}}],
    }


@router.post("/render/{mode}")
async def render_character(mode: Literal["previa", "png", "folha"], sheet: CharacterSheet,
                           frame: int = 0):
    max_frame = round(assets.ACTIONS[sheet.acao][1] * 30) - 1
    if not 0 <= frame <= max_frame:
        raise HTTPException(422, "Quadro fora do intervalo da ação.")
    try:
        python = e25d.python(config.load()["providers"])
        with TemporaryDirectory(prefix="shortpipeline-personagem-") as tmp:
            folder = Path(tmp)
            scene_file = folder / "scene.json"
            scene_file.write_text(json.dumps(build_scene(sheet, folder, export=mode == "png")))
            dest = folder / "frames.png"
            args = [str(python), str(e25d.WORKER), "character", str(scene_file), str(dest), mode, str(frame)]
            code, out, err = await run(args, timeout=90)
            if code or not dest.is_file():
                raise ProviderError((err or out or "O 2.5DEngine não produziu a imagem.").strip()[-600:])
            png = dest.read_bytes()
    except TimeoutError as error:
        raise HTTPException(504, "O 2.5DEngine demorou demais para renderizar a imagem.") from error
    except (ProviderError, OSError) as error:
        raise HTTPException(503, str(error)) from error
    headers = {}
    if mode != "previa":
        headers["Content-Disposition"] = f'attachment; filename="bruxinha-{mode}.png"'
    return Response(png, media_type="image/png", headers=headers)
