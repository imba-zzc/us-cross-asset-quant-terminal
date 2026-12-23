"""
US Cross-Asset Quant Terminal (美股跨资产量化终端) - Native Desktop Application

Single-process desktop application that embeds:
  1. FastAPI + Uvicorn analytics backend (in-process thread on localhost)
  2. Statically exported Next.js terminal UI served on the same origin
     (Options Vol/Skew · 5Y CDS Credit · US Market Liquidity · Quant Research Lab)
  3. Native Windows Edge WebView2 desktop window (via pywebview) with custom icon,
     dark titlebar, persistent Watchlist/Theme storage, and native Save File Dialog for CSV exports.

Zero console/terminal windows are opened, and closing the panel cleanly shuts down all services.
"""
from __future__ import annotations

import argparse
import ctypes
import http.client
import json
import secrets
import tempfile
import logging
import multiprocessing
import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path
from typing import Optional

APP_NAME = "USQuantTerminal"
APP_TITLE = "美股跨资产量化终端 | US Cross-Asset Quant Terminal"
APP_USER_MODEL_ID = "Antigravity.USQuantTerminal.1"
SINGLE_INSTANCE_MUTEX = "Local\\USQuantTerminal_SingleInstance_v1"
PREFERRED_PORTS = list(range(18420, 18431))

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

SPLASH_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>美股跨资产量化终端 | US Cross-Asset Quant Terminal</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 100%;
    height: 100%;
    background: radial-gradient(circle at 50% 35%, #0c1930 0%, #060b16 70%);
    color: #e2e8f0;
    font-family: "Segoe UI", system-ui, -apple-system, Consolas, monospace;
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
    user-select: none;
  }
  .card {
    text-align: center;
    padding: 40px 52px;
    border-radius: 16px;
    background: rgba(11, 18, 34, 0.85);
    border: 1px solid rgba(56, 189, 248, 0.25);
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55), 0 0 40px rgba(14, 165, 233, 0.08);
    max-width: 520px;
  }
  .spinner {
    width: 48px;
    height: 48px;
    margin: 0 auto 22px;
    border-radius: 50%;
    border: 3px solid rgba(56, 189, 248, 0.18);
    border-top-color: #38bdf8;
    animation: spin 0.85s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }
  h1 {
    font-size: 18px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #f8fafc;
    margin-bottom: 10px;
  }
  p {
    font-size: 13px;
    color: #94a3b8;
    line-height: 1.6;
  }
  .badge {
    display: inline-block;
    margin-top: 18px;
    padding: 4px 10px;
    border-radius: 6px;
    font-size: 11px;
    letter-spacing: 0.06em;
    color: #38bdf8;
    background: rgba(14, 165, 233, 0.12);
    border: 1px solid rgba(56, 189, 248, 0.28);
  }
</style>
</head>
<body>
  <div class="card">
    <div class="spinner"></div>
    <h1>US Cross-Asset Quant Terminal</h1>
    <p>美股跨资产量化终端 · 正在启动本地引擎并加载最新数据...<br/>Initializing Options Vol · 5Y CDS · US Liquidity · Quant Lab...</p>
    <div class="badge">THETADATA FREE EOD · 1-DAY DELAYED · LOCAL MODEL IV · DTCC · FRED</div>
  </div>
</body>
</html>
"""


def _build_error_html(title: str, detail: str, log_path: Path) -> str:
    safe_title = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe_detail = detail.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe_log = str(log_path).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Startup Error</title>
<style>
  body {{
    margin: 0; padding: 40px; background: #060b16; color: #e2e8f0;
    font-family: "Segoe UI", system-ui, Consolas, monospace;
  }}
  .box {{
    max-width: 780px; margin: 40px auto; padding: 28px 32px; border-radius: 12px;
    background: #0f172a; border: 1px solid rgba(244, 63, 94, 0.45);
  }}
  h1 {{ color: #fb7185; font-size: 18px; margin: 0 0 12px; }}
  pre {{
    background: #020617; padding: 14px; border-radius: 8px; overflow-x: auto;
    color: #fca5a5; font-size: 12px; line-height: 1.5; white-space: pre-wrap;
  }}
  p {{ color: #94a3b8; font-size: 13px; margin-top: 14px; }}
  code {{ color: #38bdf8; }}
</style>
</head>
<body>
  <div class="box">
    <h1>{safe_title}</h1>
    <pre>{safe_detail}</pre>
    <p>Log file: <code>{safe_log}</code></p>
  </div>
</body>
</html>"""


class _NullStream:
    """Safe no-op stream so uvicorn/libraries never crash under --windowed (no console)."""

    encoding = "utf-8"

    def write(self, data: str) -> int:
        return len(data) if data else 0

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return False

    def close(self) -> None:
        pass


