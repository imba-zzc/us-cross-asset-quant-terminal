from __future__ import annotations
import math
from datetime import date, datetime
from typing import List, Optional, Tuple, Literal, Union, Dict
from ..models.market_data import OptionEODObservation
from ..models.dashboard import OptionContractSummary, ContractDetail
from .implied_vol import solve_implied_vol
from ..config import settings
from .delta import calculate_delta
from .quality import positive
from .quote_selection import canonical_contracts, market_ok, raw_rank, observation_key

def parse_date(d: Union[str, date, datetime]) -> date:
    if isinstance(d, str):
        return datetime.strptime(d[:10], "%Y-%m-%d").date()
    if isinstance(d, datetime):
        return d.date()
    return d

def select_target_expiration_candidates(
    expirations: List[Union[str, date]],
    valuation_date: Union[str, date],
    target_dte: int = 30,
    min_dte: int = 21,
    max_dte: int = 45
) -> List[Tuple[str, int]]:
    """
    Returns all expirations strictly within [min_dte, max_dte], sorted by distance to target_dte.
    Returns list of (expiration_str, dte).
    """
    v_date = parse_date(valuation_date)
    candidates = []

    for exp in expirations:
        e_date = parse_date(exp)
        dte = (e_date - v_date).days
        if min_dte <= dte <= max_dte:
            candidates.append((abs(dte - target_dte), dte, e_date.strftime("%Y-%m-%d")))

    if not candidates:
        return []

    # Sort by distance to target DTE, then by smallest DTE
    candidates.sort(key=lambda x: (x[0], x[1]))
    return [(c[2], c[1]) for c in candidates]

def select_target_expiration(
    expirations: List[Union[str, date]],
    valuation_date: Union[str, date],
    target_dte: int = 30,
    min_dte: int = 21,
    max_dte: int = 45
) -> Tuple[Optional[str], Optional[int], str]:
    """
    Selects the expiration closest to target_dte (30) strictly within [min_dte, max_dte].
    Returns (expiration_str, dte, status).
    """
    cands = select_target_expiration_candidates(expirations, valuation_date, target_dte, min_dte, max_dte)
    if not cands:
        return None, None, "no_valid_expiration"
    best = cands[0]
    return best[0], best[1], "valid"

def order_expiration_candidates_for_fetch(
    candidates: List[Tuple[str, int]],
    prefer_fridays: bool = True,
) -> List[Tuple[str, int]]:
    """
    Orders candidate (expiration_str, dte) pairs for chain fetching.
    For daily-expiration underlyings (e.g. SPY/QQQ) where non-Friday expirations
    30 days out may not yet be listed on Monday valuation dates, prioritizes Friday
    (standard weekly/monthly) expirations first, then remaining candidates.
    """
    if not prefer_fridays or len(candidates) <= 1:
        return list(candidates)

    fridays: List[Tuple[str, int]] = []
    non_fridays: List[Tuple[str, int]] = []
    for exp_str, dte in candidates:
        if parse_date(exp_str).weekday() == 4:
            fridays.append((exp_str, dte))
        else:
            non_fridays.append((exp_str, dte))

    # Only re-order when there are both Friday and non-Friday expirations (daily-expiry ETFs)
    if fridays and non_fridays:
        return fridays + non_fridays
    return list(candidates)

def filter_valid_quotes(
    quotes: List[OptionEODObservation],
    min_mid: Optional[float] = None,
    max_relative_spread: Optional[float] = None
) -> List[OptionEODObservation]:
    """
    Filters options based on quote validity, NBBO midpoint consistency, and spread limits.
    """
    if min_mid is None:
        min_mid = settings.MIN_OPTION_MID
    if max_relative_spread is None:
        max_relative_spread = settings.MAX_RELATIVE_SPREAD
    valid = []
    for q in quotes:
        if not market_ok(q, min_mid, max_relative_spread) or not positive(q.mid) or q.mid < min_mid:
            continue
        # Ensure mid lies strictly within [bid, ask] (reject stale close fallback leakage)
        if q.mid < q.bid - 1e-9 or q.mid > q.ask + 1e-9:
            continue
        rel_spread = (q.ask - q.bid) / q.mid
        if rel_spread > max_relative_spread:
            continue
        valid.append(q)
    return valid

def calculate_chain_iv_and_deltas(
    quotes: List[OptionEODObservation],
    spot: float,
    T: float,
    r: float,
    q: float,
    iv_min: float = 0.0001,
    iv_max: float = 10.0
) -> List[ContractDetail]:
    """
    Solves IV and delta for each quote in the chain.
    """
    results: List[ContractDetail] = []
    selected = set()
    for obs in sorted(filter_valid_quotes(quotes, settings.MIN_OPTION_MID, settings.MAX_RELATIVE_SPREAD),
                      key=lambda o: (observation_key(o), raw_rank(o))):
        key = observation_key(obs)
        if key in selected:
            continue
        iv = solve_implied_vol(
            price=obs.mid,
            S=spot,
            K=obs.strike,
            T=T,
            r=r,
            q=q,
            option_type=obs.option_type,
            iv_min=iv_min,
            iv_max=iv_max
        )
        if not positive(iv):
            continue

        delta = calculate_delta(
            S=spot,
            K=obs.strike,
            T=T,
            r=r,
            q=q,
            sigma=iv,
            option_type=obs.option_type
        )
        if delta is None or not math.isfinite(delta):
            continue

        selected.add(key)
        results.append(
            ContractDetail(
                strike=obs.strike,
                option_type=obs.option_type,
                bid=obs.bid,
                ask=obs.ask,
                mid=obs.mid,
                iv=float(iv),
                delta=float(delta)
            )
        )
    return results

