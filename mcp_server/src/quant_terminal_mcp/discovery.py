"""Resolve exactly one loopback target per invocation. No probes or fallbacks."""

import json
import os
from pathlib import Path
import re
import stat
from typing import NamedTuple

from .errors import Fault, require


class Target(NamedTuple):
    port: int
    instance: str | None = None


def _record(raw: str) -> Target:
    path = Path(raw)
    require(
        path.is_absolute()
        and path.name == "quant-terminal-instance.json"
        and ".." not in path.parts
        and not raw.replace("\\", "/").startswith("//")
        and not any(ord(c) < 32 for c in raw),
        "INVALID_CONFIG",
    )
    if os.name == "nt":
        import ctypes

        require(
            re.fullmatch("[A-Za-z]:", path.drive)
            and ":" not in raw[2:]
            and ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == 3,
            "INVALID_CONFIG",
        )
    else:
        require("\\" not in raw and ":" not in raw, "INVALID_CONFIG")
    for component in [*reversed(path.parents), path]:
        info = component.lstat()
        require(
            not stat.S_ISLNK(info.st_mode)
            and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            "INVALID_CONFIG",
        )
    require(stat.S_ISREG(info.st_mode) and info.st_size <= 512, "INSTANCE_EXPIRED")
    with path.open("rb") as stream:
        current = os.fstat(stream.fileno())
        require(os.path.samestat(info, current), "INSTANCE_EXPIRED")
        contents = stream.read(513)
    require(len(contents) <= 512, "INSTANCE_EXPIRED")
    data = json.loads(contents, object_pairs_hook=_unique)
    require(
        isinstance(data, dict)
        and set(data) == {"version", "instance", "port"}
        and type(data["version"]) is int
        and data["version"] == 1
        and type(data["port"]) is int
        and 1 <= data["port"] <= 65535
        and isinstance(data["instance"], str)
        and re.fullmatch("[a-f0-9]{32}", data["instance"]),
        "INSTANCE_EXPIRED",
    )
    return Target(data["port"], data["instance"])


def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "INSTANCE_EXPIRED")
    return result


def discover() -> Target:
    raw, file = os.getenv("UQT_MCP_PORT"), os.getenv("UQT_MCP_DISCOVERY_FILE")
    if file is not None:
        require(raw is None, "INVALID_CONFIG")
        try:
            return _record(file)
        except (OSError, ValueError, RecursionError):
            raise Fault("INSTANCE_EXPIRED") from None
    if raw is None:
        return Target(8000)
    require(re.fullmatch("[0-9]{1,5}", raw) and 1 <= int(raw) <= 65535, "INVALID_CONFIG")
    return Target(int(raw))
