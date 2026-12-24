"""Cross-platform unit tests. Native WebKit checks live in desktop/ui_smoke.py."""

import json
import os
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import build_macos
import desktop_app
from desktop.exports import navigation, download
from desktop.paths import MacPaths, acquire_lock
from desktop.preferences import Preferences
from desktop.smoke import FIXED, check_nvda
from app import config
from app.services.desktop_notifications import deliver


def test_paths_and_macos_config(tmp_path, monkeypatch):
    home = tmp_path / "中文 用户"
    primary = MacPaths.resolve(home)
    assert primary.root == home / "Library/Application Support/USQuantTerminal"
    assert primary.logs == home / "Library/Logs/USQuantTerminal"
    assert primary.cache == home / "Library/Caches/USQuantTerminal"
    alt = MacPaths.resolve(home, str(tmp_path / "isolated test"))
    for key in ("APP_ROOT_DIR", "UQT_CACHE_DIR", "UQT_MAC_DESKTOP"):
        monkeypatch.setenv(key, "")
    alt.prepare()
    assert all(p.is_relative_to(alt.root) for p in (alt.run, alt.logs, alt.cache))
    if os.name != "nt":
        assert not alt.run.stat().st_mode & 0o077
    monkeypatch.setattr(config, "MAC_DESKTOP", True)
    monkeypatch.setattr(config, "CONFIG_DIR", alt.root / "config")
    monkeypatch.setattr(config, "BUNDLE_DIR", ROOT)
    monkeypatch.delenv("SCORE_LOW_MAX", raising=False)
    monkeypatch.delenv("SCORE_HIGH_MIN", raising=False)
    monkeypatch.chdir(tmp_path)

    def load():
        fresh = config.Settings(_env_file=alt.root / ".env")
        fresh.load_configs()
        return fresh

    fresh = load()
    assert "NVDA" in fresh.tickers and fresh.ticker_metadata and fresh.cds_entities
    assert fresh.liquidity_thresholds and fresh.skew_ranges and fresh.iv_ranges
    assert not list(config.CONFIG_DIR.iterdir())
    local = config.CONFIG_DIR / "thresholds.local.json"
    local.write_text('{"score":{"low_max":19}}')
    assert load().SCORE_LOW_MAX == 19 and load().SCORE_HIGH_MIN == fresh.SCORE_HIGH_MIN
    (alt.root / ".env").write_text("SCORE_LOW_MAX=14")
    assert load().SCORE_LOW_MAX == 14
    monkeypatch.setenv("SCORE_LOW_MAX", "17")
    assert load().SCORE_LOW_MAX == 17
    local.write_text("{")
    with pytest.raises(ValueError):
        alt.check_settings()
    assert local.read_text() == "{"


def test_frozen_paths_ignore_repo(tmp_path, monkeypatch):
    bundle = tmp_path / "Resources"
    exe_dir = tmp_path / "dist/Contents/MacOS"
    exe_dir.mkdir(parents=True)
    for directory in (bundle / "frontend_dist", tmp_path / "explicit"):
        directory.mkdir(parents=True)
        (directory / "index.html").touch()
    root = tmp_path / "support"
    (root / "config").mkdir(parents=True)
    monkeypatch.setattr(config, "MAC_DESKTOP", True)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "USQuantTerminal"))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setenv("APP_ROOT_DIR", str(root))
    monkeypatch.delenv("FRONTEND_DIST_DIR", raising=False)
    assert config._resolve_runtime_paths() == (
        root,
        bundle,
        root / "config",
        root / "data",
        bundle / "frontend_dist",
    )
    monkeypatch.setenv("FRONTEND_DIST_DIR", str(tmp_path / "explicit"))
    assert config._resolve_runtime_paths()[-1] == tmp_path / "explicit"
    assert not list(exe_dir.iterdir())


