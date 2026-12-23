"""Atomic, private JSON overrides. Callers supply fixed paths, never request paths."""

import json
import os
import tempfile
from pathlib import Path


def replace_json(path: Path, value) -> None:
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as f:
            temp = Path(f.name)
            json.dump(value, f, ensure_ascii=False, indent=2)
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
