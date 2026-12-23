"""Build and independently verify the installed Apple Silicon desktop application."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from build_desktop import BASE_DIR, FRONTEND_DIR, PUBLIC_CONFIG, copy_public_defaults, package_version
from desktop.exports import PAGES
from desktop.paths import NAME
from desktop.smoke import assets
from scripts.check_public_files import problems

DEST = BASE_DIR / "dist" / "macos"
WORK = BASE_DIR / "build" / "macos"
BUNDLE_ID = "io.github.imba-zzc.USQuantTerminal"


def command(*args, timeout=120, **options):
    try:
        return subprocess.run(
            list(map(str, args)), capture_output=True, check=True, timeout=timeout, **options
        ).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(
            f"{args[0]} failed or timed out (exit {getattr(exc, 'returncode', 'timeout')})"
        ) from None


def version():
    value = package_version()
    module = ast.parse((BASE_DIR / "backend/app/__init__.py").read_text(encoding="utf-8"))
    versions = [
        ast.literal_eval(node.value)
        for node in module.body
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "__version__"
    ]
    if versions != [value]:
        raise ValueError("Backend and frontend versions differ")
    return value


def preflight():
    if sys.platform != "darwin" or platform.machine() != "arm64":
        raise SystemExit(
            "Requires native Apple Silicon macOS and arm64 Python. Disable Rosetta for the build shell."
        )
    if sys.version_info[:2] != (3, 13):
        raise SystemExit("Use CPython 3.13 arm64")
    for tool in (
        "shasum",
        "open",
        "xcode-select",
        "xcrun",
        "lipo",
        "otool",
        "hdiutil",
        "file",
        "plutil",
        "codesign",
        "ditto",
        "iconutil",
        "npm",
        "node",
    ):
        if shutil.which(tool) is None:
            raise SystemExit(f"Missing tool: {tool}")
    command("xcode-select", "-p")
    command("xcrun", "--find", "otool")
    command("npm", "--version")
    if command("uname", "-m").strip() != b"arm64" or not command("node", "-v").startswith(b"v22."):
        raise SystemExit("Requires an arm64 host and Node.js 22")
    command(sys.executable, "-m", "pip", "check")


def checked_defaults(target):
    copy_public_defaults(BASE_DIR / "config", target)
    for name in PUBLIC_CONFIG:
        check_clean(target / name, f"config/{name}")


def check_clean(file, relative):
    if file.is_symlink() or file.read_bytes() != command("git", "show", f"HEAD:{relative}", cwd=BASE_DIR):
        raise ValueError(f"Only clean public build inputs allowed: {relative}")


def environment():
    env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG", "TMPDIR", "USER") if k in os.environ}
    env.update(
        NEXT_TELEMETRY_DISABLED="1", NEXT_OUTPUT_EXPORT="true", NEXT_PUBLIC_API_URL="", PYTHONNOUSERSITE="1"
    )
    return env


def check_frontend(out):
    for page in PAGES:
        html = (out / page.strip("/") / "index.html").read_text(encoding="utf-8")
        for item in assets(html):
            path = out / item.lstrip("/")
            if not path.resolve().is_relative_to(out.resolve()) or not path.is_file() or not path.stat().st_size:
                raise ValueError("Missing or invalid frontend asset")
    if not (out / "favicon.ico").stat().st_size:
        raise ValueError("Missing icon")
    for path in out.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            if re.search(
                rb"https?://(?:localhost|127\.0\.0\.1):(?:8000|3000)|THETADATA_API_KEY\s*=", data
            ) or any(problems(path.relative_to(out), data)):
                raise ValueError("Unexpected private frontend input")


def build_frontend(stage):
    # Next auto-loads .env* from its project directory. Give it a fresh directory, even locally.
    target = stage / "frontend"
    target.mkdir()
    for item in (
        "tsconfig.json",
        "package.json",
        "package-lock.json",
        "next-env.d.ts",
        "next.config.js",
        "postcss.config.js",
        "tailwind.config.js",
        "public/favicon.ico",
    ):
        check_clean(FRONTEND_DIR / item, f"frontend/{item}")
        (target / item).parent.mkdir(exist_ok=True)
        shutil.copyfile(FRONTEND_DIR / item, target / item)
    for path in (FRONTEND_DIR / "src").rglob("*"):
        if path.is_symlink():
            raise ValueError("Linked frontend source")
        if path.is_file() and path.suffix in (".ts", ".tsx", ".css", ".js"):
            relative = path.relative_to(FRONTEND_DIR)
            if any(problems(relative, path.read_bytes())):
                raise ValueError("Private frontend source")
            (target / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target / relative)
    (target / "node_modules").symlink_to(FRONTEND_DIR / "node_modules", target_is_directory=True)
    subprocess.run(["npm", "run", "build"], cwd=target, env=environment(), check=True, timeout=600)
    check_frontend(target / "out")


def make_icon(stage):
    from PIL import Image

    iconset = stage / f"{NAME}.iconset"
    iconset.mkdir()
    with Image.open(BASE_DIR / "app_icon.ico") as source:
        for size in (16, 32, 128, 256, 512):
            for scale, suffix in ((1, ""), (2, "@2x")):
                dim = size * scale
                resized = source.convert("RGBA").resize((dim, dim), Image.Resampling.LANCZOS)
                resized.save(iconset / f"icon_{size}x{size}{suffix}.png")
    command("iconutil", "-c", "icns", iconset)
    with Image.open(stage / f"{NAME}.icns") as test:
        test.load()
        if test.size != (1024, 1024):
            raise ValueError("Invalid ICNS")


def build_app(stage, release, identity=None):
    checked_defaults(stage / "config")
    for item in ("LICENSE", "app_icon.ico"):
        check_clean(BASE_DIR / item, item)
    build_frontend(stage)
    make_icon(stage)
    env = environment()
    env.update(UQT_VERSION=release, UQT_STAGE=str(stage), PYINSTALLER_CONFIG_DIR=str(stage / "cache"))
    if identity:
        env["UQT_SIGN_IDENTITY"] = identity
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--distpath",
            stage / "dist",
            "--workpath",
            stage / "pyi",
            BASE_DIR / "scripts/macos.spec",
        ],
        env=env,
        cwd=BASE_DIR,
        timeout=1200,
        check=True,
    )
    return stage / "dist" / f"{NAME}.app"


def sha256(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check_private(path):
    name = path.name.lower()
    if (
        name.startswith(".env")
        or name.endswith(
            (
                ".db",
                ".db-wal",
                ".db-shm",
                ".db-journal",
                ".local.json",
                ".sqlite",
                ".sqlite3",
                ".log",
                ".key",
                ".pfx",
                ".p12",
                ".p8",
                ".cer",
                ".bak",
                ".exe",
                ".dll",
            )
        )
        or name
        in {
            "quant-terminal-instance.json",
            "desktop.lock",
            "webview_profile",
            "app_profile",
            "data",
            "logs",
            "mcp_server",
            "node_modules",
            "portfolio",
            "credentials.json",
        }
        or (
            name.endswith(".pem")
            and not path.as_posix().endswith(("/certifi/cacert.pem", "/grpc/_cython/_credentials/roots.pem"))
        )
    ):
        raise ValueError("Private or non-Mac file in application")


def check_bundle(app, release, official=False):
    contents = app / "Contents"
    resources = contents / "Resources"
    command("plutil", "-lint", contents / "Info.plist")
    info = plistlib.loads((contents / "Info.plist").read_bytes())
    if (
        info["CFBundleIdentifier"] != BUNDLE_ID
        or info["CFBundleShortVersionString"] != release
        or info["CFBundleVersion"] != release
        or info["CFBundleExecutable"] != NAME
        or info["LSMinimumSystemVersion"] != "15.0"
        or not (resources / info["CFBundleIconFile"]).is_file()
        or info.get("NSAppTransportSecurity", {}).get("NSAllowsArbitraryLoads")
    ):
        raise ValueError("Invalid bundle metadata")
    check_clean(resources / "LICENSE", "LICENSE")
    cfg = resources / "config"
    if {p.name for p in cfg.iterdir()} != set(PUBLIC_CONFIG):
        raise ValueError("Unexpected config file")
    for name in PUBLIC_CONFIG:
        check_clean(cfg / name, f"config/{name}")
    check_frontend(resources / "frontend_dist")
    main = contents / "MacOS" / NAME
    if not os.access(main, os.X_OK) or command("lipo", "-archs", main).strip() != b"arm64":
        raise ValueError("Invalid main executable")
    natives = []
    for path in app.rglob("*"):
        check_private(path)
        if path.is_symlink():
            if os.path.isabs(os.readlink(path)) or not path.resolve(strict=True).is_relative_to(app.resolve()):
                raise ValueError("Escaping or nonrelocatable link")
        elif path.is_file():
            with path.open("rb") as f:
                magic = f.read(4)
            if magic in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf", b"\xce\xfa\xed\xfe"):
                natives.append(path)
            elif path.suffix in (".dylib", ".so"):
                raise ValueError("Invalid binary")
            elif path.suffix.lower() in (".json", ".txt", ".yaml", ".toml", ".pem", ".js", ".html", ".xml"):
                issues = set(problems(path.relative_to(app), path.read_bytes()))
                if path.suffix == ".pem" and b"BEGIN CERTIFICATE" in path.read_bytes():
                    # The only permitted PEMs are public trust stores. Still scan for private keys.
                    issues.discard("local state or build output")
                if issues:
                    raise ValueError("Private content in resources")
    for start in range(0, len(natives), 60):
        group = natives[start : start + 60]
        details = command("file", "-b", *group).decode().splitlines()
        if any("arm64" not in line for line in details):
            raise ValueError("Non-arm64 code in bundle")
        libs = command("otool", "-arch", "arm64", "-L", *group).decode()
        for dep in re.findall(r"^\s+(.+?) \(compatibility version", libs, re.M):
            if not dep.startswith(
                ("@rpath/", "@loader_path/", "@executable_path/", "/usr/lib/", "/System/Library/")
            ):
                raise ValueError("Non-relocatable native dependency")
        commands = command("otool", "-arch", "arm64", "-l", *group).decode()
        for target in re.findall(r"^\s+minos (\d+)\.(\d+)", commands, re.M):
            if tuple(map(int, target)) > (15, 0):
                raise ValueError("Native deployment target exceeds declared minimum")
        if re.search(r"^\s+path (?:/opt/|/usr/local/|/Users/)", commands, re.M):
            raise ValueError("Non-relocatable RPATH")
    command("codesign", "--verify", "--deep", "--strict", "--verbose=2", app)
    signature = subprocess.run(
        ["codesign", "-dv", "--verbose=4", app], capture_output=True, check=True, timeout=60
    ).stderr
    if official:
        if not all(
            item in signature for item in (b"Authority=Developer ID Application:", b"runtime", b"Timestamp=")
        ):
            raise ValueError("Expected Developer ID with hardened runtime and timestamp")
    elif b"Signature=adhoc" not in signature:
        raise ValueError("Expected ad-hoc signature")
    return len(natives)


def notarize(target, profile, *, app=False):
    submission = target
    if app:
        submission = target.with_suffix(".zip")
        command("ditto", "-c", "-k", "--keepParent", target, submission)
    result = command(
        "xcrun",
        "notarytool",
        "submit",
        submission,
        "--keychain-profile",
        profile,
        "--wait",
        "--output-format",
        "json",
        timeout=3600,
    )
    if json.loads(result)["status"] != "Accepted":
        raise RuntimeError("Apple notarization was not accepted")
    command("xcrun", "stapler", "staple", target)
    command("xcrun", "stapler", "validate", target)
    if app:
        command("spctl", "-a", "-t", "exec", "-vv", target)
    else:
        command("spctl", "-a", "-t", "open", "--context", "context:primary-signature", "-vv", target)


def create_dmg(stage, app, release, identity=None, profile=None):
    source = stage / "image"
    source.mkdir()
    command("ditto", app, source / app.name)
    (source / "Applications").symlink_to("/Applications", target_is_directory=True)
    dmg = stage / f"{NAME}-v{release}-macos-arm64.dmg"
    command(
        "hdiutil",
        "create",
        "-fs",
        "HFS+",
        "-format",
        "UDZO",
        "-volname",
        NAME,
        "-srcfolder",
        source,
        dmg,
        timeout=600,
    )
    if identity:
        command("codesign", "--sign", identity, "--timestamp", dmg)
        command("codesign", "--verify", "--strict", dmg)
        notarize(dmg, profile)
    command("hdiutil", "verify", dmg, timeout=300)
    return dmg


def parse(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", required=False, default="arm64", choices=["arm64"])
    parser.add_argument("--dmg", action="store_true", help="Build and verify an installable disk image")
    parser.add_argument(
        "--official", action="store_true", help="Use Developer ID and submit to Apple (explicit opt-in)"
    )
    args = parser.parse_args(argv)
    if args.official and (
        not args.dmg
        or not os.getenv("UQT_DEVELOPER_ID", "").startswith("Developer ID Application:")
        or not os.getenv("UQT_NOTARY_PROFILE", "").strip()
    ):
        parser.error("Official builds require --dmg, UQT_DEVELOPER_ID and UQT_NOTARY_PROFILE")
    return args


def main(argv=None):
    args = parse(argv)
    preflight()
    release = version()
    from scripts.verify_macos import verify

    identity = os.environ["UQT_DEVELOPER_ID"] if args.official else None
    profile = os.environ["UQT_NOTARY_PROFILE"] if args.official else None
    for directory in (WORK, DEST):
        if directory.resolve() != directory:
            raise ValueError("Refusing redirected build directories")
        directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORK) as staging:
        stage = Path(staging)
        app = build_app(stage, release, identity)
        count = check_bundle(app, release, args.official)
        if args.official:
            notarize(app, profile, app=True)
        dmg = create_dmg(stage, app, release, identity, profile) if args.dmg else None
        report = verify(app, dmg, release, args.official)
        report.update(
            commit=command("git", "rev-parse", "HEAD", cwd=BASE_DIR).decode().strip(),
            working_tree="modified" if command("git", "status", "--porcelain", cwd=BASE_DIR) else "clean",
            native_files=count,
            os=platform.mac_ver()[0],
            python=platform.python_version(),
        )
        output = stage / "verification-macos-arm64.json"
        files = [app, output]
        if dmg:
            checksum = stage / "SHA256-macos-arm64.txt"
            report["sha256"] = sha256(dmg)
            checksum.write_text(f"{report['sha256']}  {dmg.name}\n", encoding="ascii")
            command("shasum", "-a", "256", "-c", checksum.name, cwd=stage)
            files.extend([dmg, checksum])
        output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        if any(problems(Path(output.name), output.read_bytes())):
            raise ValueError("Review verification report")
        existing = DEST / app.name
        if existing.exists():
            # Never recursively delete an arbitrary dist folder. Move only a previous clean bundle.
            check_bundle(
                existing,
                plistlib.loads((existing / "Contents/Info.plist").read_bytes())["CFBundleVersion"],
                official=b"Authority=Developer ID Application:"
                in subprocess.run(["codesign", "-dv", existing], capture_output=True, timeout=60).stderr,
            )
            existing.rename(stage / "previous.app")
        for file in files:
            file.replace(DEST / file.name)
        print(f"Verified {NAME} {release} arm64 in dist/macos, {count} native files")
        print("Developer ID, notarized" if args.official else "Ad-hoc only. No Developer ID or notarization.")


if __name__ == "__main__":
    main()