@pytest.mark.skipif(os.name == "nt", reason="flock requires POSIX")
def test_mac_single_writer_and_stale_pid(tmp_path):
    alt = tmp_path / "second"
    alt.mkdir()
    activated = []
    with acquire_lock(tmp_path), acquire_lock(alt):
        assert acquire_lock(tmp_path, activated.append) is None
        assert activated == [os.getpid()]
    with acquire_lock(tmp_path):
        assert (tmp_path / "desktop.lock").read_text() == str(os.getpid())


def test_preferences_across_roots_and_failure(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    prefs = Preferences(tmp_path)
    assert not prefs.file.exists()
    prefs.update({"theme": "light"})
    prefs.update({"language": "zh"})
    assert Preferences(tmp_path).values == {"theme": "light", "language": "zh"}
    assert not Preferences(tmp_path / "second").values
    for invalid in ({"theme": "random"}, {"path": "foo"}, {"language": "other"}, []):
        with pytest.raises(ValueError):
            prefs.update(invalid)
    monkeypatch.setattr(os, "replace", Mock(side_effect=PermissionError))
    with pytest.raises(PermissionError):
        prefs.update({"language": "en"})
    assert prefs.values == Preferences(tmp_path).values
    assert list(prefs.file.parent.iterdir()) == [prefs.file]


def test_reserved_port_and_fallback(monkeypatch, tmp_path):
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        port = other.getsockname()[1]
        monkeypatch.setattr(desktop_app, "PREFERRED_PORTS", [port])
        with desktop_app._bind_socket() as sock:
            assert sock.getsockname()[0] == "127.0.0.1" and sock.getsockname()[1] != port
            with socket.socket() as race, pytest.raises(OSError):
                race.bind(sock.getsockname())
        runtime = desktop_app.Runtime(tmp_path)
        monkeypatch.setattr(config, "FRONTEND_DIST_DIR", None)
        runtime.worker.start()
        assert not runtime.ready(0.5)
        assert runtime.error == "MissingFrontend"
        assert runtime.close()
        assert runtime.sock.fileno() == -1 and not runtime.discovery.file.exists()


def test_close_during_startup(tmp_path, monkeypatch):
    runtime = desktop_app.Runtime(tmp_path)
    monkeypatch.setattr(config, "FRONTEND_DIST_DIR", tmp_path)
    from desktop.smoke import PAGES

    for route in PAGES:
        page = tmp_path / route.strip("/")
        page.mkdir(exist_ok=True)
        (page / "index.html").write_text(
            '<script src="/_next/static/a.js"></script><link href="/_next/static/a.css">'
        )
    (tmp_path / "_next/static").mkdir(parents=True)
    for filename in ("a.js", "a.css"):
        (tmp_path / "_next/static" / filename).touch()
    monkeypatch.setattr(desktop_app, "_start_backend_server", Mock(side_effect=OSError))
    assert not runtime.ready(0.01)
    runtime.worker.start()
    assert not runtime.ready(0.5)
    assert runtime.error == "OSError" and runtime.close()


@pytest.mark.parametrize(
    "path,expected",
    [
        ("/", "page"),
        ("/options/?demo=1", "page"),
        ("/options?inspect=NVDA", "page"),
        ("/options/NVDA", "deny"),
        ("/cds/?inspect=NVDA", "page"),
        ("/analytics", "page"),
        ("/docs", "deny"),
        ("/api/config", "deny"),
        ("/api/dashboard/export" + FIXED, "export"),
        ("/api/cds/export?url=https://example.invalid", "deny"),
        ("/api/reports/tearsheet?format=html&lang=en", "export"),
        ("/api/reports/tearsheet?format=html&lang=en&lang=zh", "deny"),
        ("/api/positioning/export?scope=../", "deny"),
        ("/api/valuation/export?years=2&basis=all", "export"),
    ],
)
def test_only_local_pages_and_fixed_exports(path, expected):
    origin = "http://127.0.0.1:18420"
    assert navigation(origin + path, origin) == expected


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/hosts",
        "javascript:alert(1)",
        "http://127.0.0.1:9/api/cds/export",
        "https://example.invalid",
        "http://127.0.0.1:18420@example.invalid",
    ],
)
def test_external_has_no_export_access(url):
    assert navigation(url, "http://127.0.0.1:18420") not in ("page", "export")
    with pytest.raises(ValueError):
        download(url, 18420)


