"""Short animado: schema, catálogo, física, sincronia com a narração e um vídeo inteiro com a engine de verdade."""

import asyncio
import json
import re
import shutil
import subprocess

import cv2
import pytest
from conftest import needs_ffmpeg

from shortpipeline import config, db
from shortpipeline.motion import catalog, physics, schema
from shortpipeline.motion import render as motion
from shortpipeline.pipeline import animated, core, run_job
from shortpipeline.providers import tts

EXAMPLE = config.ROOT / "docs" / "motion" / "examples"
needs_engine = pytest.mark.skipif(not (motion.available() and shutil.which("node")),
                                  reason="engine de animação não construída (npm ci && npm run build em motion-canvas)")


def test_examples_follow_the_schema():
    for path in EXAMPLE.glob("*.json"):
        video = schema.validate(json.loads(path.read_text()))
        assert video.scenes, path.name


@pytest.mark.skipif(not shutil.which("node"), reason="Node indisponível")
def test_25d_camera_keeps_screen_placement_and_damps_follow_deterministically():
    camera = (config.ROOT / "motion-canvas" / "engine" / "camera.js").as_uri()
    overlays = (config.ROOT / "motion-canvas" / "engine" / "overlays.js").as_uri()
    subprocess.run(["node", "--input-type=module", "-e", f"""
      import assert from 'node:assert/strict';
      import {{cameraAt}} from {json.dumps(camera)};
      import {{project}} from {json.dumps(overlays)};
      const target = (_, t) => ({{x: t * 260, y: 0, perspective: 0.5, distance: 5}});
      const camera = {{start: {{x:0, y:0}}, moves: [{{type:'follow', target:'p', start: 0,
          dur:2, frame_y:0.5, damping:0.25, dead_zone:[0.04,0], autofocus:true}}]}};
      const at = t => cameraAt(camera, t, target, 1080);
      assert.equal(at(0.2).x, 0);
      const middle = at(1);
      assert.ok(middle.x > 80 && middle.x < 160);
      assert.equal(middle.focusDistance, 2.5);
      assert.equal(at(2).focusDistance, 5);
      assert.ok(at(1.9).x > middle.x);
      assert.deepEqual(at(1), middle);
      const cut = cameraAt({{moves:[{{type:'cut', target:'p', start:0, frame_x:0.65,
          frame_y:0.67, zoom:2}}]}}, 0, target, 1080);
      const point = project(cut, 0, 0, 0.5);
      assert.ok(Math.abs(point.x - 0.65 * 1080) < 1e-8);
      assert.ok(Math.abs(point.y - 0.67 * 1920) < 1e-8);
    """], check=True)


@needs_engine
def test_25d_depth_and_fog_use_the_native_storyboard_renderer(tmp_path):
    board = {"title": "Profundidade", "scenes": [{
        "id": "a", "start": 0, "end": 1, "environment": {"type": "studio", "color": "#202020"},
        "camera": {"start": {"height": 0.6}},
        "perspective": {"focal_length": 5, "fog": {"near": 0, "far": 5, "color": "#1684fb", "strength": 1}},
        "objects": [
            {"id": "near", "asset": "crate", "x": -1.2, "size": [1.2, 1.2], "shadow": False},
            {"id": "far", "asset": "crate", "x": 2.4, "size": [1.2, 1.2], "distance": 5, "shadow": False},
        ],
    }]}
    spec, _ = motion.prepare(schema.validate(board).model_dump(mode="json", exclude_none=True), [[]], [1])
    dest = tmp_path / "depth.jpg"
    asyncio.run(motion.still(spec, 0.5, dest, 540, 960))
    row = cv2.imread(str(dest))[480].astype(int)
    blue = (row[:, 0] > 150) & (row[:, 0] - row[:, 2] > 90)
    near = (row[:, 2] - row[:, 0] > 25) & (row[:, 2] > 80)
    foreground_width = near[:240].sum()
    assert foreground_width > 100
    assert blue[300:].sum() == pytest.approx(foreground_width / 2, rel=0.15)


