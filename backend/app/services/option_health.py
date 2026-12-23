"""Snapshot and history coverage for the configured, non-demo universe."""
from collections import Counter
from functools import lru_cache
from datetime import date, timedelta
import json
import time

from sqlalchemy import func
from ..analytics.market_calendar import previous_us_trading_day, is_us_equity_trading_day
from ..analytics.quality import lag_day, sessions, valid_term, smile_source, parse_smile, positive, source_check
from ..config import settings, DATA_DIR
from ..db.models import OptionSkewRecordDB as Row
from ..db.score_projection import MOCK_PROVIDER_PREFIX


def pct(num, denom):
    return round(100 * num / denom, 2) if denom else None


def repair_status():
    try:
        status = json.loads((DATA_DIR / "option_repair.json").read_text(encoding="utf-8"))
        if status["status"] in ("running", "stopping", "verifying") and time.time() - status["updated_at"] > 120:
            status["status"] = "interrupted"
        return {k: status[k] for k in ("status", "updated_at", "windows", "completed", "errors", "counts")}
    except (KeyError, ValueError, TypeError, OSError):
        return None


@lru_cache(maxsize=32768)
def _smile_quality(raw, min_strikes):
    # Cache the classification only. New quotes or a policy change invalidate the key.
    return smile_source(parse_smile(raw))


