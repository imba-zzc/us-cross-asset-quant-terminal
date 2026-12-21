from __future__ import annotations
import argparse
import logging
import sys

from ..db.database import SessionLocal, init_db
from ..services.positioning_service import positioning_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("backfill_positioning")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Sync 100% real U.S. CFTC Official COT (TFF Leveraged Funds & Disaggregated Managed Money), Yahoo Live/Daily Futures CTA positioning, and Simplify CTA official book into SQLite."
    )
    parser.add_argument("--years", type=int, default=5, help="Years of historical CFTC & futures bars to sync (default: 5)")
    parser.add_argument("--force", action="store_true", help="Bypass local disk cache and re-download fresh data")
    parser.add_argument("--cta-only", action="store_true", help="Refresh live futures CTA signals only")
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        logger.info("Starting positioning sync (years=%d, force=%s, cta_only=%s)...", args.years, args.force, args.cta_only)
        res = positioning_service.sync_positioning_data(
            db=db,
            years=args.years,
            force_refresh=args.force,
            cta_only=args.cta_only,
            update_state=False,
        )
        logger.info("%s", res["summary_en"])
        if res["warnings"]:
            for w in res["warnings"]:
                logger.warning("Warning: %s", w)
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
