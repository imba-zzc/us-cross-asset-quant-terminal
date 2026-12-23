"""Extra source-mode Cocoa interactions. Requires an active login and frontend/out."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check(mode, root):
    import desktop_app

    desktop_app._smoke_environment(root)
    import AppKit
    from PyObjCTools import AppHelper
    import webview

    from desktop.smoke import require

    create = webview.create_window
    passed = threading.Event()
    failures = []

    def create_test_window(title, **kwargs):
        kwargs["title"] = "SYNTHETIC TEST · 合成验收数据"
        window = create(**kwargs)

        def main_call(action):
            done = threading.Event()
            result = []

            def invoke():
                try:
                    result.append(action())
                finally:
                    done.set()

            AppHelper.callAfter(invoke)
            require(done.wait(8) and result, "Cocoa action timed out")
            return result[0]

        def wait(js):
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if window.evaluate_js(f"Boolean({js})"):
                    return
                time.sleep(0.15)
            raise TimeoutError(js)

        def shortcut(key, code):
            event = AppKit.NSEvent.keyEventWithType_location_modifierFlags_timestamp_windowNumber_context_characters_charactersIgnoringModifiers_isARepeat_keyCode_(
                AppKit.NSEventTypeKeyDown,
                (0, 0),
                AppKit.NSEventModifierFlagCommand,
                0,
                window.native.windowNumber(),
                None,
                key,
                key,
                False,
                code,
            )
            return AppKit.NSApp.mainMenu().performKeyEquivalent_(event)

        def check_editing():
            window.evaluate_js("window.dispatchEvent(new KeyboardEvent('keydown',{key:'k',metaKey:true}))")
            wait("document.activeElement.tagName === 'INPUT'")
            window.evaluate_js("document.execCommand('insertText',false,'流动性')")
            wait("document.activeElement.value === '流动性'")
            # A logged-in test session (e.g. a locked Mac) can render but have no key window.
            # Dispatch the Edit menu selector to this WKWebView's first responder only.
            require(
                main_call(
                    lambda: AppKit.NSApp.sendAction_to_from_(
                        "selectAll:", window.native.firstResponder(), None
                    )
                ),
                "selectAll:",
            )

            wait("document.activeElement.selectionStart === 0 && document.activeElement.selectionEnd === 3")
            # Check responder routing without reading or changing the system clipboard.
            for action in ("cut:", "copy:", "paste:"):
                require(
                    main_call(lambda: window.native.firstResponder().respondsToSelector_(action)),
                    action,
                )
            window.evaluate_js("window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}))")
            wait("!document.querySelector('[role=dialog]')")

        def fullscreen(enabled):
            require(
                main_call(lambda: AppKit.NSApp.sendAction_to_from_("toggleFullScreen:", window.native, None)),
                "Full Screen",
            )
            for _ in range(60):
                if (
                    main_call(lambda: bool(window.native.styleMask() & AppKit.NSWindowStyleMaskFullScreen))
                    == enabled
                ):
                    time.sleep(1.3)
                    return
                time.sleep(0.1)
            raise RuntimeError("Full Screen transition")

        def run():
            try:
                if mode == "early-close":
                    main_call(
                        lambda: window.native.standardWindowButton_(AppKit.NSWindowCloseButton).performClick_(
                            None
                        )
                    )
                else:
                    for _ in range(150):
                        if (root / "run/quant-terminal-instance.json").exists():
                            break
                        time.sleep(0.1)
                    time.sleep(0.7)
                    wait("location.protocol === 'http:' && document.body.innerText.includes('⌘K')")
                    if mode == "cmd-w":
                        check_editing()
                        window.evaluate_js(
                            """document.querySelector('[title="Switch to English"]').click()"""
                        )
                        wait("document.documentElement.lang === 'en'")
                        window.evaluate_js("""document.querySelector('[title="Light Mode"]').click()""")
                        wait("document.documentElement.classList.contains('light')")
                        (root / "first-port").write_text(window.evaluate_js("location.port"))
                        require(main_call(lambda: shortcut("w", 13)), "Command-W")
                    elif mode == "restore":
                        require(
                            window.evaluate_js("location.port") != (root / "first-port").read_text(),
                            "port",
                        )
                        wait(
                            "document.documentElement.lang === 'en' && document.documentElement.classList.contains('light')"
                        )
                        fullscreen(True)
                        fullscreen(False)
                        require(main_call(lambda: shortcut("q", 12)), "Command-Q")
                    else:
                        from app.db.database import SessionLocal
                        from app.db.liquidity_repository import upsert_liquidity_points
                        from app.config import DATA_DIR
                        from desktop.smoke import request

                        sys.path.insert(0, str(ROOT / "backend/tests"))
                        from test_liquidity import _sample_raw_map

                        require(
                            DATA_DIR.resolve() == (root / "data").resolve(),
                            "unsafe fixture root",
                        )
                        with SessionLocal() as db:
                            points = [
                                p.model_copy(update={"source": "SYNTHETIC TEST"})
                                for series in _sample_raw_map().values()
                                for p in series
                            ]
                            upsert_liquidity_points(db, points)
                        record = json.loads((root / "run/quant-terminal-instance.json").read_bytes())
                        _, body = request(record["port"], "/api/liquidity/dashboard")
                        require(
                            json.loads(body)["diagnosis"]["core_available_count"] == 12,
                            "synthetic cards",
                        )
                        window.resize(980, 670)
                        window.load_url(f"http://127.0.0.1:{record['port']}/liquidity/")
                        wait(
                            "document.querySelector('.recharts-surface') && document.body.innerText.includes('RDE')"
                        )
                        chart = """[...document.querySelectorAll('.recharts-line-curve')].some(el=>
                                   el.getBoundingClientRect().width > 80)"""
                        wait(chart)
                        window.evaluate_js("""[...document.querySelectorAll('button')].find(b =>
                                            b.innerText.includes('货币市场管道')).click()""")
                        wait(chart)
                        require(main_call(lambda: shortcut("r", 15)), "Command-R")
                        time.sleep(0.5)
                        wait(chart)
                        require(main_call(lambda: shortcut("q", 12)), "Command-Q")
                passed.set()
                if not window.events.closed.wait(3):
                    raise RuntimeError("Window did not close")
            except Exception as exc:
                failures.append(exc)
                window.destroy()

        window.events.shown += run
        return window

    webview.create_window = create_test_window
    with contextlib.ExitStack() as stack:
        status = desktop_app._launch(
            stack,
            argparse.Namespace(smoke_test=False, ui_smoke_test=False, debug=False),
            {},
        )
    if failures:
        raise failures[0]
    require(status == 0 and passed.wait(3), "control check")
    require(not (root / "run/quant-terminal-instance.json").exists(), "stale instance")


if __name__ == "__main__":
    if sys.platform != "darwin":
        raise SystemExit("Requires macOS")
    if len(sys.argv) == 1:
        with tempfile.TemporaryDirectory(prefix="uqt-controls-") as temp, socket.socket() as occupied:
            for case in ("early-close", "charts-cmd-q", "cmd-w", "restore"):
                if case == "restore":
                    occupied.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    occupied.bind(
                        (
                            "127.0.0.1",
                            int((Path(temp) / "preferences/first-port").read_text()),
                        )
                    )
                    occupied.listen()
                subprocess.run(
                    [sys.executable, __file__, case],
                    cwd=ROOT,
                    env={**os.environ, "TMPDIR": temp},
                    timeout=90,
                    check=True,
                )
                print(case, "passed", flush=True)
    else:
        mode = sys.argv[1]
        parent = Path(tempfile.gettempdir())
        if not parent.name.startswith("uqt-controls-") or mode not in (
            "early-close",
            "charts-cmd-q",
            "cmd-w",
            "restore",
        ):
            raise SystemExit("Run without arguments")
        check(mode, parent / ("preferences" if mode in ("cmd-w", "restore") else mode))
