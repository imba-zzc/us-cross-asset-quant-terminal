import asyncio
import os

import httpx
import pytest

from quant_terminal_mcp import client, inputs as i
from quant_terminal_mcp.discovery import discover, Target
from quant_terminal_mcp.errors import Fault

HEALTH = dict(
    status="healthy",
    version="0.2.0",
    application="us-cross-asset-quant-terminal",
    provider_name=client.REAL,
    provider_configured=False,
)


@pytest.mark.parametrize(
    "bad", ["", "-1", "+5", " 1", "65536", "0", "4.2", "localhost", "127.0.0.1:80", "https://a", "８"]
)
def test_port(monkeypatch, bad):
    monkeypatch.setenv("UQT_MCP_PORT", bad)
    with pytest.raises(Fault, match="INVALID_CONFIG"):
        discover()


def test_discovery(monkeypatch, tmp_path):
    assert discover() == Target(8000)
    monkeypatch.setenv("UQT_MCP_PORT", "65535")
    assert discover() == Target(65535)
    f = tmp_path.resolve() / "quant-terminal-instance.json"
    monkeypatch.setenv("UQT_MCP_DISCOVERY_FILE", str(f))
    with pytest.raises(Fault, match="INVALID_CONFIG"):
        discover()
    monkeypatch.delenv("UQT_MCP_PORT")
    for path in (
        "//host/share/" + f.name,
        "file://" + str(f),
        "relative/" + f.name,
        str(f.parent / "other.json"),
        str(f.parent / ".." / f.name),
    ):
        monkeypatch.setenv("UQT_MCP_DISCOVERY_FILE", path)
        with pytest.raises(Fault, match="INVALID_CONFIG"):
            discover()
    monkeypatch.setenv("UQT_MCP_DISCOVERY_FILE", str(f))
    for bad in (None, "[]", "{", " " * 513, '{"version":1,"port":true,"instance":"abc"}'):
        if bad is not None:
            f.write_text(bad)
        with pytest.raises(Fault, match="INSTANCE_EXPIRED"):
            discover()
    if os.name != "nt":
        f.unlink()
        f.symlink_to(tmp_path / "other")
        with pytest.raises(Fault, match="INVALID_CONFIG"):
            discover()


@pytest.mark.anyio
async def test_restart(monkeypatch, tmp_path):
    from desktop_app import DesktopDiscovery

    first = DesktopDiscovery(tmp_path.resolve(), 40000)
    first.publish()
    monkeypatch.setenv("UQT_MCP_DISCOVERY_FILE", str(first.file))
    calls = []
    current = DesktopDiscovery(tmp_path.resolve(), 55000)

    def respond(req):
        calls.append((req.url.port, req.url.path))
        return httpx.Response(200, json={**HEALTH, "desktop_instance": current.instance})

    terminal = client.Terminal(httpx.MockTransport(respond))
    with pytest.raises(Fault, match="INSTANCE_EXPIRED"):
        await terminal.fetch(i.Health())
    assert calls == [(40000, "/api/health")]
    current.publish()
    await terminal.fetch(i.Health())
    assert calls[-2:] == [(55000, "/api/health"), (55000, "/api/analytics/data-health")]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "error,code",
    [
        ({"version": "9.0.0"}, "BACKEND_MISMATCH"),
        ({"status": "down"}, "BACKEND_MISMATCH"),
        ({"provider_name": "other"}, "BACKEND_MISMATCH"),
        ("redirect", "INVALID_RESPONSE"),
        ("timeout", "TIMEOUT"),
        ("connect_timeout", "BACKEND_UNAVAILABLE"),
        ("bad", "INVALID_RESPONSE"),
        ("large", "RESPONSE_TOO_LARGE"),
        ("offline", "BACKEND_UNAVAILABLE"),
        ("cancel", "cancelled"),
    ],
)
async def test_transport(error, code, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://invalid.example")
    monkeypatch.setattr(client, "MAX_BYTES", 1024)

    def respond(req):
        assert req.url.host == "127.0.0.1"
        if error == "connect_timeout":
            raise httpx.ConnectTimeout("unreachable loopback")
        if req.url.path == "/api/health":
            return httpx.Response(200, json={**HEALTH, **(error if isinstance(error, dict) else {})})
        assert req.url.path == "/api/analytics/data-health"
        if error == "redirect":
            return httpx.Response(302, headers={"Location": "/api/config"})
        if error == "timeout":
            raise httpx.ReadTimeout("secret")
        if error == "offline":
            raise httpx.ConnectError("secret")
        if error == "cancel":
            raise asyncio.CancelledError
        if error == "large":
            return httpx.Response(200, json={"private": "a" * 1024})
        return httpx.Response(200, content=b"not json")

    with pytest.raises(
        asyncio.CancelledError if error == "cancel" else Fault, match=None if error == "cancel" else code
    ):
        await client.Terminal(httpx.MockTransport(respond)).fetch(i.Health())


@pytest.mark.anyio
async def test_legacy_health():
    def respond(req):
        if req.url.path == "/api/health":
            old = {**HEALTH, "auto_sync": {}, "timestamp": "2025-01-02T00:00:00+00:00"}
            del old["application"]
            return httpx.Response(200, json=old)
        return httpx.Response(200, json={})

    assert (await client.Terminal(httpx.MockTransport(respond)).fetch(i.Health())).version == "0.2.0"


@pytest.mark.anyio
async def test_real_discovery_lifecycle(tmp_path, monkeypatch):
    import logging
    import desktop_app as desktop
    from app.main import app
    from quant_terminal_mcp.server import invoke

    monkeypatch.setattr(app.state, "desktop_instance", None, raising=False)
    # Real desktop readiness and identity handshake, switching ports in one client.
    path = tmp_path.resolve() / "独立 终端"
    path.mkdir()
    logger = logging.getLogger("embedded-test")
    terminal = client.Terminal()
    prev_port = 0
    for _ in range(2):
        import socket

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        if port == prev_port:
            with socket.socket() as held, socket.socket() as other:
                held.bind(("127.0.0.1", port))
                other.bind(("127.0.0.1", 0))
                port = other.getsockname()[1]
        assert port != prev_port
        prev_port = port
        record = desktop.DesktopDiscovery(path, port)
        monkeypatch.setenv("UQT_MCP_DISCOVERY_FILE", str(record.file))
        server, thread, errors = desktop._start_backend_server(record, logger)
        try:
            assert desktop._wait_for_health(record, timeout=10, error_holder=errors)
            res = await invoke(
                terminal,
                "get_ticker_analysis",
                dict(symbol="NVDA", data_mode="demo", valuation_date="2025-04-01"),
            )
            assert res.structured_content["data"]["symbol"] == "NVDA"
        finally:
            desktop._shutdown_backend(server, thread, logger)
            record.close()
        assert (await invoke(terminal, "get_data_health", {})).structured_content["error"][
            "code"
        ] == "INSTANCE_EXPIRED"
