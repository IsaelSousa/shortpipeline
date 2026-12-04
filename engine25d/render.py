import math

import numpy as np
from PIL import Image, ImageChops, ImageFilter

from .character import Character
from .composition import CAMERA, Group
from .lighting import project_plane, shade_contacts
from .scene import Embedded, Scene, _image_layer


_VIGNETTE = Image.radial_gradient("L").point([
    round(255 * (max(0, value - 64) / 191) ** 2) for value in range(256)
])


def _apply_vignette(canvas, strength):
    shade = _VIGNETTE.point([255 - round(value * strength) for value in range(256)])
    shade = shade.resize(canvas.size, Image.Resampling.BILINEAR).convert("RGBA")
    return ImageChops.multiply(canvas, shade)


def _rasterize(canvas, layer, x, y, scale, rotation, opacity, blur, fog_table, plane, lighting, contacts):
    source = layer.image
    angle = math.radians(rotation % 360)
    cosine, sine = math.cos(angle), math.sin(angle)
    half_width, half_height = source.width / 2, source.height / 2
    dx, dy = half_width - layer.pivot[0], half_height - layer.pivot[1]
    center_x = x + scale * (cosine * dx - sine * dy)
    center_y = y + scale * (sine * dx + cosine * dy)
    radius_x = scale * (abs(cosine) * half_width + abs(sine) * half_height)
    radius_y = scale * (abs(sine) * half_width + abs(cosine) * half_height)
    padding = math.ceil(3 * blur) if blur else 0
    if any(layer.tilt):
        bounds = plane.bounds(source.width, source.height)
        if bounds is None:
            return
    else:
        bounds = (center_x - radius_x, center_y - radius_y, center_x + radius_x, center_y + radius_y)
    left = max(-padding, math.floor(bounds[0]) - padding)
    top = max(-padding, math.floor(bounds[1]) - padding)
    right = min(canvas.width + padding, math.ceil(bounds[2]) + padding)
    bottom = min(canvas.height + padding, math.ceil(bounds[3]) + padding)
    if right <= max(left, 0) or bottom <= max(top, 0) or left >= canvas.width or top >= canvas.height:
        return

    # Pillow maps destination pixels back into the source image.
    inverse_cosine, inverse_sine = cosine / scale, sine / scale
    offset_x, offset_y = left - center_x, top - center_y
    if any(layer.tilt):
        method = Image.Transform.PERSPECTIVE
        coefficients = plane.coefficients(left, top)
        if coefficients is None:
            return
    else:
        method = Image.Transform.AFFINE
        coefficients = (
            inverse_cosine, inverse_sine,
            half_width + inverse_cosine * offset_x + inverse_sine * offset_y,
            -inverse_sine, inverse_cosine,
            half_height - inverse_sine * offset_x + inverse_cosine * offset_y,
        )
    transformed = source.transform((right - left, bottom - top), method, coefficients,
                                   resample=Image.Resampling.BICUBIC)
    if opacity < 1:
        transformed.putalpha(transformed.getchannel("A").point([round(i * opacity) for i in range(256)]))
    if lighting is not None:
        transformed = lighting.shade(transformed, plane, left, top, layer.ambient)
    if contacts:
        transformed = shade_contacts(transformed, plane, left, top, contacts)
    if blur:
        # Blur premultiplied colors so transparent pixels cannot darken the edges.
        transformed = transformed.convert("RGBa").filter(ImageFilter.GaussianBlur(blur)).convert("RGBA")
    if fog_table is not None:
        transformed = transformed.point(fog_table)
    return transformed, (left, top)


