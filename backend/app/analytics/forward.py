from __future__ import annotations
import math
from typing import List, Tuple, Optional, Dict
import numpy as np
from ..models.market_data import OptionEODObservation

def estimate_implied_forward_and_carry(
    quotes: List[OptionEODObservation],
    spot: float,
    T: float,
    r: float,
    min_mid: float = 0.10,
    max_relative_spread: float = 0.50,
    max_pairs: int = 5,
    max_moneyness_pct: float = 0.15,
    max_abs_carry: float = 0.35,
    extreme_carry_fallback: float = 0.50,
) -> Tuple[Optional[float], Optional[float], int, Optional[float], List[str]]:
    """
    Estimates implied forward F and implied continuous carry q = r - ln(F/S)/T
    using put-call parity F_i = K_i + exp(r*T)*(C_i - P_i) across near-ATM strikes.

    Returns:
        (implied_forward, implied_carry_q, forward_sample_count, forward_dispersion, warnings)
    """
    warnings: List[str] = []
    if spot <= 0 or T <= 0:
        return None, None, 0, None, ["invalid_spot_or_maturity"]

    # Filter quotes by quality (strictly enforce bid <= mid <= ask to prevent stale close leakage)
    valid_calls: Dict[float, float] = {}
    valid_puts: Dict[float, float] = {}

    for q in quotes:
        if q.ask <= 0 or q.bid < 0 or q.ask < q.bid or q.mid < min_mid:
            continue
        if q.mid < q.bid - 1e-9 or q.mid > q.ask + 1e-9:
            continue
        rel_spread = (q.ask - q.bid) / q.mid
        if rel_spread > max_relative_spread:
            continue

        if q.option_type == "call":
            valid_calls[q.strike] = q.mid
        elif q.option_type == "put":
            valid_puts[q.strike] = q.mid

    # Find paired strikes
    common_strikes = sorted(set(valid_calls.keys()).intersection(set(valid_puts.keys())))
    if not common_strikes:
        # Fallback to no-carry forward S * exp(r * T)
        forward_fallback = spot * math.exp(r * T)
        warnings.append("missing_call_put_pair_for_forward")
        return forward_fallback, 0.0, 0, 0.0, warnings

    # Prefer strikes within near-ATM moneyness band to minimize American early-exercise distortion
    near_atm_strikes = [k for k in common_strikes if abs(k / spot - 1.0) <= max_moneyness_pct]
    if near_atm_strikes:
        candidate_strikes = near_atm_strikes
    else:
        candidate_strikes = common_strikes
        warnings.append("far_atm_forward_pair")

    # Sort strikes by distance to spot
    candidate_strikes.sort(key=lambda k: abs(k - spot))
    selected_strikes = candidate_strikes[:max_pairs]

    exp_rt = math.exp(r * T)
    synthetic_forwards = []
    for strike in selected_strikes:
        c_mid = valid_calls[strike]
        p_mid = valid_puts[strike]
        f_i = strike + exp_rt * (c_mid - p_mid)
        if f_i > 0:
            synthetic_forwards.append(f_i)

    if not synthetic_forwards:
        forward_fallback = spot * math.exp(r * T)
        warnings.append("forward_estimation_failed")
        return forward_fallback, 0.0, 0, 0.0, warnings

    implied_forward = float(np.median(synthetic_forwards))
    dispersion = float(np.std(synthetic_forwards)) if len(synthetic_forwards) > 1 else 0.0
    sample_count = len(synthetic_forwards)

    # Carry q = r - ln(F / S) / T
    try:
        implied_carry_q = float(r - math.log(implied_forward / spot) / T)
    except Exception:
        implied_carry_q = 0.0
        warnings.append("carry_calculation_error")

    # Sanity checks on carry: prevent extreme corrupted parity quotes from distorting chain deltas/IVs
    if abs(implied_carry_q) > max_abs_carry:
        warnings.append("wide_implied_carry")
    if abs(implied_carry_q) > extreme_carry_fallback:
        warnings.append("carry_clamped_fallback")
        implied_carry_q = 0.0
        implied_forward = spot * math.exp(r * T)

    return implied_forward, implied_carry_q, sample_count, dispersion, warnings
