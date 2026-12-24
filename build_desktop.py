"""
Build script to package the US Cross-Asset Market Monitor (美股跨资产数据看板)
into a standalone Windows desktop application (dist/USQuantTerminal/USQuantTerminal.exe).

Steps:
  1. Export the Next.js frontend statically to frontend/out/
  2. Package Python backend + static frontend + native WebView2 GUI with PyInstaller (--windowed)
  3. Copy editable config/ defaults and .env.example (never .env secrets) into dist/USQuantTerminal/
  4. Create Desktop and project-root one-click shortcuts pointing to USQuantTerminal.exe
"""
from __future__ import annotations

import argparse
import json
import tempfile
import os
import shutil
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"
FRONTEND_OUT = FRONTEND_DIR / "out"
BACKEND_DIR = BASE_DIR / "backend"
CONFIG_DIR = BASE_DIR / "config"
ICON_FILE = BASE_DIR / "app_icon.ico"
DIST_APP_DIR = BASE_DIR / "dist" / "USQuantTerminal"
EXE_PATH = DIST_APP_DIR / "USQuantTerminal.exe"

PUBLIC_CONFIG = (
    "cds_entities.json", "iv_ranges.json", "skew_ranges.json",
    "thresholds.json", "ticker_metadata.json", "tickers.json",
)


def copy_public_defaults(source: Path, target: Path) -> None:
    """Exclude local settings, credentials, personal ticker lists and transient files."""
    target.mkdir(parents=True, exist_ok=True)
    for name in PUBLIC_CONFIG:
        path = source / name
        if path.is_symlink() or path.resolve().parent != source.resolve():
            raise ValueError(f"Expected a regular config file: {name}")
        if name == "thresholds.json":
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("notifications", {}).get("webhook_url"):
                raise ValueError("Remove private webhook settings from the public defaults before packaging.")
        shutil.copyfile(path, target / name)


HIDDEN_IMPORTS = [
    "app.main",
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "sqlalchemy.dialects.sqlite",
    "sqlalchemy.sql.default_comparator",
    "scipy.optimize",
    "scipy.stats",
    "polars",
    "zstandard",
    "httpx",
    "httpcore",
    "h11",
    "anyio",
    "anyio._backends._asyncio",
]

EXCLUDED_MODULES = [
    "matplotlib",
    "cv2",
    "onnxruntime",
    "pypdfium2",
    "rapidocr_onnxruntime",
    "statsmodels",
    "yt_dlp",
    "frida",
    "PIL",
    "tkinter",
    "pytest",
    "IPython",
    "notebook",
    "PyQt5",
    "PyQt6",
    "PySide2",
    "PySide6",
    "wx",
    "PyTinyTeX",
    "shapely",
    "pyclipper",
    "fontTools",
    "kiwisolver",
    "contourpy",
    "cycler",
    "patsy",
    "mcp",
    "ruff",
    "imageio_ffmpeg",
    "pypdf",
]


