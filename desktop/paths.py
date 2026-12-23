"""No app imports here. The desktop lock must precede settings and database imports."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

NAME = "USQuantTerminal"


@dataclass(frozen=True)
class MacPaths:
    root: Path
    logs: Path
    cache: Path

    @classmethod
    def resolve(cls, home: Path, override: str = ""):
        if override.strip():
            root = Path(override.strip()).expanduser().resolve()
            return cls(root, root / "logs", root / "cache")
        library = home / "Library"
        return cls(library / "Application Support" / NAME, library / "Logs" / NAME, library / "Caches" / NAME)

    @property
    def run(self):
        return self.root / "run"

    def prepare(self):
        for path in (self.root, self.run, self.logs, self.cache, self.root / "data", self.root / "config"):
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not path.is_dir() or not os.access(path, os.W_OK | os.X_OK):
                raise PermissionError(path.name)
        os.environ.update(APP_ROOT_DIR=str(self.root), UQT_MAC_DESKTOP="1", UQT_CACHE_DIR=str(self.cache))

    def check_settings(self):
        # Never replace damaged user files with the in-memory fallback.
        for name, kind in (("tickers", list), ("ticker_metadata", dict), ("thresholds", dict)):
            path = self.root / "config" / f"{name}.local.json"
            if path.exists():
                value = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(value, kind) or not all(isinstance(item, str) for item in value):
                    raise ValueError(path.name)
                if kind is dict and not all(isinstance(v, dict) for v in value.values()):
                    raise ValueError(path.name)


def acquire_lock(directory: Path, activate=None):
    import fcntl

    lock = (directory / "desktop.lock").open("a+", encoding="ascii")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        with lock:
            lock.seek(0)
            owner = lock.read(16).strip()
            if activate and owner.isdecimal():
                activate(int(owner))
        return None
    lock.seek(0)
    lock.truncate()
    lock.write(str(os.getpid()))
    lock.flush()
    return lock