def _bootstrap_paths() -> tuple[Path, Path]:
    """Ensure backend/ is importable in source mode and return (exe_or_repo_dir, bundle_dir)."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        bundle_dir = Path(getattr(sys, "_MEIPASS", exe_dir)).resolve()
    else:
        exe_dir = Path(__file__).resolve().parent
        bundle_dir = exe_dir
        backend_dir = exe_dir / "backend"
        if str(backend_dir) not in sys.path:
            sys.path.insert(0, str(backend_dir))
    os.environ.setdefault("SERVE_FRONTEND", "true")
    return exe_dir, bundle_dir


def _set_windows_app_id() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:
        pass


def _focus_existing_window(title_fragment: str) -> bool:
    """Bring an already-running dashboard window to the foreground on Windows."""
    if os.name != "nt":
        return False
    try:
        user32 = ctypes.windll.user32
        found_hwnd = None

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def _enum_cb(hwnd, _lparam):
            nonlocal found_hwnd
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if title_fragment in buf.value:
                found_hwnd = hwnd
                return False
            return True

        user32.EnumWindows(_enum_cb, 0)
        if found_hwnd:
            SW_RESTORE = 9
            user32.ShowWindow(found_hwnd, SW_RESTORE)
            user32.SetForegroundWindow(found_hwnd)
            return True
    except Exception:
        pass
    return False


def _acquire_single_instance_mutex():
    """Return mutex handle if this is the primary instance, or None if already running."""
    if os.name != "nt":
        return object()
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, SINGLE_INSTANCE_MUTEX)
        ERROR_ALREADY_EXISTS = 183
        if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            if handle:
                kernel32.CloseHandle(handle)
            return None
        return handle
    except Exception:
        return object()


def _release_mutex(handle) -> None:
    if os.name == "nt" and isinstance(handle, int) and handle:
        try:
            ctypes.windll.kernel32.CloseHandle(handle)
        except Exception:
            pass


def _apply_dark_titlebar(window) -> None:
    """Enable Windows 10/11 immersive dark mode on the WinForms titlebar (best-effort)."""
    if os.name != "nt":
        return
    try:
        native_form = getattr(window, "native", None)
        if native_form is None:
            return
        hwnd = int(native_form.Handle.ToInt64())
        value = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (Win11 / Win10 1903+)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(attr),
                ctypes.byref(value),
                ctypes.sizeof(value),
            )
    except Exception:
        pass


def _find_available_port() -> int:
    for port in PREFERRED_PORTS:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class DesktopDiscovery:
    """One small private rendezvous record for this embedded server only."""

    def __init__(self, data_dir: Path, port: int):
        self.file = data_dir / "quant-terminal-instance.json"
        self.port = port
        self.instance = secrets.token_hex(16)
        self._lock = threading.Lock()
        self._closed = False

    def publish(self):
        record = {"version": 1, "port": self.port, "instance": self.instance}
        with self._lock:
            if self._closed:
                return
            with tempfile.NamedTemporaryFile(dir=self.file.parent, delete=False) as temp:
                temp.write(json.dumps(record).encode("ascii"))
            try:
                os.replace(temp.name, self.file)
            finally:
                Path(temp.name).unlink(missing_ok=True)

    def close(self):
        with self._lock:
            self._closed = True
            try:
                if self.file.is_symlink() or not self.file.is_file():
                    return
                with self.file.open("rb") as stream:
                    record = json.loads(stream.read(513))
                if isinstance(record, dict) and record.get("instance") == self.instance:
                    self.file.unlink()
            except (OSError, ValueError):
                pass


def _wait_for_health(
    discovery: DesktopDiscovery,
    timeout: float = 30.0,
    error_holder: Optional[list] = None,
) -> bool:
    from app import __version__

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if error_holder and error_holder[0] is not None:
            return False
        conn = http.client.HTTPConnection("127.0.0.1", discovery.port, timeout=1.0)
        try:
            conn.request("GET", "/api/health")
            resp = conn.getresponse()
            info = json.loads(resp.read(65536))
            if (
                resp.status == 200
                and info.get("status") == "healthy"
                and info.get("version") == __version__
                and info.get("desktop_instance") == discovery.instance
            ):
                try:
                    discovery.publish()
                except OSError:
                    logging.warning("Desktop discovery unavailable. Use the manual port.")
                return True
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            pass
        finally:
            conn.close()
        time.sleep(0.12)
    return False


def _resolve_icon_path(bundle_dir: Path, root_dir: Path) -> Optional[Path]:
    for cand in (
        bundle_dir / "app_icon.ico",
        root_dir / "app_icon.ico",
        Path(sys.executable).resolve().parent / "app_icon.ico",
    ):
        if cand.is_file():
            return cand
    return None


def _find_browser_app_executable() -> Optional[str]:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
    ]
    for path_str in candidates:
        if os.path.isfile(path_str):
            return path_str
    return None


def _start_backend_server(discovery: DesktopDiscovery, logger: logging.Logger):
    """Start embedded FastAPI app inside a background Uvicorn server thread."""
    import uvicorn
    from app.main import app as fastapi_app

    fastapi_app.state.desktop_instance = discovery.instance
    config = uvicorn.Config(
        app=fastapi_app,
        host="127.0.0.1",
        port=discovery.port,
        log_config=None,
        access_log=False,
        lifespan="on",
    )
    server = uvicorn.Server(config)
    # Never install process signal handlers from a worker thread
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]

    error_holder: list[Optional[str]] = [None]

    def _serve():
        try:
            server.run()
        except Exception:
            err_text = traceback.format_exc()
            error_holder[0] = err_text
            logger.error("Embedded backend server crashed:\n%s", err_text)

    thread = threading.Thread(target=_serve, name="embedded-uvicorn", daemon=True)
    thread.start()
    return server, thread, error_holder


def _shutdown_backend(server, thread: threading.Thread, logger: logging.Logger) -> None:
    try:
        logger.info("Shutting down embedded backend server...")
        server.should_exit = True
        thread.join(timeout=4.0)
    except Exception as exc:
        logger.warning("Backend shutdown notice: %s", exc)


def _run_smoke_test(base_url: str, out_file: Optional[str], logger: logging.Logger) -> int:
    """Headless self-verification for packaged builds."""
    from app import __version__

    results = {"version": __version__, "base_url": base_url, "checks": {}, "pywebview_ready": False, "ok": False}
    try:
        import webview  # noqa: F401
        import clr  # noqa: F401
        results["pywebview_ready"] = True
    except Exception as exc:
        results["pywebview_error"] = str(exc)

    endpoints = [
        ("/api/health", "application/json"),
        ("/api/calendar/sync-earnings/status", "application/json"),
        ("/api/config", "application/json"),
        ("/api/refresh/status", "application/json"),
        ("/api/dashboard", "application/json"),
        ("/api/dashboard?force_mock=true", "application/json"),
        ("/api/cds/dashboard", "application/json"),
        ("/api/liquidity/dashboard", "application/json"),
        ("/api/analytics/data-health", "application/json"),
        ("/api/valuation/dashboard?mode=point_in_time", "application/json"),
        ("/api/valuation/dashboard?mode=restated", "application/json"),
        ("/api/analytics/tri-pillar", "application/json"),
        ("/api/analytics/cross-asset", "application/json"),
        ("/api/analytics/breadth", "application/json"),
        ("/api/portfolio/risk?strict=true", "application/json"),
        ("/api/portfolio/risk?hedge_benchmark=SPY", "application/json"),
        ("/api/analytics/backtest?horizons=5,10,20", "application/json"),
        ("/api/analytics/backtest/custom?horizon=5", "application/json"),
        ("/", "text/html"),
        ("/cds/", "text/html"),
        ("/liquidity/", "text/html"),
        ("/positioning/", "text/html"),
        ("/valuation/", "text/html"),
        ("/analytics/", "text/html"),
        ("/favicon.ico", ""),
    ]

    all_ok = results["pywebview_ready"]
    for ep, expected_ct in endpoints:
        try:
            req = urllib.request.Request(f"{base_url}{ep}", headers={"User-Agent": f"SmokeTest/{__version__}"})
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                body = resp.read(2048)
                ct = resp.headers.get("Content-Type", "")
                ok = resp.status == 200 and (not expected_ct or expected_ct in ct.lower())
                results["checks"][ep] = {
                    "status": resp.status,
                    "content_type": ct,
                    "bytes_sample": len(body),
                    "ok": ok,
                }
                if not ok:
                    all_ok = False
        except Exception as exc:
            results["checks"][ep] = {"ok": False, "error": str(exc)}
            all_ok = False

    results["ok"] = all_ok
    payload = json.dumps(results, indent=2, ensure_ascii=False)
    logger.info("Smoke test result:\n%s", payload)
    if out_file:
        Path(out_file).write_text(payload, encoding="utf-8")
    else:
        print(payload)
    return 0 if all_ok else 1


def main() -> int:
    multiprocessing.freeze_support()
    _set_windows_app_id()

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--smoke-test-out", type=str, default=None)
    parser.add_argument("--debug", action="store_true")
    args, _ = parser.parse_known_args()

    exe_dir, bundle_dir = _bootstrap_paths()

    # Resolve paths via app.config (also creates data/ directory cleanly)
    from app import __version__
    from app.config import ROOT_DIR, DATA_DIR, FRONTEND_DIST_DIR

    log_path = ROOT_DIR / "logs" / "desktop_app.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if getattr(sys, "frozen", False) and not args.smoke_test:
        null_stream = _NullStream()
        if sys.stdout is None:
            sys.stdout = null_stream  # type: ignore[assignment]
        if sys.stderr is None:
            sys.stderr = null_stream  # type: ignore[assignment]

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_path, encoding="utf-8")],
        force=True,
    )
    # Never log verbose third-party auth JSON payloads (e.g. thetadata.client INFO dumps)
    logging.getLogger("thetadata").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    logger = logging.getLogger("desktop_app")
    logger.info(
        "Launching %s | frozen=%s | root=%s | frontend=%s",
        APP_NAME,
        getattr(sys, "frozen", False),
        ROOT_DIR,
        FRONTEND_DIST_DIR,
    )

    mutex_handle = None
    if not args.smoke_test:
        mutex_handle = _acquire_single_instance_mutex()
        if mutex_handle is None:
            logger.info("Existing instance detected; focusing active window.")
            _focus_existing_window("US Cross-Asset Quant Terminal")
            logging.shutdown()
            return 0

    port = _find_available_port()
    base_url = f"http://127.0.0.1:{port}"
    logger.info("Starting embedded FastAPI server at %s", base_url)

    discovery = DesktopDiscovery(DATA_DIR, port)
    server, server_thread, error_holder = _start_backend_server(discovery, logger)

    if args.smoke_test:
        try:
            if not _wait_for_health(discovery, timeout=25.0, error_holder=error_holder):
                err = error_holder[0] or "Backend health check timed out"
                if args.smoke_test_out:
                    Path(args.smoke_test_out).write_text(
                        json.dumps({"ok": False, "error": err}, indent=2), encoding="utf-8"
                    )
                else:
                    print(json.dumps({"ok": False, "error": err}, indent=2))
                return 1
            return _run_smoke_test(base_url, args.smoke_test_out, logger)
        finally:
            discovery.close()
            _shutdown_backend(server, server_thread, logger)
            logging.shutdown()

    icon_path = _resolve_icon_path(bundle_dir, ROOT_DIR)
    webview_storage = DATA_DIR / "webview_profile"
    webview_storage.mkdir(parents=True, exist_ok=True)

    try:
        import webview

        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True

        window = webview.create_window(
            title=f"{APP_TITLE} v{__version__}",
            html=SPLASH_HTML,
            width=1500,
            height=950,
            min_size=(1080, 680),
            resizable=True,
            maximized=True,
            text_select=True,
            zoomable=True,
            background_color="#060b16",
        )
        window.events.shown += lambda: _apply_dark_titlebar(window)

        def _on_ready(win):
            if FRONTEND_DIST_DIR is None:
                win.load_html(
                    _build_error_html(
                        "Frontend Build Not Found",
                        "Bundled frontend static files were not found. Run build_desktop.bat to package the project.",
                        log_path,
                    )
                )
                return

            if _wait_for_health(discovery, timeout=30.0, error_holder=error_holder):
                logger.info("Backend healthy; navigating desktop panel to %s/", base_url)
                win.load_url(f"{base_url}/")
            else:
                detail = error_holder[0] or f"Timed out waiting for embedded backend at {base_url}/api/health."
                logger.error("Desktop startup error: %s", detail)
                win.load_html(_build_error_html("Dashboard Backend Startup Error", detail, log_path))

        webview.start(
            func=_on_ready,
            args=(window,),
            gui="edgechromium",
            debug=args.debug,
            private_mode=False,
            storage_path=str(webview_storage),
            icon=str(icon_path) if icon_path else None,
        )
    except Exception as exc:
        logger.warning("pywebview native window failed (%s); falling back to standalone app browser.", exc)
        if _wait_for_health(discovery, timeout=25.0, error_holder=error_holder):
            browser_exe = _find_browser_app_executable()
            if browser_exe:
                profile_dir = DATA_DIR / "app_profile"
                profile_dir.mkdir(parents=True, exist_ok=True)
                proc = subprocess.Popen(
                    [
                        browser_exe,
                        f"--user-data-dir={profile_dir}",
                        f"--app={base_url}/",
                        "--window-size=1500,950",
                        "--start-maximized",
                    ],
                    creationflags=CREATE_NO_WINDOW,
                )
                proc.wait()
            else:
                webbrowser.open(f"{base_url}/")
                try:
                    while server_thread.is_alive():
                        time.sleep(0.5)
                except KeyboardInterrupt:
                    pass
    finally:
        discovery.close()
        _shutdown_backend(server, server_thread, logger)
        _release_mutex(mutex_handle)
        logger.info("Desktop application exited cleanly.")
        logging.shutdown()

    if getattr(sys, "frozen", False):
        # Ensure native CLR / gRPC worker threads cannot hold the process alive after GUI closes
        os._exit(0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
