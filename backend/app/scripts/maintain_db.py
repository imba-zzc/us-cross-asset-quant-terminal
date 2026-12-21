from __future__ import annotations
import argparse
import bisect
import datetime
import json
import logging
from collections import defaultdict
from typing import Dict, List, Tuple
from sqlalchemy import text

from ..analytics.market_calendar import is_us_equity_trading_day
from ..analytics.scoring import (
    calculate_iv_rank,
    classify_iv_rank,
    classify_skew_score,
)
from ..config import settings
from ..db.database import SessionLocal, engine, init_db
from ..db.models import OptionSkewRecordDB
from ..db.repository import MOCK_PROVIDER_PREFIX
from ..db.score_projection import EMPTY, score_book

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("maintain_db")


def _has_nbbo_mid_violation(details_json: str | None) -> bool:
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
    except Exception:
        return False
    return False


def run_maintenance(dry_run: bool = False) -> Dict[str, int]:
    init_db()
    settings.load_configs()
    db = SessionLocal()
    stats = {
        "mock_deleted": 0,
        "holiday_deleted": 0,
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
            .filter(OptionSkewRecordDB.status == "valid")
            .all()
        )
        for row in valid_rows:
            if _has_nbbo_mid_violation(row.put_contract_details_json) or _has_nbbo_mid_violation(
                row.call_contract_details_json
            ):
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
                    try:
                        warns = json.loads(row.warnings) if row.warnings else []
                    except Exception:
                        warns = []
                    if "audit_invalid_quote_mid_outside_nbbo" not in warns:
                        warns.append("audit_invalid_quote_mid_outside_nbbo")
                    row.warnings = json.dumps(warns)

        if not dry_run:
            db.commit()

        # 4. Fast in-memory rolling 52W rescore across all real valid rows
        all_real_valid = (
            db.query(OptionSkewRecordDB)
            .filter(
                OptionSkewRecordDB.status == "valid",
                ~OptionSkewRecordDB.provider.startswith(MOCK_PROVIDER_PREFIX),
            )
            .order_by(OptionSkewRecordDB.valuation_date.asc())
            .all()
        )

        # Index valid (date_ord, atm_iv, skew_vol) series per symbol for O(log N) trailing 365d window slicing
        iv_series: Dict[str, List[Tuple[int, float]]] = defaultdict(list)
        by_date: Dict[str, List[OptionSkewRecordDB]] = defaultdict(list)

        for row in all_real_valid:
            try:
                d_ord = datetime.date.fromisoformat(row.valuation_date).toordinal()
            except ValueError:
                continue
            by_date[row.valuation_date].append(row)
            if row.atm_iv is not None and 0.01 <= row.atm_iv <= 5.0:
                iv_series[row.symbol].append((d_ord, float(row.atm_iv)))
        iv_dates_idx = {sym: [p[0] for p in pts] for sym, pts in iv_series.items()}
        book = score_book(db)
        min_samples = settings.MIN_HISTORY_FOR_ROLLING_52W

        for d_str in sorted(by_date.keys()):
            d_ord = datetime.date.fromisoformat(d_str).toordinal()
            start_ord = d_ord - 365
            day_rows = by_date[d_str]

            for row in day_rows:
                sym = row.symbol
                used_rolling = False

                # Trailing 365d empirical IV window
                iv_lo_idx = bisect.bisect_left(iv_dates_idx.get(sym, []), start_ord)
                iv_hi_idx = bisect.bisect_right(iv_dates_idx.get(sym, []), d_ord)
                iv_win = [p[1] for p in iv_series.get(sym, [])[iv_lo_idx:iv_hi_idx]]

                if not dry_run:
                    pair = book.pairs.get((d_str, sym), EMPTY)
                    row.skew_52w_low, row.skew_52w_high = pair.low, pair.high
                    row.skew_score = book.score(d_str, sym)
                    row.historical_percentile_1y = pair.rank if pair.source == "db_rolling_52w" else None
                    row.classification = classify_skew_score(row.skew_score, book.policy.low, book.policy.high)

                # IV Rank
                if row.atm_iv is not None:
                    if len(iv_win) >= min_samples:
                        low_iv = min(min(iv_win), row.atm_iv)
                        high_iv = max(max(iv_win), row.atm_iv)
                        used_rolling = True
                    else:
                        r_info = settings.iv_ranges.get(sym, {})
                        low_iv = float(r_info.get("low", 0.0))
                        high_iv = float(r_info.get("high", 0.0))
                        if high_iv > low_iv > 0:
                            if row.atm_iv < low_iv:
                                low_iv = round(row.atm_iv * 0.95, 4)
                            if row.atm_iv > high_iv:
                                high_iv = round(row.atm_iv * 1.05, 4)
                        else:
                            low_iv, high_iv = 0.0, 0.0

                    if high_iv > low_iv > 0:
                        iv_r = calculate_iv_rank(row.atm_iv, low_iv, high_iv)
                        if not dry_run:
                            row.iv_52w_low = round(low_iv, 4)
                            row.iv_52w_high = round(high_iv, 4)
                            row.iv_rank = iv_r
                            row.iv_classification = classify_iv_rank(
                                iv_r, settings.IV_RANK_LOW_MAX, settings.IV_RANK_HIGH_MIN
                            )

                if not dry_run:
                    row.range_source = "db_rolling_52w" if used_rolling else "config_baseline"
                stats["rescored_rows"] += 1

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