def _composite_depth(canvas, tiles):
    """Sort fragments far to near per pixel, using small tiles to bound memory."""
    if all(plane is None for _, _, plane in tiles):
        for (image, position), _, _ in tiles:
            canvas.alpha_composite(image, position)
        tiles.clear()
        return

    size = 64
    bins = {}
    for (image, (x, y)), depth, plane in tiles:
        bounds = image.getbbox()
        if bounds is None:
            continue
        left, top = max(0, x + bounds[0]), max(0, y + bounds[1])
        right, bottom = min(canvas.width, x + bounds[2]), min(canvas.height, y + bounds[3])
        if left >= right or top >= bottom:
            continue
        rgba = np.asarray(image)
        fragment = (rgba, x, y, left, top, right, bottom, depth, plane)
        for row in range(top // size, (bottom - 1) // size + 1):
            for column in range(left // size, (right - 1) // size + 1):
                bins.setdefault((column * size, row * size), []).append(fragment)

    for (x, y), fragments in bins.items():
        right, bottom = min(x + size, canvas.width), min(y + size, canvas.height)
        width, height = right - x, bottom - y
        if len(fragments) == 1 or all(fragment[-1] is None for fragment in fragments):
            for rgba, ox, oy, left, top, edge_x, edge_y, _, _ in fragments:
                l, t = max(x, left), max(y, top)
                r, b = min(right, edge_x), min(bottom, edge_y)
                canvas.alpha_composite(Image.fromarray(rgba[t - oy:b - oy, l - ox:r - ox]), (l, t))
            continue
        colors = np.zeros((len(fragments), height, width, 4), dtype=np.uint8)
        depths = np.zeros((len(fragments), height, width))
        for i, (rgba, ox, oy, left, top, edge_x, edge_y, depth, plane) in enumerate(fragments):
            l, t = max(x, left), max(y, top)
            r, b = min(right, edge_x), min(bottom, edge_y)
            region = np.s_[t - y:b - y, l - x:r - x]
            colors[i][region] = rgba[t - oy:b - oy, l - ox:r - ox]
            if plane is not None:
                a, b_axis, c = plane.inverse[2]
                reciprocal = a * (np.arange(l, r) + 0.5) + b_axis * (np.arange(t, b)[:, None] + 0.5) + c
                valid = (reciprocal > 0) & (reciprocal <= 1)
                depth = np.divide(1.0, reciprocal, out=np.zeros_like(reciprocal), where=valid)
                colors[i][region][..., 3] *= valid
            depths[i][region] = depth
        # Stable sorting preserves the authored order at equal depth.
        order = np.argsort(-depths, axis=0, kind="stable")
        ordered = np.take_along_axis(colors, order[..., None], axis=0)
        result = canvas.crop((x, y, right, bottom))
        for rgba in ordered:
            if np.any(rgba[..., 3]):
                result.alpha_composite(Image.fromarray(rgba))
        canvas.paste(result, (x, y))
    tiles.clear()


def render_dimensions(scene, max_side=None):
    if max_side is not None and (type(max_side) is not int or max_side < 1):
        raise ValueError("max_side precisa ser um inteiro positivo.")
    resolution = min(1.0, max_side / max(scene.width, scene.height)) if max_side is not None else 1.0
    size = (max(1, round(scene.width * resolution)), max(1, round(scene.height * resolution)))
    return size, resolution


def render_frame(scene: Scene, time: float, *, max_side: int | None = None,
                 transparent: bool = False) -> Image.Image:
    """Render a frame. Transparent canvases return RGBA."""
    if not 0 <= time <= scene.duration:
        raise ValueError(f"O tempo deve estar entre 0 e {scene.duration:g} segundos.")

    size, resolution = render_dimensions(scene, max_side)
    canvas = Image.new("RGBA", size, (0, 0, 0, 0) if transparent else (*scene.background, 255))
    frame = scene.composition.frame(time, scene.layers) if scene.composition is not None else None
    camera = dict(frame.states[CAMERA]) if frame else {name: track.at(time) for name, track in scene.camera.items()}
    for event in scene.events:
        shake_x, shake_y, shake_roll = event.camera_motion(time)
        camera["x"] += shake_x
        camera["y"] += shake_y
        camera["rotation"] += shake_roll
    roll = math.radians(camera["rotation"] % 360)
    camera_cosine, camera_sine = math.cos(roll), math.sin(roll)
    layers = []
    characters = {}
    contacts_by_layer = {}
    for shadow in scene.contact_shadows:
        footprint = shadow.footprint(frame)
        if footprint is not None:
            index = frame.nodes[shadow.surface.node].index
            contacts_by_layer.setdefault(id(scene.layers[index]), []).append(footprint)
    for index, layer in enumerate(scene.layers):
        if isinstance(layer, Group):
            continue
        identifier = scene.composition.layer_ids[index] if frame else None
        state = frame.states[identifier] if identifier is not None else None
        if isinstance(layer, Character):
            characters[layer.id] = layer
            sample_root = None
            if identifier is not None and "walk" in layer.actions:
                sample_root = lambda moment: scene.composition.frame(moment, scene.layers).states[identifier]
            layers.extend(layer.frame(time, state, sample_root=sample_root))
        else:
            if state is None:
                state = {name: track.at(time) for name, track in layer.tracks.items()}
            layers.append((layer, state))
    for event in scene.events:
        spark = event.spark_frame(time, characters, frame)
        if spark is not None:
            layers.append(spark)
    layers.sort(key=lambda item: (item[0].space == "screen", -item[1]["z"]))

    focus_z = camera.get("focus_z", 0)
    defocus = camera.get("defocus", 0)
    vignette = camera.get("vignette", 0)
    fog = scene.fog
    fog_tables = {}
    lighting = scene.lighting.frame(frame, time) if scene.lighting else None
    tiles = []
    for layer, state in layers:
        if tiles and layer.space == "screen":
            _composite_depth(canvas, tiles)
        if vignette and layer.space == "screen":
            canvas = _apply_vignette(canvas, vignette)
            vignette = 0
        x, y = state["x"], state["y"]
        scale, rotation, opacity = state["scale"], state["rotation"], state["opacity"]
        if opacity == 0 or scale == 0:
            continue
        blur = 0
        fog_table = None
        world_scale = scale
        contacts = contacts_by_layer.get(id(layer), ())
        if layer.space == "world":
            distance = scene.focal_length + state["z"] - camera["z"]
            if distance < 1:
                continue
            perspective = scene.focal_length * camera["zoom"] / distance
            x, y = x - camera["x"], y - camera["y"]
            x, y = (
                (camera_cosine * x + camera_sine * y) * perspective,
                (-camera_sine * x + camera_cosine * y) * perspective,
            )
            scale *= perspective
            rotation -= camera["rotation"]
            blur = min(64, defocus * abs(state["z"] - focus_z) / scene.focal_length) * resolution
            if fog and fog.strength:
                depth = state["z"] - camera["z"]
                amount = fog.strength * min(1, max(0, (depth - fog.near) / (fog.far - fog.near)))
                if amount:
                    if amount not in fog_tables:
                        fog_tables[amount] = [
                            round(value + (color - value) * amount)
                            for color in fog.color for value in range(256)
                        ] + list(range(256))
                    fog_table = fog_tables[amount]

        if isinstance(layer, Embedded):
            if time < layer.start:
                continue
            subscene = layer.scene
            elapsed = (time - layer.start) * layer.rate
            subtime = elapsed % subscene.duration if layer.loop else min(elapsed, subscene.duration)
            limit = max(1, math.ceil(max(subscene.width, subscene.height) * min(1, scale * resolution)))
            source = render_frame(subscene, subtime, max_side=limit, transparent=layer.transparent).convert("RGBA")
            adjustment = max(subscene.width, subscene.height) / max(source.size)
            scale *= adjustment
            world_scale *= adjustment
            layer = _image_layer(source, space=layer.space, tilt=layer.tilt, unlit=layer.unlit,
                                 ambient=layer.ambient)

        density = getattr(layer, "density", 1)
        if density != 1:
            scale /= density
            world_scale /= density
        # Subpixel layers can underflow if a scale track approaches zero.
        scale *= resolution
        if scale * max(layer.image.size) < 1e-6:
            continue
        light = lighting if layer.space == "world" and not layer.unlit else None
        plane = None
        if light is not None or contacts or any(layer.tilt):
            plane = project_plane(layer, {**state, "scale": world_scale}, camera, scene.focal_length, size, resolution)
            if plane is None:
                continue
        tile = _rasterize(
            canvas, layer, canvas.width / 2 + x * resolution, canvas.height / 2 + y * resolution,
            scale, rotation, opacity, blur, fog_table, plane, light, contacts,
        )
        if tile is not None:
            if scene.depth_test and layer.space == "world":
                tiles.append((tile, distance, plane if any(layer.tilt) else None))
            else:
                image, position = tile
                canvas.alpha_composite(image, position)
    if tiles:
        _composite_depth(canvas, tiles)
    if vignette:
        canvas = _apply_vignette(canvas, vignette)
    return canvas if transparent else canvas.convert("RGB")
