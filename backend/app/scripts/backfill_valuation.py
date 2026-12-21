"""
CLI helper to sync authoritative real-data NDX / SPX / DJI historical valuation trends
(PE, PS, PB, PCF, P/FCF, FCF Yield, Aggregate FCF) from U.S. SEC EDGAR XBRL, official
State Street SPDR / BlackRock iShares holdings, and historical market prices into SQLite.

Usage:
    python -m app.scripts.backfill_valuation --years 10
    python -m app.scripts.backfill_valuation --years 10 --force-sec --force-holdings
"""
from __future__ import annotations
import argparse
import logging
import sys
import time
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.db.database import SessionLocal, init_db
from app.services.valuation_service import valuation_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("backfill_valuation")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync real NDX/SPX/DJI historical valuations into SQLite.")
    parser.add_argument("--years", type=int, default=10, help="History window in years (default: 10)")
    parser.add_argument("--force-sec", action="store_true", help="Bypass 7-day SEC EDGAR cache")
    parser.add_argument("--force-holdings", action="store_true", help="Bypass 24h ETF holdings cache")
    parser.add_argument("--no-force-prices", action="store_true", help="Reuse fresh price cache instead of forcing price update")
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    t0 = time.time()
    try:
        logger.info(
            "Starting live SEC EDGAR + Official ETF Holdings + Market Price valuation sync (%dY, force_sec=%s)...",
            args.years,
            args.force_sec,
        )
        res = valuation_service.sync_now(
            db,
            force_sec=args.force_sec,
            force_prices=not args.no_force_prices,
            force_holdings=args.force_holdings,
            years=args.years,
        )
        elapsed = time.time() - t0
        logger.info(
            "Sync completed in %.1fs: %d weekly series points & %d constituent snapshots persisted.",
            elapsed,
            res["series_points_saved"],
            res["constituents_saved"],
        )
        if res["warnings"]:
            logger.warning("Warnings (%d): %s", len(res["warnings"]), res["warnings"])

        dash = valuation_service.get_dashboard(db, years=5, basis="ex_financials")
        logger.info("Dashboard summary (as_of=%s, basis=ex_financials, 5Y window):", dash.as_of_date)
        for card in dash.indices:
            logger.info(
                "  %-3s | Px=%-8s | Cov=%d/%d | PE=%-6s | PS=%-5s | PB=%-5s | PCF=%-6s | P/FCF=%-6s | FCFY=%-5s%% | FCF=$%sB",
                card.index_id,
                f"{card.index_price:.1f}" if card.index_price else "N/A",
                card.covered_pe,
                card.constituent_count,
                f"{card.pe.latest:.2f}" if card.pe.latest is not None else "N/A",
                f"{card.ps.latest:.2f}" if card.ps.latest is not None else "N/A",
                f"{card.pb.latest:.2f}" if card.pb.latest is not None else "N/A",
                f"{card.pcf.latest:.2f}" if card.pcf.latest is not None else "N/A",
                f"{card.p_fcf.latest:.2f}" if card.p_fcf.latest is not None else "N/A",
                f"{card.fcf_yield_pct.latest:.2f}" if card.fcf_yield_pct.latest is not None else "N/A",
                f"{card.ttm_fcf_b:.1f}" if card.ttm_fcf_b is not None else "N/A",
            )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
