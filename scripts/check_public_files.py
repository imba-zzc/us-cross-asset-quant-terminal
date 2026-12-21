"""Check staged Git blobs without echoing matched secrets. Run before committing."""
from pathlib import PurePosixPath
import json
import re
import subprocess
import sys


def git(*args):
    return subprocess.check_output(["git", *args])


def problems(path, content):
    name = path.name.lower()
    if (name.startswith(".env") and name != ".env.example") or name.endswith(
        (".local.json", ".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".log",
         ".key", ".p12", ".pfx", ".pem", ".exe", ".lnk", ".tsbuildinfo", ".pyc")
    ) or set(path.parts) & {"data", "logs", "build", "dist", "node_modules", ".next", "__pycache__"}:
        yield "local state or build output"
    if name == ".env.example":
        for line in content.splitlines():
            key, _, value = line.partition(b"=")
            if key.strip().endswith((b"_KEY", b"_PASSWORD", b"_EMAIL", b"_WEBHOOK_URL", b"_TOKEN")) and value.strip():
                yield "nonempty private setting"
    if path.as_posix() == "config/thresholds.json":
        if json.loads(content).get("notifications", {}).get("webhook_url"):
            yield "notification URL in public defaults"
    if re.search(rb"(?i)([a-z]:[\\/]+users[\\/]+|/(home|users)/)[\w.-]+", content):
        yield "absolute home directory"
    if re.search(rb"gh[pousr]_[A-Za-z0-9]{32,}|github_pat_\w{40,}|sk-[\w-]{32,}|-----BEGIN [A-Z ]*PRIVATE KEY-----", content):
        yield "possible credential"
    if re.search(rb"https://(?:hooks\.slack\.com/services/|discord(?:app)?\.com/api/webhooks/)\w+/", content):
        yield "webhook endpoint"


def main():
    failures = 0
    entries = git("ls-files", "--stage", "-z").split(b"\0")
    for entry in filter(None, entries):
        metadata, raw = entry.split(b"\t", 1)
        mode, blob, _ = metadata.split()
        path = PurePosixPath(raw.decode("utf-8"))
        if mode not in (b"100644", b"100755"):
            print(f"Review non-regular entry: {path}")
            failures += 1
            continue
        for reason in problems(path, git("cat-file", "blob", blob.decode())):
            print(f"{path}: {reason}")
            failures += 1
    if failures:
        sys.exit("Review the staged files before sharing.")
    print(f"Checked {len(entries) - 1} staged files.")


if __name__ == "__main__":
    main()