def test_demo_consistency_and_no_saved_observations(api_client):
    dashboard = api_client.get("/api/dashboard" + FIXED).json()
    item = next(row for row in dashboard["items"] if row["symbol"] == "NVDA")
    detail = api_client.get("/api/ticker/NVDA" + FIXED).json()
    for row in (item, detail):
        check_nvda(row, "2025-04-01")
    assert api_client.get("/api/dates").json()["count"] == 0
    detail["raw_put_skew_vol_points"] = 0
    with pytest.raises(ValueError):
        check_nvda(detail, "2025-04-01")


@pytest.mark.parametrize(
    "state,manual,grant,fail,sent",
    [
        (0, False, False, False, False),
        (0, True, True, False, True),
        (0, True, False, False, False),
        (1, True, True, False, False),
        (2, False, True, False, True),
        (2, True, True, True, False),
        (3, False, True, False, True),
        (4, True, False, False, False),
    ],
)
def test_notification_permissions(state, manual, grant, fail, sent):
    kit = SimpleNamespace(
        UNAuthorizationStatusNotDetermined=0,
        UNAuthorizationStatusDenied=1,
        UNAuthorizationStatusAuthorized=2,
        UNAuthorizationStatusProvisional=3,
        UNAuthorizationOptionAlert=4,
        UNMutableNotificationContent=Mock(),
        UNNotificationRequest=Mock(),
    )
    center = Mock()
    center.getNotificationSettingsWithCompletionHandler_.side_effect = lambda cb: cb(
        SimpleNamespace(authorizationStatus=lambda: state)
    )
    center.requestAuthorizationWithOptions_completionHandler_.side_effect = lambda _, cb: cb(grant, None)
    center.addNotificationRequest_withCompletionHandler_.side_effect = lambda _, cb: cb(fail)
    result = deliver(center, kit, "Terminal", "Synthetic test", interactive=manual)
    assert result["sent"] is sent and result["detail"] and result["channel"] == "desktop_macos"
    assert center.requestAuthorizationWithOptions_completionHandler_.called == (state == 0 and manual)


def test_test_notification_does_not_trigger_webhook(api_client, monkeypatch):
    from app.api import analytics

    webhook = Mock(side_effect=AssertionError)
    desktop = Mock(return_value={"sent": False, "channel": "test", "detail": "test"})
    monkeypatch.setattr(analytics, "send_webhook_notification", webhook)
    monkeypatch.setattr(analytics, "send_desktop_notification", desktop)
    res = api_client.post("/api/notifications/test", json={"channel": "desktop"})
    assert res.status_code == 200 and desktop.call_args.kwargs["interactive"]
    webhook.assert_not_called()


def test_build_constraints(tmp_path, monkeypatch):
    assert build_macos.version()
    monkeypatch.delenv("UQT_DEVELOPER_ID", raising=False)
    for opts in (["--official", "--dmg"], ["--arch", "x86_64"]):
        with pytest.raises(SystemExit):
            build_macos.parse(opts)
    monkeypatch.setenv("NEXT_PUBLIC_API_URL", "https://example.invalid")
    monkeypatch.setenv("PRIVATE_EXAMPLE", "private")
    env = build_macos.environment()
    assert env["NEXT_PUBLIC_API_URL"] == "" and "PRIVATE_EXAMPLE" not in env
    monkeypatch.setattr(build_macos.platform, "machine", lambda: "x86_64")
    with pytest.raises(SystemExit, match="Rosetta"):
        build_macos.preflight()
    for name in (
        "prices.db",
        "prices.db-wal",
        ".env.local",
        "private.pem",
        "desktop.lock",
        "quant-terminal-instance.json",
        "tickers.local.json",
        "trade.log",
        "test.p12",
    ):
        with pytest.raises(ValueError):
            build_macos.check_private(tmp_path / name)
    build_macos.check_private(tmp_path / "certifi/cacert.pem")


