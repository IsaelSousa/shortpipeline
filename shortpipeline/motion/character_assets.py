"""Catálogo de personagens ilustrados do 2.5DEngine."""

from ..config import ASSETS_DIR

ROOT = ASSETS_DIR / "motion" / "bruxinha"
CHARACTER = "bruxinha"
VIEWS = {"frente": "Frente", "tres-quartos": "Três quartos", "perfil": "Perfil", "costas": "Costas"}
ACTIONS = {"parada": ("Parada", 2), "levantar-frasco": ("Levantar o frasco", 2.4),
           "caminhar": ("Caminhar", 0.9), "piscar": ("Piscar", 1), "falar": ("Falar", 1.2)}
FACE_ACTIONS = ("piscar", "falar")
EXPRESSIONS = {"neutro": "Neutra", "feliz": "Feliz", "surpresa": "Surpresa"}
PARTS = {
    "chapeu": {"ameixa": "Ameixa", "azul": "Azul"},
    "cachecol": {"terracota": "Terracota", "musgo": "Musgo"},
    "pocao": {"turquesa": "Turquesa", "violeta": "Violeta"},
}


def resolve_rig(ref):
    """Aceita somente IDs do catálogo. Caminhos gerados pela IA são descartados."""
    if not isinstance(ref, str):
        return None
    name, _, view = ref.partition("/")
    if name == CHARACTER and view in VIEWS:
        return ROOT / f"{view}.json"
    return None
