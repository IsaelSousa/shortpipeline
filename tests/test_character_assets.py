import json

import pytest
from pydantic import ValidationError

from shortpipeline.motion import character_assets as assets, e25d
from shortpipeline.routes.characters import CharacterSheet, build_scene


def test_scene_resolves_only_registered_rigs():
    raw = {"layers": [
        {"type": "rig", "id": "bruxa", "character_asset": "bruxinha/frente", "src": "../outro.json"},
        {"type": "rig", "id": "externo", "src": "../outro.json"},
        {"type": "image", "src": "../imagem.png"},
        {"type": "rig", "character_asset": "bruxinha/../outro"},
        {"type": "character", "id": "procedural"},
    ]}
    result = e25d.clean(raw, 2, 30)
    assert result["layers"] == [
        {"type": "rig", "id": "bruxa", "src": str(assets.ROOT / "frente.json")},
        {"type": "character", "id": "procedural"},
    ]
    assert raw["layers"][0]["character_asset"] == "bruxinha/frente"


def test_character_sheet_resolves_variants_and_action(tmp_path):
    sheet = CharacterSheet(acao="falar", vista="frente", chapeu="azul", cachecol="musgo",
                           pocao="violeta", expressao="feliz", intensidade=0.75)
    scene = build_scene(sheet, tmp_path, export=True)
    assert (scene["width"], scene["height"], scene["duration"]) == (3072, 4096, 1.2)
    assert scene["events"][0]["play"]["clip"] == "bruxinha/falar"

    parts = {item["id"]: item for item in json.loads((tmp_path / "rig.json").read_text())["layers"]}
    for part, variant in (("chapeu", "azul"), ("cachecol", "musgo"), ("pocao", "violeta")):
        assert parts[part]["src"] == str(assets.ROOT / f"frente-{part}-{variant}.png")
    assert parts["expressao-feliz"]["opacity"] == 0.75
    assert parts["expressao-neutro"]["opacity"] == 0.25


@pytest.mark.parametrize("action", ["piscar", "falar"])
def test_facial_actions_require_a_visible_face(action):
    with pytest.raises(ValidationError):
        CharacterSheet(vista="costas", acao=action)
