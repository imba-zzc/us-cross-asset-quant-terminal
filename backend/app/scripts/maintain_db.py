from __future__ import annotations
import argparse
import datetime
import json
import logging
from typing import Dict
from sqlalchemy import text
from sqlalchemy.orm import defer

from ..analytics.market_calendar import is_us_equity_trading_day
from ..config import settings
from ..db.database import SessionLocal, engine, init_db
from ..db.models import OptionSkewRecordDB
from ..db.repository import MOCK_PROVIDER_PREFIX
from ..db.score_projection import rescore_diagnostics

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("maintain_db")


def _has_nbbo_mid_violation(details_json: str | None) -> bool | None:
    if not details_json:
        return False
    try:
        payload = json.loads(details_json)
        for c in payload.get("source_contracts", []):
            bid = c.get("bid")
            ask = c.get("ask")
            mid = c.get("mid")
            if bid is None or ask is None or mid is None:
                continue
            if mid < bid - 1e-6 or mid > ask + 1e-6 or ask <= 0 or ask < bid:
                return True
    except (ValueError, TypeError, KeyError, AttributeError) as e:
        logger.warning("unreadable_quote_audit: %s", type(e).__name__)
        return None
    return False


def _audit_warnings(raw):
    try:
        warnings = json.loads(raw) if raw else []
        if not isinstance(warnings, list):
            raise ValueError("invalid_warnings")
        return warnings
    except (ValueError, TypeError) as e:
        logger.warning("unreadable_snapshot_warnings: %s", type(e).__name__)
        return ["unreadable_snapshot_warnings"]


def run_maintenance(dry_run: bool = False) -> Dict[str, int]:
    init_db()
    settings.load_configs()
    db = SessionLocal()
    stats = {
        "mock_deleted": 0,
        "holiday_deleted": 0,
        "unreadable_quote_audit": 0,
        "nbbo_corrupted_flagged": 0,
        "rescored_rows": 0,
    }
    try:
        # 1. Delete polluted MockProvider rows
        mock_q = db.query(OptionSkewRecordDB).filter(
            OptionSkewRecordDB.provider.startswith(MOCK_PROVIDER_PREFIX)
        )
        stats["mock_deleted"] = mock_q.count()
        if not dry_run and stats["mock_deleted"] > 0:
            mock_q.delete(synchronize_session=False)

        # 2. Delete US market holiday missing_underlying rows
        non_trading_dates = []
        distinct_dates = [
            r[0]
            for r in db.query(OptionSkewRecordDB.valuation_date)
            .filter(OptionSkewRecordDB.status == "missing_underlying")
            .distinct()
            .all()
        ]
        for d_str in distinct_dates:
            try:
                d = datetime.date.fromisoformat(d_str)
                if not is_us_equity_trading_day(d):
                    non_trading_dates.append(d_str)
            except ValueError:
                continue

        if non_trading_dates:
            hol_q = db.query(OptionSkewRecordDB).filter(
                OptionSkewRecordDB.valuation_date.in_(non_trading_dates),
                OptionSkewRecordDB.status == "missing_underlying",
            )
            stats["holiday_deleted"] = hol_q.count()
            if not dry_run and stats["holiday_deleted"] > 0:
                hol_q.delete(synchronize_session=False)

        if not dry_run:
            db.commit()

        # 3. Audit valid rows for historical bid=0 stale-close mid leakage (mid outside [bid, ask])
        valid_rows = (
            db.query(OptionSkewRecordDB)
            .options(defer(OptionSkewRecordDB.chains_v2))
            .filter(OptionSkewRecordDB.status == "valid")
            .all()
        )
        for row in valid_rows:
            checks = [_has_nbbo_mid_violation(raw) for raw in (
                row.put_contract_details_json, row.call_contract_details_json)]
            if None in checks:
                stats["unreadable_quote_audit"] += 1
            if True in checks:
                stats["nbbo_corrupted_flagged"] += 1
                logger.info(
                    "Flagging NBBO-violating historical row: %s %s (old skew=%s)",
                    row.symbol,
                    row.valuation_date,
                    row.raw_put_skew_vol_points,
                )
                if not dry_run:
                    row.status = "invalid_quote"
                    row.raw_put_skew = None
                    row.raw_put_skew_vol_points = None
                    row.skew_score = None
                    row.historical_percentile_1y = None
                    row.classification = "unavailable"
                    row.iv_rank = None
                    row.iv_classification = "unavailable"
                    warns = _audit_warnings(row.warnings)
                    if "audit_invalid_quote_mid_outside_nbbo" not in warns:
                        warns.append("audit_invalid_quote_mid_outside_nbbo")
                    row.warnings = json.dumps(warns)

        if not dry_run:
            db.commit()

        # Use the same point-in-time projection as normal reads and --rescore-only.
        stats["rescored_rows"] = rescore_diagnostics(db, dry_run=dry_run)

        if not dry_run:
            db.commit()
            # Ensure WAL mode and compact database cleanly
            with engine.connect() as conn:
                conn.execute(text("PRAGMA wal_checkpoint(TRUNCATE)"))
                conn.execute(text("VACUUM"))
                conn.commit()

        logger.info("DB Maintenance %s summary: %s", "(DRY RUN)" if dry_run else "", stats)
        return stats
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clean polluted rows and recompute empirical rolling 52W ranks.")
    parser.add_argument("--dry-run", action="store_true", help="Report actions without modifying SQLite")
    args = parser.parse_args()
    run_maintenance(dry_run=args.dry_run)