def test_catalog_schema_and_engine_agree_on_assets():
    engine = (config.ROOT / "motion-canvas" / "engine" / "objects.js").read_text()
    drawn = set(re.findall(r"^  (\w+): \{\n    size:", engine, re.M))
    svgs = set(catalog.svg_ids())
    assert set(catalog.asset_ids()) == drawn | svgs
    assert not drawn & svgs and len(svgs) >= 60
    assert "air_conditioner" in catalog.prompt_catalog() and "trophy [0.25×0.35 2.5D]" in catalog.prompt_catalog()


def test_schema_rejects_unknown_targets_and_assets():
    data = json.loads((EXAMPLE / "ar-condicionado.json").read_text())
    data["scenes"][2]["overlays"][0]["target"] = "nao_existe"
    data["scenes"][0]["objects"][0]["asset"] = "piano"
    with pytest.raises(schema.ValidationError) as exc:
        schema.validate(data)
    text = schema.errors_text(exc.value)
    assert "nao_existe" in text and "asset" in text


def test_free_fall_numbers():
    f = physics.free_fall(28.8)
    assert abs(f["seconds"] - 2.42) < 0.01 and abs(f["kmh"] - 85.6) < 0.2
    video = schema.validate(json.loads((EXAMPLE / "ar-condicionado.json").read_text()))
    facts = physics.fall_facts(video)
    assert any("28.8 m" in f["claim"] and f["kind"] == "calculation" for f in facts)


def test_prepare_syncs_scenes_and_words_with_narration():
    data = {"schema_version": 1, "characters": [], "scenes": [
        {"id": "a", "start": 0, "end": 9, "objects": [{"id": "box", "asset": "crate",
                                                      "actions": [{"type": "fall", "at_word": "caiu"}]}]},
        {"id": "b", "start": 9, "end": 20, "overlays": [{"type": "title", "text": "x", "at_word": "nada"}]},
    ]}
    words = [[{"text": "A", "start": 0.0, "end": 0.2}, {"text": "caixa", "start": 0.25, "end": 0.6},
              {"text": "caiu!", "start": 0.7, "end": 1.0}], [{"text": "Fim.", "start": 0.1, "end": 0.4}]]
    spec, warnings = motion.prepare(data, words, [1.5, 1.0])
    assert [(s["start"], s["end"]) for s in spec["scenes"]] == [(0.0, 1.5), (1.5, 2.5)]
    assert spec["scenes"][0]["objects"][0]["actions"][0]["start"] == 0.7
    assert spec["captions"]["words"][-1] == {"text": "Fim.", "start": 1.6, "end": 1.9}
    assert warnings and "nada" in warnings[0]


@needs_ffmpeg
@needs_engine
def test_three_layer_reveals_an_animated_shape_at_the_spoken_word(tmp_path):
    video = schema.validate({"captions": {"enabled": False}, "scenes": [{
        "id": "three", "start": 0, "end": 2, "environment": {"type": "studio", "color": "#253347"},
        "layer_3d": {"objects": [{
            "shape": "box", "color": "#E57631", "spin": [0, 90, 0],
            "reveal": {"at_word": "caixa", "dur": 0.2},
        }]},
    }]})
    assert not animated.auto_checks(video, [])
    spec, warnings = motion.prepare(video.model_dump(exclude_none=True),
                                    [[{"text": "Caixa!", "start": 0.5, "end": 0.7}]], [2])
    assert not warnings
    reveal = spec["scenes"][0]["layer_3d"]["objects"][0]["reveal"]
    assert reveal["start"] == 0.5
    clips = asyncio.run(motion.render_scenes(spec, tmp_path, width=180, height=320, fps=12))
    capture = cv2.VideoCapture(str(clips[0]))

    def orange_pixels(index):
        capture.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, image = capture.read()
        assert ok
        blue, green, red = (channel.astype(int) for channel in cv2.split(image))
        return ((red > green + 25) & (green > blue + 15)).sum()

    try:
        assert orange_pixels(4) == 0
        first_view, second_view = orange_pixels(10), orange_pixels(15)
        assert min(first_view, second_view) > 500
        assert abs(first_view - second_view) > 100
    finally:
        capture.release()


