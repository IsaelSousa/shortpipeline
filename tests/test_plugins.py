"""Testes do mecanismo genérico de plugins (públicos, sem depender de plugins privados)."""

from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient

from shortpipeline import config, db, plugins
from shortpipeline.pipeline import Ctx, writing
from shortpipeline.server import app


def test_api_plugins_lists_reachable_assets():
    client = TestClient(app)
    res = client.get("/api/plugins")
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data.get("scripts"), list)
    assert isinstance(data.get("styles"), list)
    for url in [*data["scripts"], *data["styles"]]:
        assert client.get(url).status_code == 200, url


def test_plugin_hooks_are_noop_without_plugins(tmp_path, monkeypatch, channel):
    monkeypatch.setattr(plugins, "PLUGINS_DIR", tmp_path)
    assert plugins.discover() == []
    assert plugins.routers() == []
    assert plugins.web_assets(tmp_path) == {"scripts": [], "styles": []}
    assert plugins.apply_channel_defaults(channel, {"k": 1}) == {"k": 1}
    assert plugins.brand_rules(None) == []
    assert plugins.signoff_override(None) is None
    assert plugins.suppress_loop_ending(None) is False
    assert plugins.creative_hints(None) == []
    assert plugins.overlay_fps([]) is None

    cfg = config.load()
    job = db.create_job(channel, topic="teste")
    ctx = Ctx(job, cfg)
    assert writing.brand_rules(ctx) == ""
    hint = writing.creative_hint(ctx, "")
    assert "loop" in hint


def test_plugin_hooks_dispatch_to_discovered_module(tmp_path, monkeypatch, channel):
    mock_mod = SimpleNamespace(
        __name__="shortpipeline.plugins._mock",
        channel_defaults=lambda cid, base, ch=None: {**base, "extra": True} if cid == channel else base,
        clean_config=lambda cfg: cfg.setdefault("cleaned", True),
        brand_rules=lambda c: ["regra do plugin"],
        signoff_override=lambda c: "até a próxima",
        suppress_loop_ending=lambda c: True,
        creative_hints=lambda c: ["- instrução do plugin"],
        extend_timeline=lambda payload, **kw: payload.__setitem__("plugin_ext", {"ok": True}),
        prepare_render=lambda c, scenes, durs, timings: {"fps": 48},
        collect_overlay=lambda extra: extra.get("mock_overlay"),
        overlay_fps=lambda data: data.get("fps"),
        apply_render_overlay=lambda data, inputs, filters, source, nxt, frame, rate: ("[out]", nxt + 1),
    )
    monkeypatch.setattr(plugins, "discover", lambda: [mock_mod])

    assert plugins.apply_channel_defaults(channel, {"a": 1}) == {"a": 1, "extra": True}
    cfg = {}
    plugins.clean_config(cfg)
    assert cfg["cleaned"] is True

    loaded = config.load()
    job = db.create_job(channel, topic="teste")
    ctx = Ctx(job, loaded)
    assert "regra do plugin" in writing.brand_rules(ctx)
    assert 'até a próxima' in writing.brand_rules(ctx)
    hint = writing.creative_hint(ctx, "")
    assert "- instrução do plugin" in hint
    assert "emendar naturalmente na primeira" not in hint

    payload = {}
    plugins.extend_timeline(payload, job=job, channel=loaded["channels"][channel], scenes=[], durations=[], timings=[])
    assert payload["plugin_ext"] == {"ok": True}

    prepared = plugins.prepare_render(ctx, [], [], [])
    assert plugins.overlay_fps(prepared) == 48
    collected = plugins.collect_overlays(None, {"mock_overlay": {"fps": 50}})
    assert plugins.overlay_fps(collected) == 50
    label, nxt = plugins.apply_render_overlays(collected, [], [], "[bg]", 3, (1080, 1920), 50)
    assert (label, nxt) == ("[out]", 4)
