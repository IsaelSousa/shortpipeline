"""Expand layered sticker templates into scene nodes and bound property clips."""
from copy import deepcopy

from .scene import SceneError, _asset_path, _json_object, _object


def expand_rigs(layers, source, clips):
    layers_out = []
    clips_out = dict(_object(clips, "clips"))
    for index, layer in enumerate(layers):
        label = f"layers[{index}]"
        layer = _object(layer, label)
        if layer.get("type") != "rig":
            layers_out.append((layer, source.parent, index))
            continue

        name = layer.get("id")
        if not isinstance(name, str) or not name or any(symbol in name for symbol in ("/", ".", "$")):
            raise SceneError(f"{label}.id deve nomear o rig sem /, . ou $.")
        rig_path = _asset_path(source.parent, layer.get("src"), f"{label}.src")
        template = _json_object(rig_path, "Rig")
        parts = template.get("layers")
        if not isinstance(parts, list) or not parts:
            raise SceneError(f"O rig {rig_path} precisa de layers.")
        ids = set()
        for part in parts:
            data = _object(part, f"{rig_path}.layers")
            ident = data.get("id")
            if (not isinstance(ident, str) or not ident or ident == "root" or ident in ids
                    or any(symbol in ident for symbol in ("/", ".", "$"))):
                raise SceneError(f"O rig {rig_path} precisa de IDs de partes únicos e sem /, . ou $.")
            if data.get("type") == "rig":
                raise SceneError(f"O rig {rig_path} deve declarar diretamente suas partes.")
            ids.add(ident)
        slots = template.get("slots", [])
        if (not isinstance(slots, list) or any(not isinstance(slot, str) or not slot or slot == "root"
                                                for slot in slots) or len(set(slots)) != len(slots)):
            raise SceneError(f"O rig {rig_path} contém slots inválidos.")
        bindings = _object(layer.get("bind", {}), f"{label}.bind")
        if bindings.keys() != set(slots) or any(not isinstance(value, str) for value in bindings.values()):
            raise SceneError(f"{label}.bind deve preencher os slots {', '.join(slots)}.")

        def reference(value):
            if isinstance(value, str):
                if value == "$root":
                    return name
                if value.startswith("$") and value[1:] in bindings:
                    return bindings[value[1:]]
                if value.split(".", 1)[0] in ids:
                    return f"{name}/{value}"
            raise SceneError(f"Referência inválida no rig {rig_path} ({value}).")

        root = {key: value for key, value in layer.items() if key not in ("src", "bind")}
        root["type"] = "group"
        root["anchors"] = {**_object(template.get("anchors", {}), f"{rig_path}.anchors"),
                           **_object(layer.get("anchors", {}), f"{label}.anchors")}
        layers_out.append((root, source.parent, index))
        for raw in parts:
            part = deepcopy(raw)
            part["id"] = f"{name}/{raw['id']}"
            part["parent"] = reference(part.get("parent", "$root"))
            part.setdefault("space", root.get("space", "world"))
            rules = part.get("constraints", [])
            if not isinstance(rules, list):
                raise SceneError(f"{rig_path}.constraints deve ser uma lista.")
            for rule in rules:
                rule = _object(rule, f"{rig_path}.constraints")
                for key in ("target", "joint", "tip"):
                    if key in rule:
                        rule[key] = reference(rule[key])
            layers_out.append((part, rig_path.parent, None))

        for clip_name, definition in _object(template.get("clips", {}), f"{rig_path}.clips").items():
            name_in_scene = f"{name}/{clip_name}"
            if not clip_name.strip() or name_in_scene in clips_out:
                raise SceneError(f"Clipe de rig duplicado ou inválido ({name_in_scene}).")
            definition = deepcopy(_object(definition, name_in_scene))
            targets = _object(definition.get("bind", {}), f"{name_in_scene}.bind")
            roles = _object(definition.get("tracks"), f"{name_in_scene}.tracks")
            if not targets.keys() <= roles.keys():
                raise SceneError(f"{name_in_scene}.bind contém papéis que não existem.")
            definition["bind"] = {role: reference(targets.get(role, role)) for role in roles}
            clips_out[name_in_scene] = definition

    return layers_out, clips_out
