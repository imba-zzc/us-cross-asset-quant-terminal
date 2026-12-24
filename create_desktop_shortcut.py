"""
Create Windows shortcuts for the packaged US Cross-Asset Market Monitor (美股跨资产数据看板).
Prefers the standalone packaged executable (dist/USQuantTerminal/USQuantTerminal.exe)
so clicking launches the native desktop terminal directly with zero terminal windows.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _create_lnk(
    shortcut_path: Path,
    target_path: Path,
    arguments: str,
    working_dir: Path,
    icon_file: Path,
    description: str,
) -> bool:
    vbs_content = (
        'Set ws = CreateObject("WScript.Shell")\n'
        f'Set link = ws.CreateShortcut("{shortcut_path}")\n'
        f'link.TargetPath = "{target_path}"\n'
        f'link.Arguments = "{arguments}"\n'
        f'link.WorkingDirectory = "{working_dir}"\n'
        f'link.IconLocation = "{icon_file},0"\n'
        f'link.Description = "{description}"\n'
        "link.Save\n"
    )
    vbs_path = shortcut_path.parent / f"_tmp_shortcut_{shortcut_path.stem}.vbs"
    try:
        vbs_path.write_text(vbs_content, encoding="utf-16")
        res = subprocess.run(["cscript", "//nologo", str(vbs_path)], capture_output=True, text=True)
        if res.returncode != 0 and res.stderr:
            print(f"cscript warning: {res.stderr.strip()}")
    finally:
        if vbs_path.exists():
            vbs_path.unlink()
    return shortcut_path.is_file()


def create_shortcuts(base_dir: Path | None = None) -> tuple[Path, Path]:
    base_dir = (base_dir or Path(__file__).resolve().parent).resolve()
    icon_file = base_dir / "app_icon.ico"
    packaged_exe = base_dir / "dist" / "USQuantTerminal" / "USQuantTerminal.exe"

    if packaged_exe.is_file():
        target = packaged_exe
        arguments = ""
        working_dir = packaged_exe.parent
        mode_label = f"Packaged EXE: {packaged_exe}"
    else:
        venv_pythonw = base_dir / "backend" / ".venv" / "Scripts" / "pythonw.exe"
        if venv_pythonw.exists():
            target = venv_pythonw
        else:
            candidate = Path(sys.executable).with_name("pythonw.exe")
            target = candidate if candidate.exists() else Path(sys.executable)
        arguments = f'""{base_dir / "app_launcher.pyw"}""'
        working_dir = base_dir
        mode_label = f"Pythonw Launcher: {target}"

    desktop_dir = Path.home() / "Desktop"
    desktop_shortcut = desktop_dir / "美股跨资产数据看板.lnk"
    local_shortcut = base_dir / "美股跨资产数据看板.lnk"
    desc = "美股跨资产数据看板 | US Cross-Asset Market Monitor (Options Vol · 5Y CDS · US Liquidity · Index Valuations · Positioning)"

    ok_desktop = _create_lnk(desktop_shortcut, target, arguments, working_dir, icon_file, desc)
    ok_local = _create_lnk(local_shortcut, target, arguments, working_dir, icon_file, desc)

    if ok_desktop:
        print(f"Desktop shortcut created: {desktop_shortcut} ({mode_label})")
    else:
        print(f"Failed to create desktop shortcut: {desktop_shortcut}")

    if ok_local:
        print(f"Project shortcut created: {local_shortcut} ({mode_label})")
    else:
        print(f"Failed to create project shortcut: {local_shortcut}")

    return desktop_shortcut, local_shortcut


if __name__ == "__main__":
    create_shortcuts()
