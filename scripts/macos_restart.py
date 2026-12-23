"""Installation checks, called with a fresh temporary directory by verify_macos."""

from __future__ import annotations

import asyncio
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from unittest.mock import patch

from desktop.paths import NAME
from desktop.smoke import require


def api(port, path, payload=None, method="PUT"):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request(
            "GET" if payload is None else method,
            "/api/" + path,
            json.dumps(payload) if payload is not None else None,
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        require(response.status == 200, "Restart probe HTTP error")
        return json.loads(response.read())
    finally:
        conn.close()


def wait_ready(proc, record, version):
    deadline = time.monotonic() + 60
    while proc.poll() is None and time.monotonic() < deadline:
        if record.is_file():
            data = json.loads(record.read_bytes())
            info = api(data["port"], "health")
            require(
                info["version"] == version
                and data["instance"] == info["desktop_instance"]
                and not info["provider_configured"]
                and not info["auto_sync"]["on_open"],
                "wrong instance",
            )
            return data
        time.sleep(0.1)
    raise RuntimeError("Isolated desktop failed to start")


def restart(app, root, version):
    from AppKit import NSRunningApplication
    from scripts.verify_macos import check_closed

    state = root / "隔离 用户"
    state.mkdir(mode=0o700)
    record = state / "run/quant-terminal-instance.json"
    prefs = state / "config/desktop.local.json"
    env = dict(
        PATH="/usr/bin:/bin:/usr/sbin:/sbin",
        TMPDIR=str(root),
        HOME=str(root),
        APP_ROOT_DIR=str(state),
        AUTO_SYNC_ENABLED="false",
        AUTO_SYNC_ON_OPEN="false",
        LANG="en_US.UTF-8",
    )
    groups = [{"id": "default", "name": "测试", "symbols": ["NVDA"]}]
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server/src"))
    try:
        from quant_terminal_mcp.client import Terminal
        from quant_terminal_mcp.inputs import Ticker
        from quant_terminal_mcp.errors import Fault
    finally:
        sys.path.pop(0)
    adapter = Terminal()
    query = Ticker(symbol="NVDA", valuation_date="2025-04-01", data_mode="demo")
    previous = None
    saved = None
    with socket.socket() as occupied, patch.dict(os.environ, UQT_MCP_DISCOVERY_FILE=str(record)):
        os.environ.pop("UQT_MCP_PORT", None)
        for run in range(2):
            exe = app / "Contents/MacOS" / NAME
            proc = subprocess.Popen(
                [exe], cwd=root, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            try:
                current = wait_ready(proc, record, version)
                port = current["port"]
                if previous:
                    require(
                        port != previous["port"] and current["instance"] != previous["instance"], "port reuse"
                    )
                    config = api(port, "config")
                    require(
                        config["score_thresholds"]["low_max"] == 19
                        and config["ticker_metadata"]["NVDA"]["sector"] == "synthetic",
                        "lost overrides",
                    )
                    require(api(port, "watchlists")["groups"] == saved, "lost watchlist")
                    require(
                        json.loads(prefs.read_bytes()) == {"language": "en", "theme": "light"},
                        "lost preferences",
                    )
                else:
                    subprocess.run([exe], cwd=root, env=env, timeout=15, capture_output=True, check=True)
                    require(json.loads(record.read_bytes()) == current, "second writer")
                    api(port, "config/runtime", {"score_low_max": 19})
                    api(port, "ticker/universe/NVDA/sector", {"sector": "synthetic"})
                    saved = api(port, "watchlists", {"groups": groups})["groups"]
                    require(len(saved) == 1 and groups[0].items() <= saved[0].items(), "watchlist write")
                    prefs.write_text('{"language":"en","theme":"light"}', encoding="utf-8")
                response = asyncio.run(adapter.fetch(query))
                require(response.body["symbol"] == "NVDA" and api(port, "dates")["count"] == 0, "MCP / demo")
                if run:
                    api(port, "refresh", {"force_mock": True}, method="POST")
                running = NSRunningApplication.runningApplicationWithProcessIdentifier_(proc.pid)
                require(running and running.terminate(), "Cocoa termination request")
                require(proc.wait(timeout=35) == 0, "Cocoa quit failed")
                check_closed(port)
                require(not record.exists(), "discovery left behind")
                try:
                    asyncio.run(adapter.fetch(query))
                except Fault as fault:
                    require(fault.error.code == "INSTANCE_EXPIRED", "unexpected MCP error")
                else:
                    raise RuntimeError("MCP still connected")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=10)
            if not run:
                previous = current
                occupied.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                occupied.bind(("127.0.0.1", port))
                occupied.listen()
                shutil.rmtree(state / "cache")
                newer = root / "升级" / app.name
                newer.parent.mkdir()
                subprocess.run(["ditto", app, newer], timeout=120, check=True)
                app = newer
    return {
        "second_instance": "passed",
        "port_changed": True,
        "persistence": "passed",
        "mcp": "passed",
        "quit_during_demo_refresh": "passed",
    }
