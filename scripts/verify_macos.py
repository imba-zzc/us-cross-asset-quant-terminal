"""Verify an installed copy without using developer credentials, shell paths or user state."""

from __future__ import annotations

import contextlib
import json
import os
import socket
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from build_macos import NAME, check_bundle, command, sha256
from desktop.smoke import require


def has_display():
    import Quartz

    session = Quartz.CGSessionCopyCurrentDictionary()
    return bool(session and session.get(Quartz.kCGSessionOnConsoleKey) and session.get("kCGSessionLoginDoneKey"))


def check_closed(port):
    with socket.socket() as sock:
        sock.settimeout(1)
        require(sock.connect_ex(("127.0.0.1", port)) != 0, "Orphan listener")


def run_smoke(app, root, release, gui=False):
    output = root / ("ui.json" if gui else "headless.json")
    flag = "--ui-smoke-test" if gui else "--smoke-test"
    env = dict(PATH="/usr/bin:/bin:/usr/sbin:/sbin", TMPDIR=str(root), HOME=str(root), LANG="en_US.UTF-8")
    if gui:
        # Match Finder via LaunchServices. Never terminate an instance from a different bundle.
        from AppKit import NSRunningApplication
        from build_macos import BUNDLE_ID

        cmd = ["open", "-n", "-W", "--env", f"TMPDIR={root}", app, "--args"]
    else:
        cmd = [app / "Contents/MacOS" / NAME]
    try:
        proc = subprocess.run(
            [*cmd, flag, "--smoke-test-out", output], cwd=root, env=env, capture_output=True, timeout=180
        )
    except subprocess.TimeoutExpired:
        if gui:
            for running in NSRunningApplication.runningApplicationsWithBundleIdentifier_(BUNDLE_ID):
                if running.bundleURL() and Path(running.bundleURL().path()).resolve() == app.resolve():
                    running.forceTerminate()
        raise RuntimeError(f"{flag} timed out") from None
    if not output.exists():
        raise RuntimeError(f"{flag} did not write a report. Exit {proc.returncode}")
    data = json.loads(output.read_bytes())
    if proc.returncode or not data["ok"]:
        failed = [k for k, v in data["checks"].items() if not v["ok"]]
        raise RuntimeError(f"{flag} failed at {data.get('stage', failed)} ({data.get('error')})")
    require(
        data["frozen"]
        and data["platform"] == "darwin"
        and data["arch"] == "arm64"
        and data["version"] == release
        and data["pywebview_ready"]
        and data["cleanup"] == "passed"
        and all(v["ok"] for v in data["checks"].values()),
        "invalid frozen report",
    )
    if gui:
        require(data["gui"] == "passed" and "NVDA" in data["checks"], "WKWebView")
    else:
        require(
            len(data["checks"]) >= 30
            and data["demo"] == "passed"
            and data["assets"] > 0
            and data["dependencies"] == "passed",
            "incomplete probes",
        )
    check_closed(urlsplit(data.pop("base_url")).port)
    return data


@contextlib.contextmanager
def mounted(dmg, root):
    mount = root / "mount"
    mount.mkdir()
    try:
        command("hdiutil", "attach", "-readonly", "-nobrowse", "-noautoopen", "-mountpoint", mount, dmg)
        allowed = {NAME + ".app", "Applications", ".fseventsd", ".Trashes", ".Spotlight-V100", ".DS_Store"}
        require(
            {p.name for p in mount.iterdir()} <= allowed
            and os.readlink(mount / "Applications") == "/Applications",
            "unexpected DMG contents",
        )
        yield mount / (NAME + ".app")
    finally:
        if mount.is_mount():
            try:
                command("hdiutil", "detach", mount)
            except RuntimeError:
                command("hdiutil", "detach", "-force", mount)


def verify(app, dmg, release, official):
    with tempfile.TemporaryDirectory(prefix="终端 安装验证 ") as directory:
        root = Path(directory).resolve()
        copy = root / app.name
        if dmg:
            with mounted(dmg, root) as source:
                check_bundle(source, release, official)
                command("ditto", source, copy)
        else:
            command("ditto", app, copy)
        check_bundle(copy, release, official)
        signature = copy / "Contents/_CodeSignature/CodeResources"
        before = sha256(signature)
        headless = run_smoke(copy, root, release)
        if has_display():
            from scripts.macos_restart import restart

            gui = run_smoke(copy, root, release, gui=True)
            gui["launch_services"] = "passed"
            gui["restart"] = restart(copy, root, release)
        else:
            gui = {"gui": "not_run", "reason": "No active login session"}
        check_bundle(copy, release, official)
        require(sha256(signature) == before, "signature changed")
        return dict(
            version=release,
            arch="arm64",
            headless=headless,
            window=gui,
            cleanup="passed",
            dmg="passed" if dmg else "not_run",
            signature="Developer ID" if official else "ad-hoc",
            notarization="passed" if official else "not_run",
            ok=True,
        )
