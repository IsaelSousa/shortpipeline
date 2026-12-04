"""Generic hierarchy, anchor resolution and two-dimensional constraints."""
from dataclasses import dataclass, field
from graphlib import CycleError, TopologicalSorter
from math import atan2, cos, degrees, exp, hypot, isfinite, radians, sin

from .character import ANCHORS, Character
from .kinematics import planar_angles
from .scene import SceneError, Track, _coordinates, _number, _object, _track
from .surfaces import AXES, axis_index, surface_coordinate

CAMERA = "@camera"
TRANSFORMS = ("x", "y", "z", "rotation", "scale", "opacity")
DEFAULTS = dict(x=0.0, y=0.0, z=0.0, rotation=0.0, scale=1.0, opacity=1.0)


@dataclass(frozen=True)
class Group:
    tracks: dict[str, Track]
    space: str


@dataclass(frozen=True)
class Ref:
    node: str
    anchor: str = ""


@dataclass(frozen=True)
class Constraint:
    kind: str
    target: Ref
    source: str
    weight: Track
    offset: dict[str, float]
    depth: bool = False
    joint: str | None = None
    tip: str = ""
    bend: int = 1
    screen: tuple[float, float] = (0, 0)
    focus: bool = False
    damping: float = 0
    dead_zone: tuple[float, float] = (0, 0)
    axis: int = 1
    clearance: float = 0
    step: tuple[float, float, float, float] | None = None


@dataclass
class Node:
    tracks: dict[str, Track]
    space: str
    anchors: dict[str, dict[str, float]]
    character_anchors: frozenset[str]
    parent: Ref | None = None
    constraints: tuple[Constraint, ...] = ()
    index: int | None = None


def transform(parent, child):
    """Compose two planar frames while retaining depth as an independent offset."""
    angle = radians(parent["rotation"] % 360)
    c, s = cos(angle) * parent["scale"], sin(angle) * parent["scale"]
    state = {
        **child,
        "x": parent["x"] + child["x"] * c - child["y"] * s,
        "y": parent["y"] + child["x"] * s + child["y"] * c,
        "z": parent["z"] + child["z"],
        "rotation": parent["rotation"] + child["rotation"],
        "scale": parent["scale"] * child["scale"],
        "opacity": parent["opacity"] * child["opacity"],
    }
    if not all(isfinite(state[key]) for key in TRANSFORMS):
        raise SceneError("O encadeamento produziu uma transformação fora do intervalo numérico.")
    return state


def _short_angle(current, target, weight):
    return current + ((target - current + 180) % 360 - 180) * weight


def _point(data, label):
    data = _object(data, label)
    return {**DEFAULTS, **{key: _number(data.get(key, 0), f"{label}.{key}")
                           for key in ("x", "y", "z", "rotation")}}


