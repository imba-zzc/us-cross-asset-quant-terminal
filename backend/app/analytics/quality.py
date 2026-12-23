"""Validation shared by snapshot reads, coverage counters and EOD repairs."""
from __future__ import annotations

import json
import math
from datetime import date, timedelta
from functools import lru_cache

from ..config import settings
from ..models.dashboard import SmilePoint
from .market_calendar import is_us_equity_trading_day, previous_us_trading_day


def positive(value):
    return value is not None and math.isfinite(value) and value > 0


def finite_or_none(value):
    """Nonfinite SQLite inputs cannot be serialized as numbers. Preserve zero."""
    return value if value is not None and math.isfinite(value) else None


def rate_available(row):
    return (row is not None and row.risk_free_rate is not None and math.isfinite(row.risk_free_rate)
            and (row.rate_source or "").upper() not in {"MISSING_RATE", "FALLBACK_RATE", "FALLBACK"})


def inconsistent_forward(row):
    """Catch stale carry after rate revisions even for inexpensive contracts."""
    if not (positive(row.underlying_price) and positive(row.implied_forward) and positive(row.dte)
            and row.risk_free_rate is not None and row.implied_carry is not None):
        return False
    derived_rate = row.implied_carry + math.log(row.implied_forward / row.underlying_price) * 365 / row.dte
    return not math.isclose(derived_rate, row.risk_free_rate, rel_tol=0, abs_tol=settings.CARRY_RATE_TOLERANCE)


FORWARD_FAILURES = {
    "unreadable_snapshot_warnings", "missing_call_put_pair_for_forward",
    "forward_estimation_failed", "carry_calculation_error", "carry_clamped_fallback",
    "invalid_spot_or_maturity", "snapshot_mismatch",
}


def parity_failure(spot, tau, rate, forward, carry, samples, warnings):
    """Preserve the failure code before checking nullable parity evidence."""
    for warning in warnings:
        if warning in FORWARD_FAILURES:
            return warning
    if not positive(samples):
        return "missing_call_put_pair_for_forward"
    if not (positive(spot) and positive(tau) and positive(forward)
            and finite_or_none(rate) is not None and finite_or_none(carry) is not None):
        return "forward_estimation_failed"
    implied = carry + (math.log(forward) - math.log(spot)) / tau
    if not math.isclose(implied, rate, rel_tol=0, abs_tol=settings.CARRY_RATE_TOLERANCE):
        return "inconsistent_forward"
    return None


def carry_available(rec):
    warnings = rec.warnings if rec is not None else None
    if isinstance(warnings, str):
        try:
            warnings = json.loads(warnings)
        except ValueError:
            return False
    return (rec is not None and rec.implied_carry is not None and math.isfinite(rec.implied_carry)
            and "fallback" not in (getattr(rec, "carry_method", "") or "").lower()
            and (rec.forward_sample_count is None or positive(rec.forward_sample_count))
            and not inconsistent_forward(rec)
            and not set(warnings or []).intersection(FORWARD_FAILURES))


def valid_term(row):
    if not (positive(row.atm_iv) and positive(row.iv_90d) and row.term_slope_30_90 is not None
            and row.term_expiration and row.term_dte is not None):
        return False
    try:
        dte = (date.fromisoformat(row.term_expiration) - date.fromisoformat(row.valuation_date)).days
    except (TypeError, ValueError):
        return False
    return (dte == row.term_dte and settings.TERM_MIN_DTE <= dte <= settings.TERM_MAX_DTE
            and abs((row.atm_iv - row.iv_90d) * 100 - row.term_slope_30_90) <= .0051)


def parse_smile(raw):
    if not raw:
        return []
    try:
        pts = [SmilePoint.model_validate(p) for p in json.loads(raw)]
    except (TypeError, ValueError):
        return []
    # Legacy three-point reconstructions have no source quotes.
    return [p for p in pts if positive(p.iv) and positive(p.strike) and math.isfinite(p.moneyness_pct)
            and math.isfinite(p.delta) and abs(p.delta) <= 1 and p.bid is not None and p.bid >= 0
            and positive(p.ask) and p.bid <= p.ask]


def smile_source(points):
    if not points:
        return None
    strikes = {p.strike for p in points}
    atm = next((p.strike for p in points if p.bucket == "atm"), None)
    if (len(strikes) >= settings.COVERAGE_MIN_SMILE_STRIKES and atm is not None
            and any(p.option_type == "put" and p.strike < atm for p in points)
            and any(p.option_type == "call" and p.strike > atm for p in points)):
        return "full_chain_smile"
    return "partial_chain_smile"


@lru_cache(maxsize=4096)
def lag_day(day: str, n: int):
    d = date.fromisoformat(day)
    for _ in range(n):
        d = previous_us_trading_day(d)
    return d.isoformat()


def sessions(start, end):
    day, last = date.fromisoformat(start), date.fromisoformat(end)
    while day <= last:
        if is_us_equity_trading_day(day):
            yield day.isoformat()
        day += timedelta(days=1)


@lru_cache(maxsize=32768)
def quote_audit(spot, dte, rate, carry, puts, calls, tolerance):
    """Check the observed source contracts independently of stored classification."""
    from .pricing import bsm_price
    if not positive(spot) or not positive(dte) or rate is None or carry is None:
        return "missing_pricing_inputs", 0
    errors = 0
    try:
        for side, payload in (("put", puts), ("call", calls)):
            entries = json.loads(payload or "{}").get("source_contracts")
            if not entries:
                return "missing_source_quotes", 0
            for c in entries:
                b, a, mid = c["bid"], c["ask"], c["mid"]
                if (not positive(c["iv"]) or not positive(c["strike"]) or not positive(mid)
                        or c["option_type"] != side or not 0 <= b <= a or abs(mid-(a+b)/2) > 1e-8):
                    return "invalid_source_quotes", 0
                price = bsm_price(spot, c["strike"], dte/365, rate, carry, c["iv"], side)
                if not math.isfinite(price) or abs(price - mid) > tolerance:
                    errors += 1
    except (ValueError, TypeError, KeyError, OverflowError, AttributeError):
        return "invalid_source_quotes", 0
    return ("reprice_mismatch", errors) if errors else (None, 0)


def source_check(row):
    if getattr(row, "term_method", None) == "constant_maturity_total_variance":
        try:
            legs = json.loads(row.term_inputs_json or "[]")
            if not legs:
                return "missing_source_quotes", 0
            for leg in legs:
                reason, count = quote_audit(
                    row.underlying_price, leg["dte"], leg["risk_free_rate"], leg["implied_carry"],
                    json.dumps(leg["put_contract_details"]), json.dumps(leg["call_contract_details"]),
                    settings.QUOTE_REPRICE_TOLERANCE_USD)
                if reason:
                    return reason, count
        except (ValueError, KeyError, TypeError):
            return "invalid_source_quotes", 0
        return None, 0
    reason, mismatches = quote_audit(
        row.underlying_price, row.dte, row.risk_free_rate, row.implied_carry,
        row.put_contract_details_json, row.call_contract_details_json, settings.QUOTE_REPRICE_TOLERANCE_USD)
    if reason is None and inconsistent_forward(row):
        reason = "inconsistent_forward"
    return reason, mismatches