def test_notary_order_and_failure(monkeypatch, tmp_path):
    calls = []

    def success(*args, **kwargs):
        calls.append(args)
        return b'{"status":"Accepted"}'

    monkeypatch.setattr(build_macos, "command", success)
    build_macos.notarize(tmp_path / "Test.app", "test-profile", app=True)
    assert [c[0] for c in calls] == ["ditto", "xcrun", "xcrun", "xcrun", "spctl"]
    assert calls[1][2] == "submit" and "--wait" in calls[1]
    assert [calls[i][2] for i in (2, 3)] == ["staple", "validate"]
    failed = Mock(return_value=b'{"status":"Rejected"}')
    monkeypatch.setattr(build_macos, "command", failed)
    with pytest.raises(RuntimeError):
        build_macos.notarize(tmp_path / "Test.dmg", "test-profile")
    failed.assert_called_once()


def test_mac_save_does_not_pin_defaults(api_client, monkeypatch, tmp_path):
    from app.api import config as config_api, ticker

    for module in (config_api, ticker):
        monkeypatch.setattr(module, "MAC_DESKTOP", True)
        monkeypatch.setattr(module, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(config.settings, "SCORE_LOW_MAX", 25)
    monkeypatch.setattr(config.settings, "ticker_metadata", config.settings.ticker_metadata.copy())
    assert api_client.put(
        "/api/config/runtime",
        json={
            "score_low_max": 18,
            "score_high_min": config.settings.SCORE_HIGH_MIN,
        },
    ).is_success
    assert json.loads((tmp_path / "thresholds.local.json").read_text()) == {"score": {"low_max": 18}}
    assert api_client.put("/api/ticker/universe/NVDA/sector", json={"sector": "synthetic"}).is_success
    assert set(json.loads((tmp_path / "ticker_metadata.local.json").read_text())) == {"NVDA"}


def test_directory_error_does_not_fall_back(tmp_path, monkeypatch):
    root = MacPaths.resolve(tmp_path, str(tmp_path / "user"))
    monkeypatch.setattr(os, "access", lambda *args: False)
    with pytest.raises(PermissionError):
        root.prepare()


def test_windows_dispatch(monkeypatch):
    from app.services import notification_service as notifications

    toast = Mock(return_value={"sent": True, "channel": "desktop_toast", "detail": "synthetic"})
    monkeypatch.setattr(notifications, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(notifications, "send_windows_toast", toast)
    assert notifications.send_desktop_notification("title", "body") == toast.return_value
    toast.assert_called_once_with("title", "body")


@pytest.mark.parametrize(
    "status,mime,body",
    [
        (302, "text/csv", b"redirect"),
        (200, "text/html", b"error"),
        (200, "text/csv", b"<html>oops</html>"),
        (200, "text/csv", b"a" * 40),
    ],
)
def test_invalid_download_response(monkeypatch, status, mime, body):
    from desktop import exports

    conn = Mock()
    response = conn.getresponse.return_value
    response.status = status
    response.headers.get_content_type.return_value = mime
    response.read.return_value = body
    monkeypatch.setattr(exports.http.client, "HTTPConnection", lambda *a, **kw: conn)
    monkeypatch.setattr(exports, "LIMIT", 32)
    with pytest.raises(ValueError):
        download("http://127.0.0.1:18420/api/dashboard/export", 18420)
    conn.close.assert_called_once()


def test_startup_close_does_not_publish(tmp_path, monkeypatch):
    runtime = desktop_app.Runtime(tmp_path)
    start = Mock()
    monkeypatch.setattr(desktop_app, "_start_backend_server", start)
    runtime.stopping.set()
    runtime.worker.start()
    assert runtime.close()
    start.assert_not_called()
    assert not runtime.discovery.file.exists()


def test_upgraded_defaults_do_not_replace_user_state(tmp_path, monkeypatch):
    """Exercise two sets of public resources with one unchanged private directory."""
    local = tmp_path / "个人 配置"
    local.mkdir()
    (local / "thresholds.local.json").write_text('{"score":{"low_max":17}}')
    (local / "ticker_metadata.local.json").write_text('{"NVDA":{"sector":"local"}}')
    (local / "tickers.local.json").write_text('["NVDA","AAPL"]')
    before = {p.name: p.read_bytes() for p in local.iterdir()}
    monkeypatch.setattr(config, "MAC_DESKTOP", True)
    monkeypatch.setattr(config, "CONFIG_DIR", local)
    for key in ("SCORE_LOW_MAX", "SCORE_HIGH_MIN"):
        monkeypatch.delenv(key, raising=False)
    for build, high in (("old", 87), ("new", 81)):
        resources = tmp_path / build / "Resources"
        public = resources / "config"
        build_macos.copy_public_defaults(ROOT / "config", public)
        (public / "thresholds.json").write_text(json.dumps({"score": {"high_min": high, "low_max": 21}}))
        (public / "ticker_metadata.json").write_text(json.dumps({"AAPL": {"sector": build}}))
        monkeypatch.setattr(config, "BUNDLE_DIR", resources)
        fresh = config.Settings(_env_file=None)
        fresh.load_configs()
        assert (fresh.SCORE_LOW_MAX, fresh.SCORE_HIGH_MIN) == (17, high)
        assert fresh.ticker_metadata["AAPL"]["sector"] == build
        assert fresh.ticker_metadata["NVDA"]["sector"] == "local"
        assert fresh.tickers == ["NVDA", "AAPL"]
        assert {p.name: p.read_bytes() for p in local.iterdir()} == before


def test_smoke_discards_inherited_settings(tmp_path, monkeypatch):
    private = ("DATABASE_URL", "FRONTEND_DIST_DIR", "LLM_API_KEY", "NOTIFICATION_WEBHOOK_URL", "HTTP_PROXY")
    env = dict.fromkeys((*private, "AUTO_SYNC_ON_OPEN", "AUTO_SYNC_ENABLED"), "inherited")
    monkeypatch.setattr(desktop_app.os, "environ", env)
    desktop_app._smoke_environment(tmp_path)
    assert env["APP_ROOT_DIR"] == str(tmp_path)
    assert env["AUTO_SYNC_ENABLED"] == env["AUTO_SYNC_ON_OPEN"] == "false"
    assert not set(env).intersection(private)


def test_windows_probe_contract_without_gui(monkeypatch):
    """Check the original probe set and fields using in-memory HTTP responses, without CLR."""
    from desktop import smoke

    def response(port, path, method="GET"):
        assert method == "GET"
        if path in smoke.PAGES:
            return (
                "text/html",
                b'<script src="/_next/static/test.js"></script><link href="/_next/static/test.css">',
            )
        if path.endswith(".css"):
            return "text/css", b"body{}"
        if path.endswith(".js"):
            return "application/javascript", b"true"
        return "application/json", b"{}"

    monkeypatch.setattr(smoke, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(smoke, "dependencies", lambda: True)
    monkeypatch.setattr(smoke, "request", response)
    report = {"checks": {}}
    smoke.probe(18420, report)
    assert report["pywebview_ready"] and len(report["checks"]) == 27
    assert "/options/" in smoke.PAGES and "/api/overview/command-center" in report["checks"]
    assert set(smoke.PAGES) <= report["checks"].keys()
    assert {"/api/health", "/api/dashboard?force_mock=true", "/api/analytics/tri-pillar"} <= report[
        "checks"
    ].keys()
    for result in report["checks"].values():
        assert result["ok"] and result["status"] == 200 and result["content_type"] and result["bytes_sample"]
