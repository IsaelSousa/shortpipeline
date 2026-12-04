"""Autenticidade visual: câmeras por cena, banco de imagens reais, lugares fixos e revisão de defeitos."""

import asyncio
import json
import subprocess
from pathlib import Path

import httpx
import pytest
from conftest import needs_ffmpeg

from shortpipeline import config, looks, render
from shortpipeline.pipeline import assembly, core, media
from shortpipeline.providers import stock


def _channel(**look):
    return {"look": {**config.look_defaults(["phone", "cctv"], "phone"), **look}}


def test_scene_look_uses_the_script_choice_only_when_the_channel_allows_it():
    ch = _channel()
    assert looks.scene_look(ch, {"look": "cctv"}) == "cctv"
    assert looks.scene_look(ch, {"look": "vhs"}) == "phone"
    assert looks.scene_look(ch, {}) == "phone"
    assert looks.scene_look(_channel(enabled=False), {"look": "cctv"}) is None


def test_photo_real_turns_the_channel_style_into_palette_only():
    suffix = looks.prompt_suffix("phone", "dark horror illustration", True)
    assert looks.LOOKS["phone"]["prompt"] in suffix
    assert "Color palette and mood only" in suffix and "dark horror illustration" in suffix
    assert looks.ANTI_AI in suffix
    assert looks.prompt_suffix(None, "neon 3D render", True) == ". Style: neon 3D render"
    assert "ignore any medium" not in looks.prompt_suffix("phone", "neon 3D render", False)


def test_every_template_offers_only_known_looks(fresh_config):
    cfg = fresh_config.load()
    templates = [*cfg["channels"].values(), fresh_config.new_channel_config("Qualquer")]
    for ch in templates:
        assert ch["look"]["enabled"] and ch["look"]["default"] in looks.LOOKS
        assert ch["look"]["allowed"] and set(ch["look"]["allowed"]) <= set(looks.LOOKS)


def test_old_configs_gain_the_look_block_by_sound_style(fresh_config):
    cfg = fresh_config.load()
    old = fresh_config.new_channel_config("Antigo")
    old.pop("look")
    old["creative"]["sound_style"] = "terror"
    cfg["channels"]["antigo"] = old
    fresh_config.save(cfg)
    assert "cctv" in fresh_config.load()["channels"]["antigo"]["look"]["allowed"]


@needs_ffmpeg
@pytest.mark.parametrize("look", list(looks.LOOKS))
def test_each_look_renders_a_scene(tmp_path, look):
    image = tmp_path / "in.png"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=720x1280", "-frames:v", "1",
                    str(image)], check=True)
    spec = {"id": look, "intensity": 0.8, "handheld": looks.LOOKS[look]["handheld"], "seed": 7}
    dest = tmp_path / "out.mp4"
    asyncio.run(render.scene_clip(image, 1.2, 0, dest, (270, 480), [0.6, 0.6], fps=30, look=spec))
    frames = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                             "stream=nb_read_frames,width,height", "-of", "json", str(dest)],
                            capture_output=True, text=True, check=True).stdout
    stream = json.loads(frames)["streams"][0]
    assert (stream["width"], stream["height"]) == (270, 480)
    assert int(stream["nb_read_frames"]) == 36


@needs_ffmpeg
def test_stock_video_gets_the_scene_look(tmp_path):
    source = tmp_path / "in.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=360x640:d=1:r=30",
                    str(source)], check=True)
    dest = tmp_path / "out.mp4"
    asyncio.run(render.scene_video_clip(source, 1.5, dest, (270, 480), fps=30,
                                        look={"id": "vhs", "intensity": 0.6, "handheld": 0, "seed": 1}))
    assert dest.stat().st_size > 1000


def _mock_http(monkeypatch, handler):
    real = httpx.AsyncClient
    monkeypatch.setattr(stock.httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(handler), **kw))