def _run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> None:
    print(f"\n>>> Running: {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=str(cwd), env=env)
    if proc.returncode != 0:
        raise SystemExit(f"Command failed with exit code {proc.returncode}: {' '.join(cmd)}")


def build_frontend_static() -> None:
    print("\n[1/4] Building static Next.js frontend export...")
    if FRONTEND_OUT.exists():
        shutil.rmtree(FRONTEND_OUT)
    env = os.environ.copy()
    env["NEXT_OUTPUT_EXPORT"] = "true"
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
    _run([npm_cmd, "run", "build"], cwd=FRONTEND_DIR, env=env)
    if not (FRONTEND_OUT / "index.html").is_file():
        raise SystemExit(f"Static export failed: missing {FRONTEND_OUT / 'index.html'}")
    print(f"Frontend static export ready: {FRONTEND_OUT}")


def package_version() -> str:
    manifest = json.loads((FRONTEND_DIR / "package.json").read_text(encoding="utf-8"))
    version = manifest["version"]
    parts = version.split(".")
    if len(parts) != 3 or not all(p.isdecimal() and int(p) < 65536 for p in parts):
        raise ValueError("Expected a three-part numeric release version")
    return version


def write_windows_version(target: Path) -> None:
    """Emit the native Windows resource consumed by PyInstaller."""
    version = package_version()
    parts = tuple(map(int, version.split("."))) + (0,)
    target.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={parts}, prodvers={parts}, mask=63, flags=0,
                    OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('FileDescription', 'US Cross-Asset Market Monitor'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('InternalName', 'USQuantTerminal'),
      StringStruct('OriginalFilename', 'USQuantTerminal.exe'),
      StringStruct('ProductName', 'US Cross-Asset Market Monitor'),
      StringStruct('ProductVersion', '{version}')
    ])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)""", encoding="utf-8")


def build_pyinstaller_bundle(public_config: Path) -> None:
    print("\n[2/4] Packaging native Windows desktop application with PyInstaller...")
    sep = ";" if os.name == "nt" else ":"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onedir",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--name",
        "USQuantTerminal",
        "--icon",
        str(ICON_FILE),
        "--paths",
        str(BACKEND_DIR),
        "--add-data",
        f"{FRONTEND_OUT}{sep}frontend_dist",
        "--add-data",
        f"{public_config}{sep}config",
        "--add-data",
        f"{ICON_FILE}{sep}.",
        "--collect-all",
        "webview",
        "--collect-all",
        "pythonnet",
        "--collect-all",
        "clr_loader",
        "--collect-all",
        "thetadata",
        "--collect-all",
        "_polars_runtime_32",
        "--collect-binaries",
        "zstandard",
        "--collect-submodules",
        "grpc",
        "--collect-data",
        "certifi",
        "--collect-data",
        "tzdata",
    ]
    for mod in HIDDEN_IMPORTS:
        cmd.extend(["--hidden-import", mod])
    for mod in EXCLUDED_MODULES:
        cmd.extend(["--exclude-module", mod])

    if os.name == "nt":
        metadata = BASE_DIR / "build" / "version-info.txt"
        metadata.parent.mkdir(parents=True, exist_ok=True)
        write_windows_version(metadata)
        cmd.extend(["--version-file", str(metadata)])
    cmd.append(str(BASE_DIR / "desktop_app.py"))
    _run(cmd, cwd=BASE_DIR)

    if not EXE_PATH.is_file():
        raise SystemExit(f"PyInstaller finished without producing {EXE_PATH}")


def finalize_dist_folder() -> None:
    print("\n[3/4] Copying portable configuration templates into dist/USQuantTerminal...")
    dist_config = DIST_APP_DIR / "config"
    copy_public_defaults(CONFIG_DIR, dist_config)
    shutil.copyfile(BASE_DIR / "LICENSE", DIST_APP_DIR / "LICENSE")

    env_example = BASE_DIR / ".env.example"
    if env_example.is_file():
        shutil.copy2(env_example, DIST_APP_DIR / ".env.example")

    readme_txt = DIST_APP_DIR / "README_DESKTOP.txt"
    readme_txt.write_text(
        f"USQuantTerminal v{package_version()} | Windows x64\n"
        "美股跨资产数据看板 | US Cross-Asset Market Monitor (Desktop Edition)\n"
        "====================================================================\n\n"
        "首页汇总流动性、期权、信用、估值和仓位数据。在「跨资产对比」中查看日历、数据健康和扩展工具。\n\n"
        "默认仅加载本地缓存。在 .env 设置 AUTO_SYNC_ON_OPEN=true 可启用后台更新。\n"
        "期权行情为 THETADATA FREE EOD · 1-DAY DELAYED，IV 与 Delta 由本地 BSM 模型推算。\n\n"
        "1. 直接双击 USQuantTerminal.exe 即可弹出独立桌面看板（无需终端窗口、无需手动打开浏览器）。\n"
        "2. 在当前项目目录内运行时，程序自动共享项目根目录的 data/options_skew.db、.env 和 config/。\n"
        "3. 如需复制到其他 Windows 电脑独立运行，可将整个 USQuantTerminal 文件夹拷贝过去：\n"
        "   - 将 .env.example 复制为 .env 并填入 ThetaData 凭据（或在面板中开启演示模式浏览示例数据）。\n"
        "   - 数据库和缓存会自动保存在本文件夹的 data/ 子目录中。\n",
        encoding="utf-8",
    )


def create_app_shortcuts() -> None:
    print("\n[4/4] Creating one-click Windows shortcuts...")
    from create_desktop_shortcut import create_shortcuts

    create_shortcuts(BASE_DIR)


def main() -> int:
    parser = argparse.ArgumentParser(description="Package US Cross-Asset Market Monitor Desktop App")
    parser.add_argument("--skip-frontend", action="store_true", help="Reuse existing frontend/out static export")
    parser.add_argument("--no-shortcuts", action="store_true", help="Skip creating .lnk shortcuts")
    args = parser.parse_args()

    if not (args.skip_frontend and (FRONTEND_OUT / "index.html").is_file()):
        build_frontend_static()
    else:
        print(f"\n[1/4] Reusing existing static frontend export: {FRONTEND_OUT}")

    if any((DIST_APP_DIR / name).exists() for name in (".env", "data", "logs")) or any(
        (DIST_APP_DIR / "config").glob("*.local.json")
    ):
        raise SystemExit("This build folder contains local state. Package in a clean checkout.")
    with tempfile.TemporaryDirectory(prefix="quant-build-") as temp:
        public_config = Path(temp) / "config"
        copy_public_defaults(CONFIG_DIR, public_config)
        build_pyinstaller_bundle(public_config)
    finalize_dist_folder()
    if not args.no_shortcuts:
        create_app_shortcuts()

    print("\n========================================================")
    print(f"  Build complete! Executable: {EXE_PATH}")
    print("========================================================")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