def get_option_health(db, as_of=None, *, include_repair=True):
    tickers = list(dict.fromkeys(settings.tickers))
    query = db.query(Row.symbol, Row.valuation_date, Row.status, Row.atm_iv, Row.iv_90d, Row.term_slope_30_90,
                     Row.term_method, Row.term_inputs_json, Row.dte, Row.risk_free_rate, Row.implied_forward, Row.implied_carry, Row.put_contract_details_json, Row.call_contract_details_json,
                     Row.term_expiration, Row.term_dte, Row.smile_points_json, Row.put_volume, Row.call_volume,
                     Row.underlying_price, Row.raw_put_skew_vol_points, Row.put_25d_iv, Row.call_25d_iv).filter(
        ~Row.provider.startswith(MOCK_PROVIDER_PREFIX), Row.symbol.in_(tickers))
    if as_of:
        query = query.filter(Row.valuation_date <= as_of)
    latest = as_of or query.with_entities(func.max(Row.valuation_date)).scalar()
    expected = previous_us_trading_day().isoformat()
    recent = set(sessions(lag_day(latest, settings.COVERAGE_RECENT_SESSIONS - 1), latest)) if latest else set()
    start = (date.fromisoformat(latest) - timedelta(days=365)).isoformat() if latest else None
    by_symbol = {s: dict(symbol=s, sector=settings.ticker_metadata.get(s, {}).get("sector", "other"),
                         total_rows=0, valid_rows=0, recent_30d_valid=0, recent_30d_total=0,
                         term_90d_rows=0, full_smile_rows=0, volume_rows=0, rolling_samples=0,
                         latest_date=None, latest_status="missing", range_source=None, anomalies=0)
                 for s in tickers}
    counts, issues, failures = Counter(), Counter(), Counter()
    quote_mismatches = []
    dates, valid_days, term_days, smile_days = set(), set(), set(), set()
    symbols_today = set()
    for r in query:
        e = by_symbol[r.symbol]
        d = r.valuation_date
        if not is_us_equity_trading_day(date.fromisoformat(d)):
            issues["non_session"] += 1
            e["anomalies"] += 1
            continue
        dates.add(d)
        e["total_rows"] += 1
        e["recent_30d_total"] += int(d in recent)
        e["latest_date"] = max(d, e["latest_date"] or d)
        if d == latest:
            symbols_today.add(r.symbol)
            e["latest_status"] = r.status
            if r.status != "valid":
                failures[r.status] += 1
        if r.status != "valid":
            continue
        valid_days.add(d)
        e["valid_rows"] += 1
        e["recent_30d_valid"] += int(d in recent)
        if d >= start and r.raw_put_skew_vol_points is not None and abs(r.raw_put_skew_vol_points) <= settings.SKEW_HISTORY_LIMIT_VOL:
            e["rolling_samples"] += 1
        is_term = valid_term(r)
        quality = _smile_quality(r.smile_points_json, settings.COVERAGE_MIN_SMILE_STRIKES)
        full = quality == "full_chain_smile"
        if full:
            smile_days.add(d)
            e["full_smile_rows"] += 1
        if is_term:
            term_days.add(d)
            e["term_90d_rows"] += 1
        e["volume_rows"] += int(r.put_volume is not None and r.call_volume is not None)
        reasons = []
        reason, mismatched = source_check(r)
        if reason:
            reasons.append(reason)
        if mismatched:
            quote_mismatches.append(dict(symbol=r.symbol, date=d, contracts=mismatched))
        if not positive(r.underlying_price) or not positive(r.atm_iv):
            reasons.append("invalid_inputs")
        if r.smile_points_json and quality is None:
            reasons.append("unaudited_smile")
        if not is_term and any(x is not None for x in (r.iv_90d, r.term_slope_30_90, r.term_expiration, r.term_dte)):
            reasons.append("inconsistent_term")
        if (r.raw_put_skew_vol_points is None or not positive(r.put_25d_iv) or not positive(r.call_25d_iv)
                or abs(100 * (r.put_25d_iv - r.call_25d_iv) - r.raw_put_skew_vol_points) > .0051):
            reasons.append("inconsistent_skew")
        issues.update(reasons)
        e["anomalies"] += int(bool(reasons))
        counts["anomalous_rows"] += int(bool(reasons))
        counts["valid"] += 1
        counts["term"] += int(is_term)
        counts["smile"] += int(full)
        if d == latest:
            counts["latest_valid"] += 1
            counts["latest_term"] += int(is_term)
            counts["latest_smile"] += int(full)
            counts["latest_anomalies"] += int(bool(reasons))

    for sym, e in by_symbol.items():
        ready = e["rolling_samples"] >= settings.MIN_HISTORY_FOR_ROLLING_52W
        src = "db_rolling_52w" if ready else "config_baseline" if sym in settings.skew_ranges else None
        e.update(rolling_52w_ready=ready, range_source=src, min_history_target=settings.MIN_HISTORY_FOR_ROLLING_52W,
                 valid_rate_30d_pct=pct(e["recent_30d_valid"], len(recent)),
                 term_90d_coverage_pct=pct(e["term_90d_rows"], e["valid_rows"]),
                 smile_coverage_pct=pct(e["full_smile_rows"], e["valid_rows"]))
        counts[src] += 1
    missing = sorted(set(tickers) - symbols_today)
    gaps = sorted(set(sessions(min(dates), latest)) - dates) if dates else []
    lag = len(list(sessions(latest, expected))) - 1 if latest and latest <= expected else None
    stats = dict(
        universe_size=len(tickers), total_rows=sum(x["total_rows"] for x in by_symbol.values()),
        trading_days=len(valid_days), earliest_date=min(dates, default=None), latest_date=latest,
        expected_date=expected, lag_sessions=lag, missing_sessions=gaps,
        valid_rows=counts["valid"], term_90d_rows=counts["term"], full_smile_rows=counts["smile"],
        term_days=len(term_days), smile_days=len(smile_days),
        term_90d_coverage_pct=pct(counts["term"], counts["valid"]),
        smile_coverage_pct=pct(counts["smile"], counts["valid"]),
        latest_valid=counts["latest_valid"], latest_received=len(symbols_today),
        latest_term=counts["latest_term"], latest_smile=counts["latest_smile"],
        latest_valid_pct=pct(counts["latest_valid"], len(tickers)) if latest else None,
        latest_missing=missing, latest_failures=dict(failures), latest_anomalies=counts["latest_anomalies"],
        anomalies=dict(issues), anomalous_rows=counts["anomalous_rows"],
        quote_mismatches=quote_mismatches, reprice_tolerance_usd=settings.QUOTE_REPRICE_TOLERANCE_USD,
        recent_sessions=len(recent), rolling_52w_ready_count=counts["db_rolling_52w"],
        baseline_fallback_count=counts["config_baseline"], min_history_threshold=settings.MIN_HISTORY_FOR_ROLLING_52W,
        repair=repair_status() if include_repair and (not as_of or latest == expected) else None)
    return stats, sorted(by_symbol.values(), key=lambda e: (e["recent_30d_valid"], e["valid_rows"], e["symbol"]))