def test_review_sheet_samples_both_sides_of_a_word_synced_cut():
    data = {"scenes": [
        {"id": "abertura", "start": 0, "end": 2.02,
         "camera": {"moves": [{"type": "cut", "at_word": "caiu"}]}},
        {"id": "reacao", "start": 2.02, "end": 3},
    ]}
    words = [[{"text": "caiu", "start": 0.72, "end": 0.98}], []]
    spec, warnings = motion.prepare(data, words, [2.02, 0.98])

    frames = dict(animated._review_samples(spec, fps=15))
    assert not warnings
    assert frames[0] == frames[9] == frames[10] == frames[11] == "abertura"
    assert frames[30] == "abertura" and frames[31] == "reacao"
    assert max(frames) == 44


def test_auto_checks_flag_static_scenes_and_unshown_numbers():
    video = schema.validate({"schema_version": 1, "scenes": [
        {"id": "parada", "start": 0, "end": 3, "narration": "São 86 km/h."},
        {"id": "viva", "start": 3, "end": 5, "camera": {"moves": [{"type": "zoom", "start": 0, "zoom": 1.3}]}},
    ]})
    issues = animated.auto_checks(video, [(3.2, 1.8)])
    problems = {(i["scene"], i["problem"].split(" ")[0]) for i in issues}
    assert ("parada", "cena") in problems and ("parada", "a") in problems and ("viva", "1.8") in problems


SCRIPT = {
    "title": "E se uma caixa caísse da prateleira? #shorts",
    "description": "Teste.", "tags": ["teste"], "cover_text": "a [queda]",
    "scenes": [
        {"narration": "Uma caixa está na beira da prateleira.", "visual": "caixa balança"},
        {"narration": "Ela cai três metros em menos de um segundo.", "visual": "caixa cai com velocímetro"},
        {"narration": "E chega ao chão a vinte e oito quilômetros por hora.", "visual": "impacto e número"},
    ],
}


def _storyboard(n):
    scenes = [
        {"id": "s1", "start": 0, "end": 1, "environment": {"type": "room"},
         "characters": [{"ref": "ana", "x": -1.2, "actions": [{"type": "look_up", "start": 0.1}]}],
         "objects": [{"id": "box", "asset": "crate", "x": 0.6, "height": 3,
                      "actions": [{"type": "wobble", "start": 0, "end": 1}]}],
         "overlays": [{"type": "title", "text": "E se a [caixa] caísse?", "start": 0}]},
        {"id": "s2", "start": 1, "end": 2, "environment": {"type": "room"},
         "objects": [{"id": "box", "asset": "crate", "x": 0.6, "height": 3,
                      "actions": [{"type": "fall", "at_word": "cai"}]}],
         "camera": {"moves": [{"type": "cut", "target": "box", "start": 0, "zoom": 2},
                              {"type": "follow", "target": "box", "start": 0}]},
         "overlays": [{"type": "speed", "target": "box", "start": 0}, {"type": "distance", "target": "box", "start": 0}]},
        {"id": "s3", "start": 2, "end": 3, "environment": {"type": "studio"},
         "overlays": [{"type": "counter", "from": 0, "to": 28, "suffix": " km/h", "start": 0}],
         "camera": {"moves": [{"type": "zoom", "start": 0, "zoom": 1.2}]}},
    ]
    return {"schema_version": 1, "characters": [{"id": "ana", "look": {"hair_style": "bun"}}],
            "captions": {"emphasis": ["metros"], "fixed_position": True}, "cover_time": 0.5, "scenes": scenes[:n]}


