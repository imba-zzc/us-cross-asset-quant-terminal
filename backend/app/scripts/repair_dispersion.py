"""Clear legacy zero dispersion only on failed parity snapshots. Default is read-only."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3

from sqlalchemy.engine import make_url

from ..config import settings


def repair(path: Path, apply: bool = False) -> int:
    mode = "rw" if apply else "ro"
    where = " WHERE status = 'missing_carry' AND forward_dispersion = 0.0"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode, uri=True)) as db, db:
        if apply:
            return db.execute("UPDATE option_skew_records SET forward_dispersion = NULL" + where).rowcount
        return db.execute("SELECT count(*) FROM option_skew_records" + where).fetchone()[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    url = make_url(settings.DATABASE_URL)
    if not args.db and (url.get_backend_name() != "sqlite" or url.database in (None, ":memory:")):
        parser.error("Specify a local SQLite file with --db")
    print("Updated" if args.apply else "Would update", repair(args.db or Path(url.database), args.apply))
