"""Source-mode embedded backend with an isolated root, no GUI or MCP dependencies."""

import json
import logging
from pathlib import Path


def test_desktop_ready_and_replacement(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    import desktop_app as desktop
    from app.main import app

    monkeypatch.setattr(app.state, "desktop_instance", None, raising=False)
    temp = tmp_path / "终端 private"
    temp.mkdir()
    first = desktop.DesktopDiscovery(temp, desktop._find_available_port())
    logger = logging.getLogger("test-desktop")
    server, thread, errors = desktop._start_backend_server(first, logger)
    try:
        assert not first.file.exists()
        assert desktop._wait_for_health(first, timeout=10, error_holder=errors)
        assert json.loads(first.file.read_text()) == {
            "version": 1,
            "instance": first.instance,
            "port": first.port,
        }
        wrong = desktop.DesktopDiscovery(temp, first.port)
        assert not desktop._wait_for_health(wrong, timeout=0.15)
        wrong.close()
        assert first.file.exists()
        second = desktop.DesktopDiscovery(temp, desktop._find_available_port())
        second.publish()
        first.close()
        assert json.loads(second.file.read_text())["instance"] == second.instance
        second.close()
        assert not second.file.exists()
        first.publish()
        assert not first.file.exists()
    finally:
        desktop._shutdown_backend(server, thread, logger)
    assert not thread.is_alive()
