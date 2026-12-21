from __future__ import annotations
import argparse
import datetime
import json
import logging
import sys
from typing import List, Optional
from sqlalchemy.orm import Session

from ..analytics.market_calendar import is_us_equity_trading_day, previous_us_trading_day
from ..config import settings, DATA_DIR
from ..db.database import SessionLocal, init_db
from ..db.models import OptionSkewRecordDB
from ..db.repository import get_available_dates, get_records_for_date, upsert_records
from ..providers.factory import get_market_data_provider
from ..services.refresh_service import apply_universe_scoring, refresh_service
from ..models.market_data import InterestRateObservation

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("backfill")

PROGRESS_FILE = DATA_DIR / "backfill_progress.json"


def update_progress(data: dict):
    try:
        data["last_updated_at"] = datetime.datetime.now().isoformat()
        with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.debug("Failed to write progress file: %s", e)


def backfill_single_symbol(
    db: Session,
    provider,
    symbol: str,
    start_date_str: str,
    end_date_str: str,
    sym_idx: int = 1,
    total_syms: int = 1,
    progress_state: Optional[dict] = None,
    fetch_term_structure: Optional[bool] = None,
) -> int:
    start_date = datetime.datetime.strptime(start_date_str, "%Y-%m-%d").date()
    end_date = datetime.datetime.strptime(end_date_str, "%Y-%m-%d").date()

    if start_date > end_date:
        logger.error("[%s] Start date %s is after end date %s", symbol, start_date, end_date)
        return 0

    from ..services.option_repair import needs_surface, patch_surface, apply_patch
    include_term = settings.ENABLE_TERM_STRUCTURE if fetch_term_structure is None else fetch_term_structure
    loaded = list(
        r for r in db.query(OptionSkewRecordDB)
        .filter(
            OptionSkewRecordDB.symbol == symbol,
            OptionSkewRecordDB.valuation_date >= start_date_str,
            OptionSkewRecordDB.valuation_date <= end_date_str,
            ~OptionSkewRecordDB.provider.startswith("MockProvider"),
        )
        .all()
    )

    existing_dates = {r.valuation_date for r in loaded}
    if not provider.get_provider_metadata().name.startswith("MockProvider"):
        db.expunge_all()
        db.rollback()
        for row in loaded:
            if needs_surface(row, include_term):
                patch = patch_surface(row, provider, include_term)
                apply_patch(db, row, patch)
                db.commit()
    current = start_date
    date_list = []
    while current <= end_date:
        if is_us_equity_trading_day(current):
            d_str = current.strftime("%Y-%m-%d")
            if d_str not in existing_dates:
                date_list.append(d_str)
        current += datetime.timedelta(days=1)

    logger.info(
        "[%d/%d] [%s] Found %d existing dates. Remaining US trading days to backfill: %d",
        sym_idx, total_syms, symbol, len(existing_dates), len(date_list)
    )

    if not date_list:
        logger.info("[%d/%d] [%s] All dates already up to date.", sym_idx, total_syms, symbol)
        return 0

    if hasattr(provider, "preload_underlying_history"):
        logger.info(
            "[%d/%d] [%s] Preloading stock history from %s to %s...",
            sym_idx, total_syms, symbol, start_date_str, end_date_str
        )
        provider.preload_underlying_history(symbol, start_date_str, end_date_str)

    processed = 0
    success = 0
    is_mock = provider.get_provider_metadata().name.startswith("MockProvider")

    for d_str in date_list:
        processed += 1
        logger.info(
            "[%d/%d %s] [%d/%d date %s] Processing...",
            sym_idx, total_syms, symbol, processed, len(date_list), d_str
        )
        try:
            rate_obs = provider.get_risk_free_rate(d_str)
            if not rate_obs:
                if settings.RATE_FALLBACK_ENABLED:
                    rate_obs = InterestRateObservation(
                        valuation_date=d_str,
                        rate=settings.RATE_FALLBACK_VALUE,
                        source="FALLBACK_RATE",
                    )
                else:
                    rate_obs = InterestRateObservation(
                        valuation_date=d_str,
                        rate=0.0,
                        source="MISSING_RATE",
                    )

            rec = refresh_service.process_symbol(
                provider,
                symbol,
                d_str,
                rate_obs,
                fetch_term_structure=fetch_term_structure,
            )

            # Use shared rolling 52W / baseline scoring engine
            apply_universe_scoring(db, [rec], valuation_date=d_str, is_mock=is_mock, merge_existing_for_cross_sectional=True)

            is_transient = rec.status in ("missing_underlying", "no_option_data") and any(
                term in w.lower()
                for w in rec.warnings
                for term in [
                    "unauthenticated", "invalid session", "statuscode",
                    "timed out", "connection reset", "stream removed",
                ]
            )
            if is_transient:
                logger.warning("Transient error on %s %s (%s). Skipping DB save to allow resume.", symbol, d_str, rec.warnings)
                continue

            if not is_mock:
                upsert_records(db, [rec])

            if rec.status == "valid":
                success += 1
                logger.info(
                    "-> SUCCESS: %s %s Skew = %.1f vol, ATM IV = %.1f%% (%s)",
                    symbol, d_str, rec.raw_put_skew_vol_points or 0.0,
                    (rec.atm_iv or 0.0) * 100, rec.range_source or "n/a"
                )
            else:
                logger.warning("-> UNAVAILABLE: %s %s Status = %s (%s)", symbol, d_str, rec.status, ", ".join(rec.warnings))

        except Exception as e:
            logger.error("Failed date %s for %s: %s", d_str, symbol, e)

        if progress_state is not None:
            progress_state["current_symbol"] = symbol
            progress_state["symbol_index"] = sym_idx
            progress_state["symbol_dates_processed"] = processed
            progress_state["symbol_dates_total"] = len(date_list)
            progress_state["symbol_dates_success"] = success
            if processed % 5 == 0 or processed == len(date_list):
                update_progress(progress_state)

    logger.info("[%d/%d] Completed %s: %d/%d dates successful.", sym_idx, total_syms, symbol, success, len(date_list))
    return success