@needs_ffmpeg
@needs_engine
def test_animated_short_end_to_end(channel, monkeypatch):
    calls = []

    async def text(self, stage_key, prompt, *, image=None):
        calls.append(stage_key)
        if "BIBLE-RESEARCH" in prompt:
            assert "uma caixa caindo" in prompt and "English" in prompt  # pesquisa própria do canal
            return json.dumps({"question": "Quão rápido cai?", "facts": [
                {"claim": "3 m de queda levam 0,78 s", "kind": "calculation", "value": 0.78}], "safety": "", "avoid": []})
        if "pesquisador" in prompt:
            return json.dumps({"question": "Quão rápido cai?", "facts": [
                {"claim": "3 m de queda levam 0,78 s", "kind": "calculation", "value": 0.78}], "safety": "", "avoid": []})
        if "prepara os objetos" in prompt:
            assert "caixa" in prompt and "crate [" in prompt  # roteiro e catálogo chegam ao plano de objetos
            return json.dumps({"reuse": [{"need": "a caixa", "asset": "crate"}], "new": []})
        if "diretor visual" in prompt:
            assert "Palavras:" in prompt and "crate" in prompt  # tempos da fala e catálogo chegam ao storyboard
            assert "vai em English" in prompt  # textos da tela no idioma do canal
            assert "a caixa: use crate" in prompt  # o plano de objetos chega ao storyboard
            return json.dumps(_storyboard(3))
        if "editor de qualidade" in prompt:
            assert image is not None and image.is_file()
            assert "s1 (" in prompt and "s3 (" in prompt
            return json.dumps({"score": 9, "issues": []})
        if "editor-chefe" in prompt:
            return json.dumps({"score": 9, "scores": {}, "issues": []})
        assert "FATOS DA PESQUISA" in prompt  # o roteiro recebe a pesquisa
        return json.dumps(SCRIPT, ensure_ascii=False)

    async def synthesize(text_, dest, opts, providers_cfg):
        plain = tts.strip_tags(text_)
        seconds = max(1.0, len(plain.split()) * 0.12)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=f=220:d={seconds}", "-ac", "1",
                        str(dest)], check=True)
        return tts.even_words(plain, seconds)

    monkeypatch.setattr(core.Ctx, "text", text)
    monkeypatch.setattr(tts, "synthesize", synthesize)
    cfg = config.load()
    ch = cfg["channels"][channel]
    ch["review"].update(require_approval=False, approve_before_render=False)
    ch["creative"].update(sound=False, review_script=True)
    ch["language"] = "English"
    ch["prompts"]["animated_research"] = "BIBLE-RESEARCH {channel} {topic} in {language}"
    ch["animated"].update(accent="#D4A54A", accent2="#F4E6CA", locale="en-US")
    ch["models"]["critica"]["provider"] = "codex"
    config.save(cfg)

    job = db.create_job(channel, topic="uma caixa caindo da prateleira", kind="animado")
    asyncio.run(asyncio.wait_for(run_job(job["id"]), timeout=900))
    job = db.get_job(job["id"])
    errors = [e["message"] for e in db.get_logs(job["id"]) if e["level"] == "error"]
    assert job["status"] == "done", (job.get("error"), errors)
    assert [s for s in config.stages_for("animado") if job["stages"][s]["status"] != "done"] == []
    assert "roteiro" in calls and calls.count("critica") >= 2  # revisor do roteiro e de qualidade

    d = job["data"]
    jdir = config.JOBS_DIR / job["id"]
    assert d["research"]["facts"] and d["qa"]["score"] == 9 and d["assets"]["catalog"] == {"crate": 2}
    assert d["assets"]["reuse"] == [{"need": "a caixa", "asset": "crate"}] and d["assets"]["new"] == []
    board = json.loads((jdir / "storyboard.json").read_text())
    assert board["theme"] == {"accent": "#D4A54A", "accent2": "#F4E6CA", "locale": "en-US"}
    assert any(f["kind"] == "calculation" and "3.0 m" in f["claim"] for f in board["facts"])
    final = jdir / "final.mp4"
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
                                      str(final)], capture_output=True, text=True, check=True).stdout)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (1080, 1920)
    assert {s["codec_type"] for s in info["streams"]} == {"video", "audio"}
    assert abs(float(info["format"]["duration"]) - sum(d["durations"])) < 0.2
    assert (jdir / "preview.mp4").is_file() and (jdir / "cover" / "cover.jpg").is_file()

    # mudar uma cena re-renderiza só ela; as outras vêm do cache
    parts = sorted((jdir / "motion" / "final").glob("*.mp4"))
    board["scenes"][2]["environment"]["color"] = "#334155"
    (jdir / "storyboard.json").write_text(json.dumps(board))
    c = core.Ctx(job, config.load())
    asyncio.run(animated.render_final(c, lambda m: None))
    after = sorted((jdir / "motion" / "final").glob("*.mp4"))
    assert len(set(parts) & set(after)) == 2 and len(after) == 3