def calculate_atm_iv(
    contracts: List[ContractDetail],
    forward_or_spot: float
) -> Tuple[Optional[float], Optional[str]]:
    """
    Calculates ATM IV using contracts closest to forward or spot.
    """
    if not contracts or forward_or_spot <= 0:
        return None, None

    contracts = canonical_contracts(contracts)
    # Group by strike
    strikes = sorted(set(c.strike for c in contracts), key=lambda k: (abs(k - forward_or_spot), k))
    if not strikes:
        return None, None

    atm_strike = strikes[0]
    atm_calls = [c for c in contracts if c.strike == atm_strike and c.option_type == "call"]
    atm_puts = [c for c in contracts if c.strike == atm_strike and c.option_type == "put"]

    if atm_calls and atm_puts:
        avg_iv = (atm_calls[0].iv + atm_puts[0].iv) / 2.0
        return float(avg_iv), "forward_nearest_pair"
    elif atm_calls:
        return float(atm_calls[0].iv), "forward_nearest_call"
    elif atm_puts:
        return float(atm_puts[0].iv), "forward_nearest_put"
    return None, None

def select_25delta_iv(
    contracts: List[ContractDetail],
    option_type: Literal["call", "put"],
    target_delta: Optional[float] = None,
    max_delta_distance: float = 0.08,
    max_bracket_width: float = 0.25,
) -> Tuple[Optional[float], Optional[float], OptionContractSummary, Optional[str]]:
    """
    Selects 25Δ IV using delta-space linear interpolation between bracketing contracts
    (within max_bracket_width), or falls back to nearest strike within max_delta_distance.

    Returns:
        (iv, effective_delta, OptionContractSummary, error_status)
    """
    if target_delta is None:
        target_delta = -0.25 if option_type == "put" else 0.25

    typed_contracts = [c for c in canonical_contracts(contracts) if c.option_type == option_type]
    if not typed_contracts:
        summary = OptionContractSummary(target_delta=target_delta, selection_method="none")
        return None, None, summary, f"missing_25d_{option_type}"

    # Sort contracts by delta
    typed_contracts.sort(key=lambda c: (c.delta, c.strike))

    # Attempt to find tightest bracketing pair within max_bracket_width
    bracket_lower: Optional[ContractDetail] = None
    bracket_upper: Optional[ContractDetail] = None

    for i in range(len(typed_contracts) - 1):
        c1 = typed_contracts[i]
        c2 = typed_contracts[i + 1]
        if c1.delta <= target_delta <= c2.delta:
            if (c2.delta - c1.delta) <= max_bracket_width:
                bracket_lower = c1
                bracket_upper = c2
            break

    if bracket_lower and bracket_upper:
        d1 = bracket_lower.delta
        d2 = bracket_upper.delta
        if abs(d2 - d1) < 1e-7:
            interp_iv = bracket_lower.iv
        else:
            weight = (target_delta - d1) / (d2 - d1)
            interp_iv = bracket_lower.iv + weight * (bracket_upper.iv - bracket_lower.iv)

        summary = OptionContractSummary(
            target_delta=target_delta,
            effective_delta=target_delta,
            iv=float(interp_iv),
            selection_method="interpolated",
            source_contracts=[bracket_lower, bracket_upper]
        )
        return float(interp_iv), target_delta, summary, None

    # Fallback to nearest delta contract
    closest = min(typed_contracts, key=lambda c: abs(c.delta - target_delta))
    dist = abs(closest.delta - target_delta)
    if dist <= max_delta_distance:
        summary = OptionContractSummary(
            target_delta=target_delta,
            effective_delta=closest.delta,
            iv=closest.iv,
            selection_method="nearest",
            source_contracts=[closest]
        )
        return closest.iv, closest.delta, summary, None

    # Delta too far
    summary = OptionContractSummary(
        target_delta=target_delta,
        effective_delta=closest.delta,
        iv=None,
        selection_method="none",
        source_contracts=[closest]
    )
    return None, None, summary, "delta_too_far"


def maturity_bracket(expirations, valuation_date, target, min_dte, max_dte):
    """Nearest enclosing expirations and linear time weights. An exact match is a single unit weight."""
    candidates = select_target_expiration_candidates(expirations, valuation_date, target, min_dte, max_dte)
    left = next((c for c in candidates if c[1] <= target), None)
    right = next((c for c in candidates if c[1] >= target), None)
    if not left or not right:
        return []
    if left == right:
        return [(*left, 1.0)]
    alpha = (target - left[1]) / (right[1] - left[1])
    return [(*left, 1 - alpha), (*right, alpha)]
