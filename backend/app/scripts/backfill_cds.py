from __future__ import annotations
import argparse
import logging

from ..db.database import SessionLocal, init_db
from ..services.cds_service import cds_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("backfill_cds")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Backfill Big Tech & Neocloud 5Y CDS spreads from official DTCC SEC SBSDR & CFTC trade tapes."
    )
    parser.add_argument(
        "--days",
        type=int,
        default=365,
        help="Calendar lookback days to fetch from DTCC PPD archives (default: 365)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force full recomputation of all cached dates instead of incremental sync",
    )
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        logger.info("Starting DTCC CDS backfill for last %d calendar days (force=%s)...", args.days, args.force)
        obs = cds_service.run_refresh_sync(db, lookback_days=args.days, force_recompute=args.force)
        logger.info("Backfill finished: %d daily CDS observations persisted.", len(obs))
        dash = cds_service.get_dashboard(db, lookback_days=args.days)
        logger.info(
            "As-of date: %s | Big Tech median: %s bps | Neocloud peak: %s (%s bps) | Total prints: %d",
            dash.as_of_date,
            dash.summary.big_tech_median_bps,
            dash.summary.neocloud_leader_symbol,
            dash.summary.neocloud_leader_bps,
            dash.summary.total_trade_prints,
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