def test_published_json_schema_is_current():
    """docs/motion/schema.v1.json é gerado do código; se o schema mudar, regenere o arquivo."""
    published = json.loads((config.ROOT / "docs" / "motion" / "schema.v1.json").read_text())
    assert published == schema.json_schema()


def test_clean_drops_ai_noise_before_validation():
    """A IA costuma escrever 0 ou null em campos opcionais; isso não deve derrubar o storyboard."""
    scene = {"id": "a", "start": 0, "end": 2, "enter": {"type": "cut", "dur": 0},
             "time_warp": [{"start": 0, "end": 1, "rate": 0}], "camera": {"moves": [
                 {"type": "zoom", "start": 0.5, "end": 0.2, "zoom": 1.2, "dur": 0, "target": None}]}}
    video = schema.validate({"schema_version": 1, "scenes": [scene]})
    sc = video.scenes[0]
    assert sc.enter.dur == 0.35 and sc.time_warp == [] and sc.camera.moves[0].end is None


def test_user_svg_assets_join_the_catalog(tmp_path, monkeypatch):
    user = tmp_path / "motion-assets"
    (user / "svg").mkdir(parents=True)
    (user / "svg" / "lamp.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 20"><rect width="10" height="20" fill="#123456"/></svg>')
    (user / "registry.json").write_text(json.dumps({"assets": [
        {"id": "lamp", "size_m": [0.2, 0.4], "svg": "svg/lamp.svg", "tint": ["#123456"]},
        {"id": "escape", "size_m": [1, 1], "svg": "../../etc/passwd.svg"},
        {"id": "nosvg", "size_m": [1, 1]},
    ]}))
    monkeypatch.setattr(catalog, "USER_REGISTRY", user / "registry.json")
    catalog.registry.cache_clear()
    try:
        assert "lamp" in catalog.svg_ids() and not {"escape", "nosvg"} & set(catalog.asset_ids())
        assert catalog.svg_assets({"lamp"})["lamp"]["tint"] == ["#123456"]
        assert "lamp [0.2×0.4 2.5D]" in catalog.prompt_catalog()
    finally:
        catalog.registry.cache_clear()


def test_layer_3d_accepts_catalog_svgs_only():
    base = {"title": "t", "scenes": [{"id": "a", "start": 0, "end": 2, "layer_3d": {"objects": [{"asset": "trophy"}]}}]}
    schema.validate(base)
    for obj in ({"asset": "crate"}, {"shape": "box", "asset": "trophy"}, {}):
        base["scenes"][0]["layer_3d"]["objects"] = [obj]
        with pytest.raises(schema.ValidationError):
            schema.validate(base)


@needs_engine
def test_svg_objects_render_in_2_5d_with_tint(tmp_path):
    def frame(color, yaw):
        spec = {"upm": 200, "captions": {"enabled": False, "words": []},
                "svg_assets": catalog.svg_assets({"check_badge"}),
                "scenes": [{"id": "a", "start": 0, "end": 1, "environment": {"type": "studio", "color": "#FFFFFF"},
                            "camera": {"start": {"x": 0, "height": 1, "zoom": 2}},
                            "objects": [{"id": "b", "asset": "check_badge", "height": 0.7, "scale": 4,
                                         "shadow": False, "color": color, "yaw": yaw}]}]}
        dest = tmp_path / f"{color}{yaw}.jpg"
        asyncio.run(motion.still(spec, 0.5, dest, 540, 960))
        bgr = cv2.imread(str(dest))
        return bgr[:, :, ::-1].astype(int)  # RGB

    green = frame(None, 0)
    blue = frame("#2563EB", 0)
    r, g, b = green[420, 190]
    assert g > r + 60 and g > b + 40  # o selo verde aparece
    r, g, b = blue[420, 190]
    assert b > r + 60  # tingido de azul
    turned = frame(None, -60)
    width = lambda im: int(((im[420, :, 1] - im[420, :, 0]) > 40).sum())
    assert width(turned) < width(green) * 0.8  # girado em 3D: a frente encolhe


def test_svg_sanitizer_keeps_only_safe_shapes():
    from shortpipeline.motion import svgmake

    dirty = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50" onload="alert(1)">'
             '<script>alert(1)</script><style>*{}</style>'
             '<rect width="100" height="50" fill="#112233" onclick="x()" style="fill:red"/>'
             '<circle cx="20" cy="20" r="10" fill="url(#g)" stroke="#FFFFFF" stroke-width="4"/>'
             '<foreignObject><div/></foreignObject><image href="http://x/y.png"/>'
             '<g transform="translate(5 5)"><path d="M0 0L10 10z" fill="javascript:x"/><text>oi</text></g></svg>')
    clean, size = svgmake.sanitize(dirty)
    assert size == (100, 50)
    for bad in ("script", "style", "onload", "onclick", "url(", "foreignObject", "image", "href", "javascript", "<text"):
        assert bad not in clean
    assert '<rect width="100" height="50" fill="#112233"/>' in clean and 'stroke="#FFFFFF"' in clean
    for broken in ("", "<svg/>", '<!DOCTYPE x [<!ENTITY a "b">]><svg viewBox="0 0 1 1"/>', "<html/>",
                   '<svg viewBox="0 0 10 10"><rect width="1" height="1"/></svg>'):
        with pytest.raises(svgmake.SvgError):
            svgmake.sanitize(broken)
    assert svgmake.tints('<rect fill="#AA0000"/><rect fill="#550000"/>', "#aa0000", "#550000") == ["#AA0000", "#550000"]
    assert svgmake.tints('<rect fill="#AA0000"/>', "#123456", "#AA0000") == []


