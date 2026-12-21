"""
CLI helper to sync authoritative real-data US Market Liquidity series into SQLite.
Usage:
    python -m app.scripts.backfill_liquidity --days 1825 --force
"""
from __future__ import annotations
import argparse
import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.db.database import SessionLocal, init_db
from app.services.liquidity_service import liquidity_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("backfill_liquidity")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync real macro market liquidity series into SQLite.")
    parser.add_argument("--days", type=int, default=1825, help="Lookback calendar days (default: 1825 = 5Y)")
    parser.add_argument("--force", action="store_true", help="Bypass local disk cache TTL")
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        logger.info("Starting live real-data market liquidity sync (%d days, force=%s)...", args.days, args.force)
        res = liquidity_service.sync_now(db, lookback_days=args.days, force_refresh=args.force)
        logger.info("Saved %d observations to macro_liquidity_records.", res["observations_saved"])
        if res["warnings"]:
            logger.warning("Source warnings (%d):", len(res["warnings"]))
            for w in res["warnings"]:
                logger.warning("  - %s", w)

        dash = liquidity_service.get_dashboard(db, lookback_days=365)
        logger.info(
            "Dashboard ready: as_of=%s | composite_stress=%s (%s) | core=%d/%d | total=%d/%d",
            dash.as_of_date,
            dash.diagnosis.composite_stress_score,
            dash.diagnosis.regime_label_zh,
            dash.diagnosis.core_available_count,
            dash.diagnosis.core_total_count,
            dash.diagnosis.total_available_count,
            dash.diagnosis.total_indicator_count,
        )
        for ind in dash.indicators:
            tag = "CORE" if ind.is_core else "EXT "
            logger.info(
                "  [%s] %-22s | %-12s | %-10s | %-8s | %s",
                tag,
                ind.id,
                ind.display_value,
                ind.latest_date or "N/A",
                ind.status,
                ind.reading_headline_zh,
            )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
