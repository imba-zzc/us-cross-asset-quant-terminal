from __future__ import annotations
import math
from typing import List, Tuple, Optional
import numpy as np
from ..models.market_data import OptionEODObservation
from ..config import settings
from .option_selection import filter_valid_quotes
from .quote_selection import raw_rank, observation_key
from .implied_vol import solve_implied_vol
from .quality import positive, finite_or_none


def estimate_implied_forward_and_carry(
    quotes: List[OptionEODObservation],
    spot: float,
    T: float,
    r: float,
    min_mid: Optional[float] = None,
    max_relative_spread: Optional[float] = None,
    max_pairs: Optional[int] = None,
    max_moneyness_pct: Optional[float] = None,
    max_abs_carry: Optional[float] = None,
    extreme_carry_fallback: Optional[float] = None,
) -> Tuple[Optional[float], Optional[float], int, Optional[float], List[str]]:
    """
    Estimates implied forward F and implied continuous carry q = r - ln(F/S)/T
    using put-call parity F_i = K_i + exp(r*T)*(C_i - P_i) across near-ATM strikes.

    Returns:
        (implied_forward, implied_carry_q, forward_sample_count, forward_dispersion, warnings).
        Failures return (None, None, 0, None, warnings). A single pair has no dispersion.
    """
    if not positive(spot) or not positive(T) or finite_or_none(r) is None:
        return None, None, 0, None, ["invalid_spot_or_maturity"]

    groups = {}
    for obs in filter_valid_quotes(quotes, min_mid, max_relative_spread):
        groups.setdefault(observation_key(obs), {})[raw_rank(obs)] = obs
    if len({key[:3] for key in groups}) > 1:
        return None, None, 0, None, ["snapshot_mismatch"]

    # Preliminary parity needs no IV. A tighter but unsolvable duplicate
    # cannot set the final forward. Each retry discards at least one candidate.
    candidates = {key: sorted(group.values(), key=raw_rank, reverse=True)
                  for key, group in groups.items()}
    while True:
        calls, puts = {}, {}
        for key, group in candidates.items():
            obs = group[-1]
            (calls if obs.option_type == "call" else puts)[obs.strike] = obs.mid
        result = parity_from_mids(calls, puts, spot, T, r, max_pairs, max_moneyness_pct,
                                  max_abs_carry, extreme_carry_fallback)
        carry = result[1]
        if carry is None:
            return result
        retry = False
        for group in candidates.values():
            if len(group) < 2:
                continue
            obs = group[-1]
            if solve_implied_vol(obs.mid, spot, obs.strike, T, r, carry, obs.option_type,
                                 settings.IV_MIN, settings.IV_MAX) is None:
                group.pop()
                retry = True
        if not retry:
            return result


def parity_from_mids(
    valid_calls: dict[float, float], valid_puts: dict[float, float], spot: float, T: float, r: float,
    max_pairs: int | None = None, max_moneyness_pct: float | None = None,
    max_abs_carry: float | None = None, extreme_carry_fallback: float | None = None,
) -> tuple[float | None, float | None, int, float | None, list[str]]:
    """Return F, q, pair count, population dispersion and diagnostics for validated mids.

    Failed parity has no F, q or dispersion and zero usable pairs. Dispersion
    requires at least two observations, even when one pair suffices for F and q.
    """
    if not positive(spot) or not positive(T) or finite_or_none(r) is None:
        return None, None, 0, None, ["invalid_spot_or_maturity"]
    if max_pairs is None:
        max_pairs = settings.FORWARD_MAX_PAIRS
    if max_moneyness_pct is None:
        max_moneyness_pct = settings.FORWARD_MAX_MONEYNESS
    if max_abs_carry is None:
        max_abs_carry = settings.FORWARD_CARRY_WARNING
    if extreme_carry_fallback is None:
        extreme_carry_fallback = settings.FORWARD_CARRY_FALLBACK
    warnings = []
    # Find paired strikes
    common_strikes = sorted(set(valid_calls.keys()).intersection(set(valid_puts.keys())))
    if not common_strikes:
        return None, None, 0, None, ["missing_call_put_pair_for_forward"]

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

    try:
        exp_rt = math.exp(r * T)
    except OverflowError:
        return None, None, 0, None, warnings + ["forward_estimation_failed"]
    synthetic_forwards = []
    for strike in selected_strikes:
        c_mid = valid_calls[strike]
        p_mid = valid_puts[strike]
        f_i = strike + exp_rt * (c_mid - p_mid)
        if positive(f_i):
            synthetic_forwards.append(f_i)

    if not synthetic_forwards:
        return None, None, 0, None, warnings + ["forward_estimation_failed"]

    implied_forward = float(np.median(synthetic_forwards))
    dispersion = float(np.std(synthetic_forwards)) if len(synthetic_forwards) > 1 else None
    sample_count = len(synthetic_forwards)

    # Carry q = r - ln(F / S) / T
    try:
        implied_carry_q = float(r - math.log(implied_forward / spot) / T)
    except (ArithmeticError, ValueError):
        return None, None, 0, None, warnings + ["carry_calculation_error"]
    if not math.isfinite(implied_carry_q):
        return None, None, 0, None, warnings + ["carry_calculation_error"]

    # Sanity checks on carry: prevent extreme corrupted parity quotes from distorting chain deltas/IVs
    if abs(implied_carry_q) > max_abs_carry:
        warnings.append("wide_implied_carry")
    if abs(implied_carry_q) > extreme_carry_fallback:
        warnings.append("carry_clamped_fallback")
        return None, None, 0, None, warnings

    return implied_forward, implied_carry_q, sample_count, dispersion, warnings
