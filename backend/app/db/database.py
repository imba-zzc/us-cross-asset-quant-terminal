from __future__ import annotations
import logging
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, declarative_base
from ..config import settings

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
        except Exception as e:
            logger.debug("SQLite PRAGMA setup skipped: %s", e)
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


def init_db(target_engine=None):
    bind_engine = target_engine or engine
    Base.metadata.create_all(bind=bind_engine)
    # Safe SQLite column migration for additive schema updates
    if str(bind_engine.url).startswith("sqlite"):
        try:
            with bind_engine.connect() as conn:
                res = conn.execute(text("PRAGMA table_info(option_skew_records)")).fetchall()
                existing_cols = {row[1] for row in res}
                new_cols = [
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
                ]
                for col_name, col_type in new_cols:
                    if col_name not in existing_cols:
                        conn.execute(text(f"ALTER TABLE option_skew_records ADD COLUMN {col_name} {col_type}"))

                cds_res = conn.execute(text("PRAGMA table_info(cds_spread_records)")).fetchall()
                existing_cds_cols = {row[1] for row in cds_res}
                new_cds_cols = [
                    ("spread_1y_bps", "FLOAT"),
                    ("spread_3y_bps", "FLOAT"),
                    ("spread_10y_bps", "FLOAT"),
                    ("slope_1s5s_bps", "FLOAT"),
                    ("slope_5s10s_bps", "FLOAT"),
                ]
                for col_name, col_type in new_cds_cols:
                    if col_name not in existing_cds_cols:
                        conn.execute(text(f"ALTER TABLE cds_spread_records ADD COLUMN {col_name} {col_type}"))
                conn.commit()
        except Exception as e:
            logger.warning("SQLite schema migration check failed: %s", e)