def test_stock_prefers_a_long_enough_portrait_video(monkeypatch):
    def handler(request):
        assert request.headers["Authorization"] == "key"
        assert request.url.params["orientation"] == "portrait"
        return httpx.Response(200, json={"videos": [
            {"id": 1, "duration": 3, "url": "https://pexels.test/1", "user": {"name": "Ana"},
             "video_files": [{"link": "https://v/1.mp4", "file_type": "video/mp4", "width": 1080, "height": 1920}]},
            {"id": 2, "duration": 12, "url": "https://pexels.test/2", "user": {"name": "Bia"},
             "video_files": [{"link": "https://v/2.mp4", "file_type": "video/mp4", "width": 1080, "height": 1920}]},
            {"id": 3, "duration": 30, "url": "https://pexels.test/3", "user": {"name": "Caio"},
             "video_files": [{"link": "https://v/3.mp4", "file_type": "video/mp4", "width": 1920, "height": 1080}]},
        ]})

    _mock_http(monkeypatch, handler)
    item = asyncio.run(stock.search("rain window", {"pexels": {"api_key": "key"}}, need=6,
                                    providers=["pexels"]))
    assert item["id"] == "pexels-v2" and item["credit"] == "Bia / Pexels" and not item["attribution"]


def test_wikimedia_keeps_only_free_licenses_and_flags_attribution(monkeypatch):
    def page(pid, lic, w=900, h=1600):
        return {"pageid": pid, "title": f"File:Foto {pid}.jpg", "imageinfo": [{
            "mime": "image/jpeg", "thumburl": f"https://up/{pid}.jpg", "thumbwidth": w, "thumbheight": h,
            "descriptionurl": f"https://commons/{pid}",
            "extmetadata": {"LicenseShortName": {"value": lic}, "Artist": {"value": "<a href='x'>Rui</a>"}}}]}

    def handler(request):
        assert "commons.wikimedia.org" in str(request.url)
        return httpx.Response(200, json={"query": {"pages": {
            "1": page(1, "CC BY-NC-SA 4.0"), "2": page(2, "All rights reserved"), "3": page(3, "CC BY-SA 4.0")}}})

    _mock_http(monkeypatch, handler)
    item = asyncio.run(stock.search("old cemetery", {}, prefer_video=False))
    assert item["id"] == "wikimedia-3" and item["attribution"]
    assert "Rui" in item["credit"] and "CC BY-SA 4.0" in item["credit"]
    assert assembly.media_credits({"scenes": [{"media": item}, {"media": {"credit": "x", "attribution": False}}]}) \
        == f"Créditos de imagem:\n- {item['credit']}"


def test_stock_without_keys_only_asks_wikimedia(monkeypatch):
    seen = []

    def handler(request):
        seen.append(request.url.host)
        return httpx.Response(200, json={"query": {"pages": {}}})

    _mock_http(monkeypatch, handler)
    assert asyncio.run(stock.search("city at night", {})) is None
    assert seen == ["commons.wikimedia.org"]


class _Ctx:
    """O mínimo de Ctx que stage_imagens usa."""

    def __init__(self, tmp_path, ch, script):
        self.ch, self.dir, self.kind, self.aspect = ch, tmp_path, "short", "9:16"
        self.cfg = {"general": {"image_concurrency": 1}, "providers": {}}
        self.data = {"script": script, "durations": [2.0] * len(script["scenes"])}
        self.logs = []

    def creative(self):
        return self.ch["creative"]

    def save(self, **kw):
        self.data.update(kw)

    def log(self, msg, level="info"):
        self.logs.append((level, msg))

    def detail(self, msg):
        pass


def _stage_channel(**look):
    ch = config.new_channel_config("Teste")
    ch["look"].update({"qa": {"enabled": False, "retries": 0}, **look})
    ch["models"]["imagens"]["provider"] = "codex"
    return ch


def test_locations_become_references_and_prompts_carry_the_camera(tmp_path, monkeypatch):
    calls = []

    async def fake_gen(c, prompt, dest, label, aspect=None, refs=None):
        calls.append((dest.name, prompt, [r.name for r in refs or []]))
        out = dest.with_suffix(".png")
        out.write_bytes(b"png")
        return out

    monkeypatch.setattr(media, "gen_image", fake_gen)
    script = {"locations": [{"name": "Capela", "look": "small white chapel with a broken bell"}], "scenes": [
        {"narration": "a", "image_prompt": "a chapel at dusk", "location": "Capela", "look": "phone"},
        {"narration": "b", "image_prompt": "a door", "location": "capela", "look": "archive"},
        {"narration": "c", "image_prompt": "a road"},
    ]}
    c = _Ctx(tmp_path, _stage_channel(), script)
    asyncio.run(media.stage_imagens(c))
    by_name = {name: (prompt, refs) for name, prompt, refs in calls}
    assert by_name["00"][1] == [] and by_name["01"][1] == ["00.png"]
    assert "Place (keep exactly this look): Capela: small white chapel" in by_name["01"][0]
    assert looks.LOOKS["phone"]["prompt"] in by_name["00"][0]
    assert looks.LOOKS["archive"]["prompt"] in by_name["01"][0]
    assert len(c.data["images"]) == 3