def test_assets_stage_reuses_catalog_and_draws_missing_svgs(channel, tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "USER_REGISTRY", tmp_path / "motion-assets" / "registry.json")
    catalog.registry.cache_clear()
    good = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 400"><rect x="20" y="0" width="160" height="400" '
            'rx="30" fill="#7C3AED"/><rect x="120" y="0" width="60" height="400" rx="30" fill="#5B21B6"/>'
            '<circle cx="100" cy="120" r="40" fill="#FDE047"/><rect x="60" y="250" width="80" height="20" fill="#fff"/></svg>')
    answers = iter([
        json.dumps({"reuse": [{"need": "o dinheiro", "asset": "money_bag"}, {"need": "x", "asset": "nao_existe"}],
                    "new": [{"id": "Lava Lamp!", "label": "luminária de lava", "tags": ["luminária"],
                             "size_m": [0.15, 0.9], "description": "luminária roxa com bolhas amarelas"},
                            {"id": "phone", "label": "orelhão", "size_m": [1, 2], "description": "telefone público"}]}),
        json.dumps({"svg": good, "main_color": "#7c3aed", "shade_color": "#5B21B6"}),
        "isto não é json",
        json.dumps({"svg": "<svg viewBox='0 0 1 1'/>"}),
        json.dumps({"svg": "<html/>"}),
    ])
    prompts_seen = []

    async def text(self, stage_key, prompt, *, image=None):
        prompts_seen.append(prompt)
        return next(answers)

    monkeypatch.setattr(core.Ctx, "text", text)
    cfg = config.load()
    cfg["channels"][channel]["models"]["critica"]["provider"] = "claude"  # sem revisão por imagem
    cfg["channels"][channel]["animated"]["svg_max_new"] = 2
    config.save(cfg)
    job = db.create_job(channel, topic="t", kind="animado")
    c = core.Ctx(job, config.load())
    c.save(script={"title": "t", "scenes": [{"narration": "A luminária de lava parece mágica", "visual": "a luminária"}]})
    try:
        asyncio.run(animated.stage_assets(c))
        a = c.data["assets"]
        assert a["reuse"] == [{"need": "o dinheiro", "asset": "money_bag"}]
        assert [n["id"] for n in a["new"]] == ["lava_lamp"] and a["failed"] == ["orelhão"]
        assert a["new"][0]["size_m"] == [0.15, 0.3]  # altura segue a proporção do desenho
        reg = json.loads(catalog.USER_REGISTRY.read_text())
        assert reg["assets"][0]["tint"] == ["#7C3AED", "#5B21B6"]
        assert "lava_lamp" in catalog.svg_ids() and "lava_lamp [0.15×0.3 2.5D]" in catalog.prompt_catalog()
        assert "recusado" in prompts_seen[3]  # a recusa volta para a IA corrigir
        # o storyboard aceita o objeto recém-criado
        schema.validate({"title": "t", "scenes": [{"id": "a", "start": 0, "end": 1,
                                                    "objects": [{"id": "l", "asset": "lava_lamp"}]}]})
        assert "luminária de lava: use lava_lamp" in animated._assets_hint(c)
    finally:
        catalog.registry.cache_clear()


