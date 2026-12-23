"""Research IVs at a fixed horizon. Only real expiries carry parity and source quotes."""
from __future__ import annotations

import math

from ..config import settings
from ..models.dashboard import TickerSkewRecord, TermInput, OptionContractSummary
from .quality import positive
from .skew import calculate_raw_put_skew
from .volatility_metrics import calculate_butterfly_25d, calculate_normalized_skew, calculate_implied_move


def total_variance_iv(iv1, iv2, dte1, dte2, target):
    """Interpolate in calendar days (the common ACT/365 divisor cancels)."""
    if not (positive(iv1) and positive(iv2) and 0 < dte1 <= target <= dte2):
        return None, "constant_maturity_unavailable"
    if dte1 == dte2:
        return iv1, None
    w1, w2 = iv1 ** 2 * dte1, iv2 ** 2 * dte2
    w = w1 + (w2 - w1) * ((target - dte1) / (dte2 - dte1))
    if w2 < w1 or not positive(w):
        return None, "calendar_variance_inversion"
    return math.sqrt(w / target), None


def combine_terms(record: TickerSkewRecord, legs: list[tuple[TickerSkewRecord, float]]) -> TickerSkewRecord:
    """Keep the chain audit trail even if a wing fails. Never extrapolate a missing endpoint."""
    record.carry_method = "per_expiry"
    for leg, weight in legs:
        record.term_inputs.append(TermInput(weight=weight, **leg.model_dump()))
        record.chains.extend(leg.chains)
        record.warnings.extend(f"term:{leg.expiration}:{warning}" for warning in leg.warnings)
    if not legs or any(leg.status != "valid" or not all(map(positive, (
            leg.atm_iv, leg.put_25d_iv, leg.call_25d_iv))) for leg, _ in legs):
        record.status = "constant_maturity_unavailable"
        record.warnings.append(record.status)
        return record

    first, last = legs[0][0], legs[-1][0]
    for field in ("atm_iv", "put_25d_iv", "call_25d_iv"):
        value, warning = total_variance_iv(getattr(first, field), getattr(last, field),
                                           first.dte, last.dte, record.dte)
        setattr(record, field, value)
        if warning:
            if warning not in record.warnings:
                record.warnings.append(warning)
            record.warnings.append(f"{field}:{warning}")
            record.status = "constant_maturity_unavailable"
    if record.status != "valid":
        record.warnings.append(record.status)
    record.atm_method = "total_variance"
    for side, delta in (("put", settings.TARGET_PUT_DELTA), ("call", settings.TARGET_CALL_DELTA)):
        iv = getattr(record, f"{side}_25d_iv")
        summary = OptionContractSummary(
            target_delta=delta, effective_delta=delta if iv is not None else None, iv=iv,
            term_method=record.term_method, term_inputs=record.term_inputs,
            selection_method="total_variance" if iv is not None else "none")
        setattr(record, f"{side}_contract_details", summary)
        setattr(record, f"{side}_25d_delta", summary.effective_delta)
    record.raw_put_skew, record.raw_put_skew_vol_points = calculate_raw_put_skew(
        record.put_25d_iv, record.call_25d_iv)
    record.butterfly_25d_vol_points = calculate_butterfly_25d(record.put_25d_iv, record.call_25d_iv, record.atm_iv)
    record.normalized_skew = calculate_normalized_skew(record.raw_put_skew, record.atm_iv)
    record.implied_move_pct, record.implied_move_usd = calculate_implied_move(
        record.underlying_price, record.atm_iv, record.dte)
    return record