@dataclass
class Composition:
    nodes: dict[str, Node]
    layer_ids: tuple[str | None, ...]
    order: tuple[str, ...] = ()
    changes: dict = field(default_factory=dict)
    focal_length: float = 1000

    def reference(self, value, label):
        if not isinstance(value, str) or not value.strip():
            raise SceneError(f"{label} deve identificar uma camada ou um ponto dela.")
        if value in self.nodes:
            return Ref(value)
        identifier, _, name = value.rpartition(".")
        node = self.nodes.get(identifier)
        if node is not None and name and (name in node.anchors or name in node.character_anchors):
            return Ref(identifier, name)
        raise SceneError(f"{label} referencia uma camada ou ponto desconhecido ({value}).")

    def frame(self, time, layers, *, before_camera=False, until=None):
        local = {
            name: {**DEFAULTS, **{key: track.at(time) for key, track in node.tracks.items()}}
            for name, node in self.nodes.items()
        }
        for name, changes in self.changes.items():
            props = local[name]
            for change in changes:
                if change.time > time:
                    break
                change.apply(time, props)

        frame = CompositionFrame(self.nodes, layers, time)
        history = {}
        for name in self.order:
            if before_camera and name == CAMERA:
                break
            node = self.nodes[name]
            state = local[name]
            if node.parent is not None:
                state = transform(frame.anchor(node.parent), state)
            for rule in node.constraints:
                weight = rule.weight.at(time)
                if weight == 0:
                    continue
                target = transform(frame.anchor(rule.target), rule.offset)
                if rule.kind == "reach":
                    if rule.step is not None:
                        target = self._step_target(time, layers, rule, history)
                    self._reach(rule, weight, target, state, local)
                    continue
                if rule.kind == "surface":
                    source = transform(state, frame.local_anchor(Ref(name, rule.source)))
                    surface = layers[self.nodes[rule.target.node].index]
                    surface_pose = {**target, "rotation": frame.states[rule.target.node]["rotation"]}
                    value = surface_coordinate(surface.tilt, surface_pose, source, rule.axis)
                    if value is not None:
                        key = AXES[rule.axis]
                        state[key] += weight * (value + rule.clearance - source[key])
                    continue
                if rule.kind == "frame":
                    if rule.damping and time:
                        target = self._smooth_target(time, layers, rule, history)
                    distance = self.focal_length + target["z"] - state["z"]
                    if distance >= 1:
                        inverse_scale = distance / (self.focal_length * state["zoom"])
                        sx, sy = rule.screen
                        angle = radians(state["rotation"] % 360)
                        c, s = cos(angle), sin(angle)
                        dx, dy = target["x"] - state["x"], target["y"] - state["y"]
                        screen_x = (c * dx + s * dy) / inverse_scale - sx
                        screen_y = (-s * dx + c * dy) / inverse_scale - sy
                        zone_x, zone_y = rule.dead_zone
                        screen_x -= min(zone_x, max(-zone_x, screen_x))
                        screen_y -= min(zone_y, max(-zone_y, screen_y))
                        state["x"] += weight * (c * screen_x - s * screen_y) * inverse_scale
                        state["y"] += weight * (s * screen_x + c * screen_y) * inverse_scale
                        if rule.focus:
                            state["focus_z"] += weight * (target["z"] - state["focus_z"])
                    continue
                local_source = frame.local_anchor(Ref(name, rule.source))
                source = transform(state, local_source)
                dx, dy = target["x"] - source["x"], target["y"] - source["y"]
                if rule.kind == "follow":
                    state["x"] += weight * dx
                    state["y"] += weight * dy
                    if rule.depth:
                        state["z"] += weight * (target["z"] - source["z"])
                elif dx or dy:
                    direction = degrees(atan2(dy, dx)) + rule.offset["rotation"] - local_source["rotation"]
                    state["rotation"] = _short_angle(state["rotation"], direction, weight)
                    turned = transform(state, local_source)
                    state["x"] += source["x"] - turned["x"]
                    state["y"] += source["y"] - turned["y"]
            frame.states[name] = state
            if name == until:
                break
        return frame

    def _step_target(self, time, layers, rule, history):
        period, phase, lift, start = rule.step
        stride = (max(time, start) - start) / period + phase
        cycle = int(stride)
        contact_time = start + (cycle - phase + 0.25) * period

        def sample(moment):
            moment = max(start, moment)
            key = (moment, rule.target.node)
            if key not in history:
                history[key] = self.frame(moment, layers, until=rule.target.node)
            return transform(history[key].anchor(rule.target), rule.offset)

        contact = sample(contact_time)
        swing = max(0, 2 * (stride - cycle) - 1)
        if not swing:
            return contact
        future = sample(contact_time + period)
        blend = swing * swing * (3 - 2 * swing)
        for axis in AXES:
            contact[axis] += (future[axis] - contact[axis]) * blend
        contact["y"] -= lift * sin(radians(180 * swing))
        return contact

    def _smooth_target(self, time, layers, rule, history):
        # Sample the target's past rather than accumulating state between rendered frames.
        span = min(time, 4 * rule.damping)
        totals = dict(x=0.0, y=0.0, z=0.0)
        total_weight = 0.0
        for index in range(9):
            age = span * index / 8
            sample = time - age
            if sample not in history:
                history[sample] = self.frame(sample, layers, before_camera=True)
            point = transform(history[sample].anchor(rule.target), rule.offset)
            weight = exp(-age / rule.damping)
            if index in (0, 8):
                weight *= 0.5
            for key in totals:
                totals[key] += weight * point[key]
            total_weight += weight
        return {key: value / total_weight for key, value in totals.items()}

    def _reach(self, rule, weight, target, state, local):
        joint = local[rule.joint]
        tip = self.nodes[rule.joint].anchors[rule.tip]
        first = hypot(joint["x"], joint["y"]) * state["scale"]
        second = hypot(tip["x"], tip["y"]) * state["scale"] * joint["scale"]
        if min(first, second) < 1e-9:
            return
        dx, dy = target["x"] - state["x"], target["y"] - state["y"]
        first_axis = degrees(atan2(joint["y"], joint["x"]))
        second_axis = degrees(atan2(tip["y"], tip["x"]))
        distance = hypot(dx, dy)
        heading = atan2(dy, dx) if distance else radians((state["rotation"] + first_axis) % 360)
        rotation, turn = planar_angles(heading, distance, first, second, rule.bend)
        state["rotation"] = _short_angle(state["rotation"], rotation - first_axis, weight)
        joint["rotation"] = _short_angle(joint["rotation"], first_axis + turn - second_axis, weight)


