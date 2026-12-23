"""
US Cross-Asset Quant Terminal (美股跨资产量化终端) - Native Desktop Application

Single-process desktop application that embeds:
  1. FastAPI + Uvicorn analytics backend (in-process thread on localhost)
  2. Statically exported Next.js terminal UI served on the same origin
     (Options Vol/Skew · 5Y CDS Credit · US Market Liquidity · Quant Research Lab)
  3. Native Cocoa/WKWebView or Windows Edge WebView2 via pywebview.

Zero console/terminal windows are opened, and closing the panel cleanly shuts down all services.
"""

from __future__ import annotations

import argparse
import contextlib
import platform
from logging.handlers import RotatingFileHandler
import http.client
import json
import logging
import multiprocessing
import os
import socket
import secrets
import tempfile
import sys
import threading
import time
from pathlib import Path
from typing import Optional

APP_NAME = "USQuantTerminal"
APP_TITLE = "美股跨资产量化终端 | US Cross-Asset Quant Terminal"
PREFERRED_PORTS = list(range(18420, 18431))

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


def _bind_socket():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    for port in [*PREFERRED_PORTS, 0]:
        try:
            sock.bind(("127.0.0.1", port))
            return sock
        except OSError:
            if not port:
                sock.close()
                raise


def _find_available_port() -> int:
    # Kept for source integrations. The desktop itself retains the socket.
    with _bind_socket() as sock:
        return sock.getsockname()[1]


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
    *,
    homepage=False,
    stop=None,
) -> bool:
    from app import __version__

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if (error_holder and error_holder[0] is not None) or (stop and stop.is_set()):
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
                if homepage:
                    conn.request("GET", "/")
                    home = conn.getresponse()
                    if (
                        home.status != 200
                        or home.headers.get_content_type() != "text/html"
                        or b"/_next/static/" not in home.read()
                    ):
                        return False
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


def _start_backend_server(discovery: DesktopDiscovery, logger: logging.Logger, sock=None):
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
        timeout_graceful_shutdown=12,
    )
    server = uvicorn.Server(config)
    # Never install process signal handlers from a worker thread
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]

    error_holder: list[Optional[str]] = [None]

    def _serve():
        try:
            server.run(sockets=[sock] if sock else None)
        except BaseException as exc:
            error_holder[0] = type(exc).__name__
            logger.error("Embedded backend stopped (%s)", error_holder[0])
        finally:
            if not server.started:
                error_holder[0] = error_holder[0] or "StartupError"

    thread = threading.Thread(target=_serve, name="embedded-uvicorn", daemon=True)
    thread.start()
    return server, thread, error_holder


def _shutdown_backend(server, thread: threading.Thread, logger: logging.Logger) -> None:
    try:
        logger.info("Shutting down embedded backend server...")
        server.should_exit = True
        thread.join(timeout=20.0)
    except Exception as exc:
        logger.warning("Backend shutdown notice: %s", exc)


class Runtime:
    """Keep one bound socket, one lifespan and one discovery identity per window."""

    def __init__(self, directory):
        self.sock = _bind_socket()
        self.port = self.sock.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.discovery = DesktopDiscovery(directory, self.port)
        self.logger = logging.getLogger("desktop_app")
        self.stopping = threading.Event()
        self.initialized = threading.Event()
        self.backend = None
        self.error = None
        self.worker = threading.Thread(target=self._start, name="desktop-bootstrap", daemon=True)

    def _start(self):
        try:
            from app.config import FRONTEND_DIST_DIR

            if not FRONTEND_DIST_DIR:
                self.error = "MissingFrontend"
            elif not self.stopping.is_set():
                if sys.platform == "darwin":
                    from desktop.smoke import PAGES, assets

                    self.error = "MissingFrontend"
                    for page in PAGES:
                        html = (FRONTEND_DIST_DIR / page.strip("/") / "index.html").read_text(encoding="utf-8")
                        for asset in assets(html):
                            if not (FRONTEND_DIST_DIR / asset.lstrip("/")).is_file():
                                return
                    self.error = None
                self.backend = _start_backend_server(self.discovery, self.logger, self.sock)
        except Exception as exc:
            self.error = self.error or type(exc).__name__
            self.logger.error("Initialization failed (%s)", self.error)
        finally:
            self.initialized.set()

    def alive(self):
        return self.backend is not None and self.backend[1].is_alive()

    def ready(self, timeout=60):
        deadline = time.monotonic() + timeout
        while not self.initialized.wait(0.1):
            if self.stopping.is_set() or time.monotonic() >= deadline:
                return False
        if not self.backend:
            return False
        ok = _wait_for_health(
            self.discovery, deadline - time.monotonic(), self.backend[2], homepage=True, stop=self.stopping
        )
        self.error = self.backend[2][0]
        return ok and self.alive()

    def close(self):
        self.stopping.set()
        self.discovery.close()
        self.worker.join(15)
        if self.backend:
            _shutdown_backend(*self.backend[:2], self.logger)
        self.sock.close()
        return not self.worker.is_alive() and not self.alive()


