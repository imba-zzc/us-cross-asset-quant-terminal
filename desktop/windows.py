"""The existing Windows-only Edge, Win32 and browser fallback path."""

from __future__ import annotations
import ctypes
import logging
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from typing import Optional

APP_USER_MODEL_ID = "Antigravity.USQuantTerminal.1"
SINGLE_INSTANCE_MUTEX = "Local\\USQuantTerminal_SingleInstance_v1"
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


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


def acquire():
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


def release(handle) -> None:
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


def run(runtime, args, bundle_dir, log_path, APP_TITLE, SPLASH_HTML, _build_error_html):
    from app import __version__
    from app.config import DATA_DIR, FRONTEND_DIST_DIR, ROOT_DIR

    logger = logging.getLogger("desktop_app")
    base_url = runtime.url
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

            if runtime.ready():
                logger.info("Backend healthy; navigating desktop panel to %s/", base_url)
                win.load_url(f"{base_url}/")
            else:
                detail = f"Timed out waiting for embedded backend at {base_url}/api/health."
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
        if runtime.ready():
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
                    while runtime.alive():
                        time.sleep(0.5)
                except KeyboardInterrupt:
                    pass
