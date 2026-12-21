"""Local state must stay out of tracked files, API responses and desktop packages."""
import importlib.util
import json
from pathlib import Path

import pytest

from app import config
from app.api import config as config_api, ticker
from app.config import settings

ROOT = Path(__file__).resolve().parents[2]


def test_settings_and_hook_stay_local(api_client, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(config_api, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(settings, "NOTIFICATION_WEBHOOK_URL", "https://example.invalid/from-env")
    default = tmp_path / "thresholds.json"
    default.write_text('{"dte":{"target":32}}', encoding="utf-8")
    local = tmp_path / "thresholds.local.json"
    api = "/api/config/runtime"
    res = api_client.put(api, json={})
    assert res.status_code == 200
    assert "example.invalid" not in res.text
    assert "from-env" not in local.read_text(encoding="utf-8")
    hook = "https://example.invalid/demo-endpoint"
    res = api_client.put(api, json={"notification_webhook_url": hook})
    assert res.status_code == 200
    assert "example.invalid" not in res.text
    assert res.json()["config"]["notifications"]["webhook_masked"] == "***"
    assert json.loads(default.read_text(encoding="utf-8")) == {"dte": {"target": 32}}
    fresh = config.Settings(_env_file=None)
    fresh.load_configs()
    assert fresh.NOTIFICATION_WEBHOOK_URL == hook
    assert fresh.TARGET_DTE == 32
    assert api_client.put(api, json={"clear_webhook_url": True}).status_code == 200
    assert hook not in local.read_text(encoding="utf-8")


def test_universe_edits_are_private(api_client, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(ticker, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(settings, "tickers", ["SPY", "QQQ"])
    monkeypatch.setattr(settings, "ticker_metadata", {})
    assert api_client.put("/api/ticker/universe/QQQ/sector", json={"sector": "private"}).is_success
    assert api_client.delete("/api/ticker/universe/SPY").is_success
    assert {p.name for p in tmp_path.iterdir()} == {"ticker_metadata.local.json", "tickers.local.json"}
    fresh = config.Settings(_env_file=None)
    fresh.load_configs()
    assert fresh.tickers == ["QQQ"]
    assert fresh.ticker_metadata["QQQ"]["sector"] == "private"


def test_package_includes_only_public_defaults(tmp_path):
    spec = importlib.util.spec_from_file_location("build_desktop", ROOT / "build_desktop.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    source = tmp_path / "source"
    dest = tmp_path / "dest"
    build.copy_public_defaults(ROOT / "config", source)
    (source / "thresholds.local.json").write_text("{}", encoding="utf-8")
    (source / ".env").write_text("ignored", encoding="utf-8")
    build.copy_public_defaults(source, dest)
    assert {f.name for f in dest.iterdir()} == set(build.PUBLIC_CONFIG)
    (source / "thresholds.json").write_text('{"notifications":{"webhook_url":"private"}}', encoding="utf-8")
    with pytest.raises(ValueError, match="webhook"):
        build.copy_public_defaults(source, dest)


def test_demo_provenance(api_client):
    real = api_client.get("/api/config").json()["provider"]
    assert (real["source_label"], real["delay_label"]) == ("THETADATA FREE EOD", "1-DAY DELAYED")
    demo = api_client.get("/api/dashboard?force_mock=true").json()["provider"]
    assert (demo["source_label"], demo["delay_label"]) == ("DEMO DATA", "SYNTHETIC")
    curve = api_client.get("/api/ticker/NVDA/term-structure?force_mock=true").json()
    assert curve["source"] == "DEMO DATA"


def test_desktop_readme_and_config_copy(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("build_desktop", ROOT / "build_desktop.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    monkeypatch.setattr(build, "DIST_APP_DIR", tmp_path)
    build.finalize_dist_folder()
    assert (tmp_path / "LICENSE").is_file()
    assert "1-DAY DELAYED" in (tmp_path / "README_DESKTOP.txt").read_text(encoding="utf-8")
    assert not (tmp_path / ".env").exists()
    assert {p.name for p in (tmp_path / "config").iterdir()} == set(build.PUBLIC_CONFIG)