def rescore_existing_dates(db: Session, start_date_str: Optional[str] = None, end_date_str: Optional[str] = None) -> int:
    """Offline recomputation of rolling 52W Skew Rank and IV Rank across persisted DB dates."""
    dates = sorted(get_available_dates(db, exclude_mock=True, valid_only=True))
    if start_date_str:
        dates = [d for d in dates if d >= start_date_str]
    if end_date_str:
        dates = [d for d in dates if d <= end_date_str]

    updated_total = 0
    for idx, d_str in enumerate(dates, 1):
        recs = get_records_for_date(db, d_str, exclude_mock=True)
        if not recs:
            continue
        apply_universe_scoring(db, recs, valuation_date=d_str, is_mock=False)
        upsert_records(db, recs)
        updated_total += len(recs)
        if idx % 25 == 0 or idx == len(dates):
            logger.info("Rescored %d/%d dates (%d total rows updated)...", idx, len(dates), updated_total)
    return updated_total


def run_backfill(
    symbols: List[str],
    start_date_str: str,
    end_date_str: str,
    force_mock: bool = False,
    fetch_term_structure: Optional[bool] = None,
):
    init_db()
    db: Session = SessionLocal()
    settings.load_configs()
    provider = get_market_data_provider(force_mock=force_mock)

    total_symbols = len(symbols)
    logger.info(
        "Starting backfill for %d symbols: %s",
        total_symbols,
        ", ".join(symbols[:10]) + ("..." if total_symbols > 10 else ""),
    )
    logger.info("Target date range: %s to %s (skipping weekends & NYSE holidays)", start_date_str, end_date_str)

    progress_state = {
        "status": "running",
        "start_date": start_date_str,
        "end_date": end_date_str,
        "total_symbols": total_symbols,
        "completed_symbols": 0,
        "current_symbol": None,
        "symbol_index": 0,
        "symbol_dates_processed": 0,
        "symbol_dates_total": 0,
        "symbol_dates_success": 0,
    }
    update_progress(progress_state)

    completed_count = 0
    try:
        for idx, sym in enumerate(symbols, 1):
            progress_state["symbol_index"] = idx
            progress_state["current_symbol"] = sym
            update_progress(progress_state)

            backfill_single_symbol(
                db=db,
                provider=provider,
                symbol=sym.upper(),
                start_date_str=start_date_str,
                end_date_str=end_date_str,
                sym_idx=idx,
                total_syms=total_symbols,
                progress_state=progress_state,
                fetch_term_structure=fetch_term_structure,
            )
            completed_count += 1
            progress_state["completed_symbols"] = completed_count
            update_progress(progress_state)

        progress_state["status"] = "completed"
        update_progress(progress_state)
        logger.info("All backfills finished successfully! (%d/%d symbols)", completed_count, total_symbols)

    except KeyboardInterrupt:
        logger.warning("Backfill interrupted by user. Progress saved in database.")
        progress_state["status"] = "interrupted"
        update_progress(progress_state)
    except Exception as e:
        logger.error("Backfill encountered unexpected fatal error: %s", e)
        progress_state["status"] = "error"
        progress_state["error"] = str(e)
        update_progress(progress_state)
    finally:
        db.close()


if __name__ == "__main__":
    default_end = previous_us_trading_day()
    default_start = default_end - datetime.timedelta(days=365)

    parser = argparse.ArgumentParser(description="Backfill historical skew observations.")
    parser.add_argument("--symbol", help="Single ticker symbol (e.g. NVDA)")
    parser.add_argument("--symbols", help="Comma-separated ticker symbols (e.g. SPY,QQQ,NVDA)")
    parser.add_argument("--all", action="store_true", help="Backfill all universe tickers from tickers.json")
    parser.add_argument("--start", default=default_start.isoformat(), help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", default=default_end.isoformat(), help="End date (YYYY-MM-DD)")
    parser.add_argument("--mock", action="store_true", help="Force mock data provider (does not overwrite real DB)")
    parser.add_argument("--term-structure", action=argparse.BooleanOptionalAction, default=None, help="Also fetch 90D ATM IV term structure")
    parser.add_argument("--rescore-only", action="store_true", help="Offline recompute of rolling 52W ranks in DB")

    args = parser.parse_args()
    settings.load_configs()

    if args.rescore_only:
        init_db()
        db = SessionLocal()
        try:
            count = rescore_existing_dates(db, start_date_str=args.start, end_date_str=args.end)
            logger.info("Rescore complete: %d records updated.", count)
        finally:
            db.close()
        sys.exit(0)

    target_symbols = []
    if args.all:
        target_symbols = settings.tickers
    elif args.symbols:
        target_symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    elif args.symbol:
        target_symbols = [args.symbol.strip().upper()]
    else:
        target_symbols = settings.tickers

    if not target_symbols:
        logger.error("No symbols specified to backfill.")
        sys.exit(1)

    run_backfill(
        symbols=target_symbols,
        start_date_str=args.start,
        end_date_str=args.end,
        force_mock=args.mock,
        fetch_term_structure=args.term_structure,
    )