def _smoke_environment(root):
    # Discard provider, proxy, dotenv, DB and scheduler overrides before any app import.
    keep = {
        "PATH",
        "LANG",
        "LC_ALL",
        "TMPDIR",
        "TMP",
        "TEMP",
        "HOME",
        "USER",
        "LOGNAME",
        "SYSTEMROOT",
        "WINDIR",
        "APPDATA",
        "LOCALAPPDATA",
        "USERPROFILE",
        "COMSPEC",
        "PATHEXT",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "PROGRAMDATA",
        "SYSTEMDRIVE",
        "COMMONPROGRAMFILES",
        "XPC_SERVICE_NAME",
        "XPC_FLAGS",
        "__CF_USER_TEXT_ENCODING",
        "__CFBUNDLEIDENTIFIER",
    }
    for key in list(os.environ):
        if key.upper() not in keep and not key.startswith(("_PYI_", "DYLD_", "DOTNET_")):
            del os.environ[key]
    os.environ.update(
        APP_ROOT_DIR=str(root),
        SERVE_FRONTEND="true",
        AUTO_SYNC_ENABLED="false",
        AUTO_SYNC_ON_OPEN="false",
        UQT_SMOKE="1",
    )


def _launch(stack, args, report):
    mac = sys.platform == "darwin"
    smoke = args.smoke_test or args.ui_smoke_test
    if smoke:
        _smoke_environment(Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="uqt-smoke-"))))
        report["external_attempts"] = 0

        def offline(event, arguments):
            if event == "socket.connect":
                address = arguments[1]
                if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1"):
                    report["external_attempts"] += 1
                    raise PermissionError("Offline smoke only")

        sys.addaudithook(offline)
    _, bundle = _bootstrap_paths()
    if mac:
        from desktop import macos
        from desktop.paths import MacPaths, acquire_lock

        os.umask(0o077)
        paths = MacPaths.resolve(Path.home(), os.environ.get("APP_ROOT_DIR", ""))
        paths.prepare()
        lock = acquire_lock(paths.run, None if smoke else macos.activate)
        if lock is None:
            return 1 if smoke else 0
        stack.enter_context(lock)
        paths.check_settings()
        discovery_dir, logs = paths.run, paths.logs
    else:
        from desktop import windows

        windows._set_windows_app_id()
        if not smoke:
            handle = windows.acquire()
            if handle is None:
                windows._focus_existing_window("US Cross-Asset Quant Terminal")
                return 0
            stack.callback(windows.release, handle)
        from app.config import DATA_DIR, ROOT_DIR

        discovery_dir, logs = DATA_DIR, ROOT_DIR / "logs"
        logs.mkdir(parents=True, exist_ok=True)

    from app import __version__

    report["version"] = __version__
    log_path = logs / "desktop_app.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[RotatingFileHandler(log_path, maxBytes=2**21, backupCount=3, encoding="utf-8")],
        force=True,
    )
    stack.callback(logging.shutdown)
    for name in ("thetadata", "httpx"):
        logging.getLogger(name).setLevel(logging.WARNING)
    runtime = Runtime(discovery_dir)
    report["base_url"] = runtime.url
    runtime.worker.start()
    try:
        if args.smoke_test:
            if not runtime.ready():
                raise RuntimeError("Backend unavailable")
            report["startup"] = "passed"
            from desktop.smoke import probe

            probe(runtime.port, report)
        elif mac:
            if not macos.run(runtime, paths, args, report, APP_TITLE, SPLASH_HTML):
                return 1
        else:
            windows.run(runtime, args, bundle, log_path, APP_TITLE, SPLASH_HTML, _build_error_html)
    finally:
        clean = runtime.close()
        report["cleanup"] = "passed" if clean else "failed"
    if not clean:
        raise RuntimeError("Shutdown timed out")
    if report.get("external_attempts"):
        raise RuntimeError("Unexpected network connection")
    return 0


def main() -> int:
    multiprocessing.freeze_support()
    if sys.stdout is None:
        sys.stdout = _NullStream()
    if sys.stderr is None:
        sys.stderr = _NullStream()
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--smoke-test", action="store_true")
    mode.add_argument("--ui-smoke-test", action="store_true")
    parser.add_argument("--smoke-test-out")
    parser.add_argument("--debug", action="store_true")
    args, _ = parser.parse_known_args()
    smoke = args.smoke_test or args.ui_smoke_test
    if args.ui_smoke_test and sys.platform != "darwin":
        parser.error("WKWebView verification requires macOS")
    report = dict(
        platform=sys.platform,
        arch=platform.machine(),
        frozen=bool(getattr(sys, "frozen", False)),
        checks={},
        pywebview_ready=False,
        ok=False,
        gui="not_run",
        live_provider="not_run",
        developer_id="not_run",
        notarization="not_run",
        reason="Offline startup verification only",
    )
    try:
        with contextlib.ExitStack() as stack:
            status = _launch(stack, args, report)
        report["ok"] = status == 0
    except Exception as exc:
        status = 1
        report["error"] = type(exc).__name__
        if args.ui_smoke_test:
            report["gui"] = "failed"
        if not smoke:
            if sys.platform == "darwin":
                from desktop.macos import alert, RECOVERY

                alert(RECOVERY)
            else:
                raise
        elif not report["frozen"]:
            import traceback

            traceback.print_exc()
    if smoke:
        payload = json.dumps(report, indent=2, ensure_ascii=False)
        if args.smoke_test_out:
            Path(args.smoke_test_out).write_text(payload, encoding="utf-8")
        else:
            print(payload)
    elif os.name == "nt" and getattr(sys, "frozen", False):
        os._exit(status)  # Release native CLR threads after normal Windows shutdown.
    return status


if __name__ == "__main__":
    raise SystemExit(main())
