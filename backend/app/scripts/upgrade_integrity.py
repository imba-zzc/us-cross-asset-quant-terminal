"""Plan or apply an additive SQLite upgrade. No provider calls, no legacy result conversion."""

import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from ..config import settings
from ..db.database import init_db, LEGACY_TABLES, METHODS


def migrate(path, apply=False):
    path = Path(path).resolve()
    result = dict(
        exists=path.is_file(),
        apply=apply,
        schema=0,
        methods=METHODS,
        legacy={},
        legacy_quality="unrecoverable_from_aggregates_refetch_source",
        option_rows_without_chain=None,
        missing_term_columns=[],
    )
    if path.is_file():
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source:
            if source.execute("pragma quick_check").fetchone() != ("ok",):
                raise RuntimeError("SQLite quick_check failed. Migration cancelled.")
            tables = {r[0] for r in source.execute("select name from sqlite_master where type='table'")}
            for table in LEGACY_TABLES:
                if table in tables:
                    result["legacy"][table] = source.execute(f"select count(*) from {table}").fetchone()[0]
            cols = {r[1] for r in source.execute("pragma table_info(option_skew_records)")}
            if cols:
                result["missing_term_columns"] = sorted({"term_method", "term_inputs_json"} - cols)
                query = "select count(*) from option_skew_records"
                if "chains_v2" in cols:
                    query += " where chains_v2 is null"
                result["option_rows_without_chain"] = source.execute(query).fetchone()[0]
            current = (
                "chains_v2" in cols
                and "research_inputs_v2" in tables
                and all(t + "_v2" in tables for t in LEGACY_TABLES)
            )
            result["schema"] = 2 if current else 1
            if apply and (not current or result["missing_term_columns"]):
                now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
                backup = path.with_name(f"{path.name}.{now}.bak")
                backup.touch(exist_ok=False)
                with closing(sqlite3.connect(backup)) as copy:
                    source.backup(copy)
                    if copy.execute("pragma integrity_check").fetchone() != ("ok",):
                        raise RuntimeError("Backup verification failed. Migration cancelled.")
                result["backup"] = str(backup)
    if apply:
        engine = create_engine("sqlite:///" + path.as_posix())
        try:
            init_db(engine)
        finally:
            engine.dispose()
        verified = migrate(path)
        result["schema"] = verified["schema"]
        result["missing_term_columns"] = verified["missing_term_columns"]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    url = make_url(settings.DATABASE_URL)
    if not args.db and (url.get_backend_name() != "sqlite" or url.database in (None, ":memory:")):
        parser.error("Specify a local SQLite file with --db")
    print(json.dumps(migrate(args.db or url.database, args.apply), indent=2))
