"""
US Cross-Asset Quant Terminal (美股跨资产量化终端) - Windowless Desktop Launcher (.pyw)

If the packaged standalone executable (dist/USQuantTerminal/USQuantTerminal.exe)
exists, launches it directly with zero terminal windows. Otherwise runs desktop_app.py
in-process with the embedded backend and native WebView2 window.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PACKAGED_EXE = BASE_DIR / "dist" / "USQuantTerminal" / "USQuantTerminal.exe"


def main() -> int:
    if os.name == "nt" and PACKAGED_EXE.is_file():
        subprocess.Popen([str(PACKAGED_EXE)], cwd=str(PACKAGED_EXE.parent))
        return 0

    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))
    os.environ.setdefault("SERVE_FRONTEND", "true")

    from desktop_app import main as run_desktop_app

    return run_desktop_app()


if __name__ == "__main__":
    raise SystemExit(main())
