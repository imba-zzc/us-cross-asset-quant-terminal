# -*- mode: python ; coding: utf-8 -*-
"""Run via build_macos.py. All mutable inputs come from its private staging area."""
import os
from pathlib import Path
from PyInstaller.utils.hooks import copy_metadata, collect_data_files

root = Path(SPECPATH).parent
stage = Path(os.environ["UQT_STAGE"])
version = os.environ["UQT_VERSION"]
identity = os.environ.get("UQT_SIGN_IDENTITY")
name = "USQuantTerminal"
datas = [(str(stage / "frontend" / "out"), "frontend_dist"),
         (str(stage / "config"), "config"), (str(root / "LICENSE"), ".")]
for package in ("certifi", "tzdata"):
    datas += collect_data_files(package)
datas += copy_metadata("thetadata")

a = Analysis([str(root / "desktop_app.py")], pathex=[str(root), str(root / "backend")],
             datas=datas, binaries=[],
             hiddenimports=["app.main", "webview.platforms.cocoa", "PyObjCTools.AppHelper",
                            "uvicorn.logging", "uvicorn.lifespan.on", "uvicorn.loops.auto",
                            "uvicorn.protocols.http.auto", "uvicorn.protocols.websockets.auto",
                            "uvicorn.protocols.http.h11_impl", "anyio._backends._asyncio",
                            "sqlalchemy.dialects.sqlite", "_polars_runtime_32._polars_runtime",
                            "grpc._cython.cygrpc", "zstandard.backend_c"],
             excludes=["desktop.windows", "clr", "clr_loader", "pythonnet", "webview.platforms.winforms",
                       "webview.platforms.edgechromium", "webview.platforms.mshtml", "webview.platforms.gtk",
                       "webview.platforms.qt", "tkinter", "pytest", "IPython", "PyQt5", "PyQt6", "PySide6",
                       "matplotlib", "PIL", "mcp", "quant_terminal_mcp", "pandas.tests", "numpy.tests"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=name, console=False,
          target_arch="arm64", codesign_identity=identity, upx=False, argv_emulation=False)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name=name)
app = BUNDLE(coll, name=name + ".app", icon=str(stage / (name + ".icns")),
             bundle_identifier="io.github.imba-zzc.USQuantTerminal", version=version,
             info_plist={"CFBundleVersion": version, "LSMinimumSystemVersion": "15.0",
                         "NSHighResolutionCapable": True, "NSRequiresAquaSystemAppearance": False})