def test_repair_fixes_mechanical_storyboard_errors_without_ai():
    data = {"title": "t", "characters": [
        {"id": "goliath", "look": {"build": "muscular", "height": 2.9, "backpack": True, "hair_style": "braids"}},
        {"id": "david", "look": {"build": "thin"}}],
        "scenes": [
            {"id": "s1", "start": 0, "end": 3, "enter": {"type": "slide", "dir": 2},
             "environment": {"type": "nature", "seed": 42, "trees": "many", "made_up": 1},
             "characters": [{"ref": "goliath", "x": 0, "facing": "left"}, {"ref": "david", "x": 2, "facing": "right"}],
             "overlays": [{"type": "title", "text": "Forty days", "start": 0, "size": 0.05},
                          {"type": "title", "text": "Giant", "start": 1, "size": 64.6}]},
            {"id": "s2", "start": 3, "end": 6, "enter": {"type": "slide", "dir": -0.4},
             "overlays": [{"type": "callout", "text": "x", "target": "nobody", "start": 0}]}]}
    fixed, fixes = schema.repair(data)
    look = fixed["characters"][0]["look"]
    assert look["height"] == 2.2 and look["build"] == "broad" and "backpack" not in look and "hair_style" not in look
    assert fixed["characters"][1]["look"]["build"] == "slim"
    assert [ch["facing"] for ch in fixed["scenes"][0]["characters"]] == [-1, 1]
    sc = fixed["scenes"][0]
    assert sc["enter"]["dir"] == 1 and fixed["scenes"][1]["enter"]["dir"] == -1
    assert [o["size"] for o in sc["overlays"]] == [24, 65]
    assert not {"seed", "trees", "made_up"} & set(sc["environment"])
    assert len(fixes) >= 10
    # conteúdo (alvo que não existe) não é "consertado": continua indo para a IA
    with pytest.raises(schema.ValidationError) as exc:
        schema.validate(fixed)
    assert "nobody" in schema.errors_text(exc.value)
    del fixed["scenes"][1]["overlays"][0]["target"]
    schema.validate(fixed)


@pytest.mark.parametrize(("report", "paused"), [
    ({"score": None, "visual_reviewed": False}, True),
    ({"score": 9, "visual_reviewed": False}, True),
    ({"score": 6, "visual_reviewed": True}, True),
    ({"score": 7, "visual_reviewed": True}, False),
])
def test_animated_quality_gate(channel, monkeypatch, report, paused):
    from shortpipeline.pipeline import runner

    async def quality(ctx):
        ctx.save(qa=report)

    async def noop(_ctx):
        pass

    stages = config.stages_for("animado")
    monkeypatch.setattr(runner, "STAGE_FUNCS", {stage: noop for stage in stages} | {"qualidade": quality})
    job = db.create_job(channel, kind="animado")
    asyncio.run(run_job(job["id"]))
    saved = db.get_job(job["id"])
    if paused:
        assert saved["status"] == "waiting_approval"
        assert saved["stage"] == "qualidade"
        assert saved["stages"]["qualidade"]["status"] == "review_pending"
        assert saved["stages"]["render"]["status"] == "pending"
    else:
        assert saved["status"] == "done"
