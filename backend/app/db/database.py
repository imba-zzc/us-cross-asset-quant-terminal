from __future__ import annotations
import logging
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, declarative_base
from ..config import VALUATION_METHOD_VERSION, settings
import sqlite3
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

is_sqlite = settings.DATABASE_URL.startswith("sqlite")

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 15} if is_sqlite else {},
    echo=False,
)

if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA busy_timeout=15000")
            cursor.execute("PRAGMA foreign_keys=ON")
        except sqlite3.Error as e:
            logger.debug("SQLite PRAGMA setup skipped: %s", type(e).__name__)
        finally:
            cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


LEGACY_TABLES = ("cds_spread_records", "index_valuation_series", "index_constituent_snapshots")
METHODS = dict(cds="cds-v2", valuation=VALUATION_METHOD_VERSION, portfolio="surface-v2", breadth="historical_midrank_v2")


def integrity_status(db):
    from sqlalchemy import inspect
    names = set(inspect(db.connection()).get_table_names())
    legacy = {t: db.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in LEGACY_TABLES if t in names}
    missing = db.execute(text("SELECT count(*) FROM option_skew_records WHERE status='valid' "
                              "AND provider NOT LIKE 'MockProvider%' AND chains_v2 IS NULL")).scalar()
    return dict(methods=METHODS, legacy_excluded=legacy, option_rows_without_chain=missing,
                legacy_quality="unrecoverable_from_aggregates_refetch_source" if any(legacy.values()) else None)


def init_db(target_engine=None):
    from . import models  # noqa: F401 - Register all mappings for the standalone upgrade command.
    bind_engine = target_engine or engine
    Base.metadata.create_all(bind=bind_engine)
    # Safe SQLite column migration for additive schema updates
    if str(bind_engine.url).startswith("sqlite"):
        try:
            with bind_engine.connect() as conn:
                res = conn.execute(text("PRAGMA table_info(option_skew_records)")).fetchall()
                existing_cols = {row[1] for row in res}
                new_cols = [
                    ("term_method", "VARCHAR(40) NOT NULL DEFAULT 'single_expiry'"),
                    ("term_inputs_json", "TEXT"),
                    ("iv_rank", "FLOAT"),
                    ("iv_classification", "VARCHAR(16) DEFAULT 'unavailable'"),
                    ("iv_52w_low", "FLOAT"),
                    ("iv_52w_high", "FLOAT"),
                    ("skew_52w_low", "FLOAT"),
                    ("skew_52w_high", "FLOAT"),
                    ("iv_90d", "FLOAT"),
                    ("term_slope_30_90", "FLOAT"),
                    ("term_expiration", "VARCHAR(10)"),
                    ("term_dte", "INTEGER"),
                    ("range_source", "VARCHAR(32)"),
                    ("butterfly_25d_vol_points", "FLOAT"),
                    ("normalized_skew", "FLOAT"),
                    ("put_volume", "INTEGER"),
                    ("call_volume", "INTEGER"),
                    ("put_call_volume_ratio", "FLOAT"),
                    ("smile_points_json", "TEXT"),
                    ("chains_v2", "BLOB"),
                ]
                for col_name, col_type in new_cols:
                    if col_name not in existing_cols:
                        conn.execute(text(f"ALTER TABLE option_skew_records ADD COLUMN {col_name} {col_type}"))

                conn.commit()
        except SQLAlchemyError as e:
            logger.warning("SQLite schema migration failed: %s", type(e).__name__)
            raise
