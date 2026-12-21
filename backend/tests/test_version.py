"""Check every release surface against the same application version."""
import importlib.util
import json
from pathlib import Path

from app import __version__
from app.main import app


ROOT = Path(__file__).resolve().parents[2]


def test_release_versions_agree(api_client, tmp_path):
    manifest = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "frontend/package-lock.json").read_text(encoding="utf-8"))
    assert lock["name"] == lock["packages"][""]["name"] == manifest["name"]
    assert lock["version"] == lock["packages"][""]["version"] == manifest["version"] == __version__
    assert app.version == api_client.get("/api/health").json()["version"] == __version__
    assert api_client.get("/openapi.json").json()["info"]["version"] == __version__
    assert f"USQuantTerminal/{__version__} " in (ROOT / ".env.example").read_text(encoding="utf-8")

    spec = importlib.util.spec_from_file_location("build_desktop", ROOT / "build_desktop.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    metadata = tmp_path / "version-info.txt"
    build.write_windows_version(metadata)
    resource = metadata.read_text(encoding="utf-8")
    for key in ("FileVersion", "ProductVersion"):
        assert f"StringStruct('{key}', '{__version__}')" in resource