@dataclass
class CompositionFrame:
    nodes: dict[str, Node]
    layers: tuple
    time: float
    states: dict[str, dict[str, float]] = field(default_factory=dict)
    _anchors: dict[Ref, dict[str, float]] = field(default_factory=dict)

    def local_anchor(self, ref):
        node = self.nodes[ref.node]
        if ref.anchor in node.anchors:
            return node.anchors[ref.anchor]
        if ref.anchor in node.character_anchors:
            point = self.layers[node.index].local_anchor(self.time, ref.anchor)
            return {**DEFAULTS, "x": point.x, "y": point.y, "rotation": point.angle}
        return DEFAULTS

    def anchor(self, ref):
        if ref not in self._anchors:
            self._anchors[ref] = transform(self.states[ref.node], self.local_anchor(ref))
        return self._anchors[ref]


def load_composition(layer_data, layers, camera_data, camera, duration, *, focal_length=1000):
    raw = {CAMERA: (camera_data, "camera")}
    nodes = {}
    layer_ids = []
    for index, (spec, layer) in enumerate(zip(layer_data, layers)):
        identifier = spec.get("id")
        label = f"layers[{index}]"
        if identifier is None:
            if isinstance(layer, Group) or any(key in spec for key in ("parent", "anchors", "constraints")):
                raise SceneError(f"{label}.id é obrigatório para usar composição.")
        elif not isinstance(identifier, str) or not identifier.strip() or identifier != identifier.strip():
            raise SceneError(f"{label}.id deve ser um nome válido.")
        elif identifier in raw:
            raise SceneError(f"{label}.id duplicado ou reservado ({identifier}).")
        else:
            raw[identifier] = spec, label
            available = ANCHORS - ({"guitar"} if isinstance(layer, Character) and not layer.guitar else set())
            dynamic = frozenset(available) if isinstance(layer, Character) else frozenset()
            nodes[identifier] = Node(layer.tracks, layer.space, {}, dynamic, index=index)
        layer_ids.append(identifier)
    nodes[CAMERA] = Node(camera, "world", {}, frozenset())
    result = Composition(nodes, tuple(layer_ids), focal_length=focal_length)

    for identifier, (spec, label) in raw.items():
        node = nodes[identifier]
        anchors = _object(spec.get("anchors", {}), f"{label}.anchors")
        for name, point in anchors.items():
            if not name.strip() or "." in name or name != name.strip():
                raise SceneError(f"{label}.anchors contém nome inválido ({name}).")
            node.anchors[name] = _point(point, f"{label}.anchors.{name}")

    for identifier, (spec, label) in raw.items():
        if "parent" in spec:
            nodes[identifier].parent = result.reference(spec["parent"], f"{label}.parent")

    dependencies = {}
    for identifier, (spec, label) in raw.items():
        node = nodes[identifier]
        parents = {node.parent.node} if node.parent else set()
        rules = spec.get("constraints", [])
        if not isinstance(rules, list):
            raise SceneError(f"{label}.constraints deve ser uma lista.")
        compiled = []
        for index, rule in enumerate(rules):
            key = f"{label}.constraints[{index}]"
            rule = _object(rule, key)
            kind = rule.get("type")
            if kind not in ("follow", "aim", "reach", "frame", "surface"):
                raise SceneError(f"{key}.type aceita follow, aim, reach, frame ou surface.")
            target = result.reference(rule.get("target"), f"{key}.target")
            parents.add(target.node)
            source = rule.get("source", "")
            if not isinstance(source, str) or (source and source not in node.anchors and source not in node.character_anchors):
                raise SceneError(f"{key}.source deve ser um ponto do próprio nó.")
            weight = _track(rule.get("weight", 1), f"{key}.weight", duration, (0, 1))
            values = rule.get("offset", {})
            offset = _point(values, f"{key}.offset")
            depth = rule.get("depth", False)
            if type(depth) is not bool:
                raise SceneError(f"{key}.depth deve ser booleano.")

            joint, tip, bend = None, "", 1
            screen, focus = (0, 0), False
            damping, dead_zone = 0, (0, 0)
            axis, clearance, step = 1, 0, None
            if kind == "surface":
                target_node = nodes[target.node]
                if target.anchor or target_node.index is None or not hasattr(layers[target_node.index], "tilt") or node.space != "world":
                    raise SceneError(f"{key}.target deve identificar uma superfície do mundo.")
                axis = axis_index(rule.get("axis", "y"), f"{key}.axis")
                clearance = _number(rule.get("clearance", 0), f"{key}.clearance")
            if kind == "reach" and "step" in rule:
                gait = _object(rule["step"], f"{key}.step")
                step = (
                    _number(gait.get("period", 0.8), f"{key}.step.period", 0.05, 60),
                    _number(gait.get("phase", 0), f"{key}.step.phase", 0, 1),
                    _number(gait.get("lift", 20), f"{key}.step.lift", 0, 1000),
                    _number(gait.get("start", 0), f"{key}.step.start", 0, duration),
                )
            if kind == "frame":
                if identifier != CAMERA or source or depth:
                    raise SceneError(f"{key} exige a câmera e não aceita source ou depth.")
                screen = _coordinates(rule.get("screen", [0, 0]), 2, f"{key}.screen")
                focus = rule.get("focus", False)
                if type(focus) is not bool:
                    raise SceneError(f"{key}.focus deve ser booleano.")
                damping = _number(rule.get("damping", 0), f"{key}.damping", 0, 5)
                dead_zone = _coordinates(rule.get("dead_zone", [0, 0]), 2, f"{key}.dead_zone")
                if any(value < 0 for value in dead_zone):
                    raise SceneError(f"{key}.dead_zone aceita duas margens positivas ou zero.")
            if kind == "reach":
                if source or index != len(rules) - 1 or identifier == CAMERA:
                    raise SceneError(f"{key} deve ser a última restrição de um nó e usar seu pivô.")
                joint_ref = result.reference(rule.get("joint"), f"{key}.joint")
                tip_ref = result.reference(rule.get("tip"), f"{key}.tip")
                joint_node = nodes[joint_ref.node]
                if (joint_ref.anchor or joint_node.parent != Ref(identifier) or tip_ref.node != joint_ref.node
                        or tip_ref.anchor not in joint_node.anchors):
                    raise SceneError(f"{key} exige joint filho direto do pivô e tip nomeado no joint.")
                if raw[joint_ref.node][0].get("constraints"):
                    raise SceneError(f"{key}.joint precisa estar livre de outras restrições.")
                point = joint_node.anchors[tip_ref.anchor]
                if not (point["x"] or point["y"]):
                    raise SceneError(f"{key}.tip precisa estar afastado do pivô do segundo nó.")
                joint, tip = joint_ref.node, tip_ref.anchor
                bend = rule.get("bend", 1)
                if type(bend) is not int or bend not in (-1, 1):
                    raise SceneError(f"{key}.bend aceita -1 ou 1.")
            compiled.append(Constraint(kind, target, source, weight, offset, depth, joint, tip, bend,
                                       screen, focus, damping, dead_zone, axis, clearance, step))
        for dependency in parents:
            if nodes[dependency].space != node.space:
                raise SceneError(f"{label} mistura coordenadas de mundo e de tela.")
        node.constraints = tuple(compiled)
        dependencies[identifier] = parents

    try:
        result.order = tuple(TopologicalSorter(dependencies).static_order())
    except CycleError as error:
        raise SceneError(f"Ciclo na composição: {' → '.join(error.args[1])}.") from error
    return result