def test_stock_scene_falls_back_to_a_generated_image(tmp_path, monkeypatch):
    async def fake_gen(c, prompt, dest, label, aspect=None, refs=None):
        out = dest.with_suffix(".png")
        out.write_bytes(b"png")
        return out

    async def nothing(*args, **kwargs):
        return None

    monkeypatch.setattr(media, "gen_image", fake_gen)
    monkeypatch.setattr(stock, "search", nothing)
    script = {"scenes": [{"narration": "a", "image_prompt": "rain", "source": "stock", "stock_query": "rain window"}]}
    c = _Ctx(tmp_path, _stage_channel(), script)
    asyncio.run(media.stage_imagens(c))
    assert Path(c.data["images"][0]).name == "00.png"
    assert "media" not in script["scenes"][0]
    assert any("nada no banco" in msg for _, msg in c.logs)


@needs_ffmpeg
def test_stock_scene_uses_the_downloaded_video(tmp_path, monkeypatch):
    clip = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=360x640:d=1:r=30", str(clip)],
                   check=True)

    async def found(*args, **kwargs):
        return {"kind": "video", "url": "https://v/1.mp4", "width": 360, "height": 640, "id": "pexels-v9",
                "credit": "Ana / Pexels", "source_url": "https://pexels.test/9", "attribution": False,
                "provider": "pexels"}

    async def download(item, folder):
        dest = folder / "download.mp4"
        dest.write_bytes(clip.read_bytes())
        return dest

    async def no_gen(*args, **kwargs):
        raise AssertionError("não devia gerar imagem")

    monkeypatch.setattr(stock, "search", found)
    monkeypatch.setattr(stock, "download", download)
    monkeypatch.setattr(media, "gen_image", no_gen)
    script = {"scenes": [{"narration": "a", "image_prompt": "rain", "source": "stock", "stock_query": "rain"}]}
    job = tmp_path / "job"
    job.mkdir()
    c = _Ctx(job, _stage_channel(), script)
    asyncio.run(media.stage_imagens(c))
    m = script["scenes"][0]["media"]
    assert m["kind"] == "video" and m["stock"] == "pexels" and m["stock_id"] == "pexels-v9"
    assert render.scene_media_path(job, m["file"]).suffix == ".mp4"
    assert Path(c.data["images"][0]).suffix == ".jpg"


def test_qa_regenerates_once_with_the_fix(tmp_path, monkeypatch):
    prompts = []

    async def fake_gen(c, prompt, dest, label, aspect=None, refs=None):
        prompts.append(prompt)
        out = dest.with_suffix(".png")
        out.write_bytes(str(len(prompts)).encode())
        return out

    verdicts = iter([{"ok": False, "issues": ["six fingers"], "fix": "Show a normal hand."}])

    async def review(c, image, prompt):
        return next(verdicts, {"ok": True, "issues": [], "fix": ""})

    monkeypatch.setattr(media, "gen_image", fake_gen)
    monkeypatch.setattr(media, "review_image", review)
    ch = _stage_channel(qa={"enabled": True, "retries": 1})
    c = _Ctx(tmp_path, ch, {"scenes": []})
    out = asyncio.run(media.checked_image(c, "a hand", tmp_path / "00", "Imagem 1", []))
    assert prompts == ["a hand", "a hand Show a normal hand."]
    assert out.read_bytes() == b"2" and not list(tmp_path.glob("*rejected*"))


def test_script_prompt_asks_for_camera_stock_and_locations(channel):
    cfg = config.load()
    job = {"id": "x", "channel": channel, "kind": "short"}
    c = core.Ctx(job, cfg)
    from shortpipeline.pipeline import writing

    hint = "\n".join(writing.look_hint(c))
    assert '"look"' in hint and '"source": "stock"' in hint and '"locations"' in hint
    for look in cfg["channels"][channel]["look"]["allowed"]:
        assert f'"{look}"' in hint
