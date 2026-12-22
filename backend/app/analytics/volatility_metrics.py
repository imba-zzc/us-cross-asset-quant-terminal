from __future__ import annotations
import math
from datetime import date
from typing import Dict, List, NamedTuple, Optional, Tuple
from .market_calendar import is_us_equity_trading_day
from .quality import lag_day, positive
from .quote_selection import canonical_contracts, observation_key, market_ok, raw_rank
from ..models.dashboard import ContractDetail, SmilePoint
from ..models.market_data import OptionEODObservation


def calculate_realized_volatility(
    prices: List[float],
    window: int = 20,
    min_returns: Optional[int] = None,
    annualization_factor: float = 252.0,
) -> Optional[float]:
    """
    Computes annualized close-to-close realized (historical) volatility from chronological spot prices.
    Uses sample standard deviation (ddof=1) of daily log returns over the trailing `window` returns.
    Returns None (never 0) when insufficient valid positive price observations exist.
    """
    valid_prices = [float(p) for p in prices if p is not None and p > 0 and math.isfinite(p)]
    if len(valid_prices) < 2:
        return None

    log_returns: List[float] = []
    for i in range(1, len(valid_prices)):
        ratio = valid_prices[i] / valid_prices[i - 1]
        if ratio > 0 and math.isfinite(ratio):
            log_returns.append(math.log(ratio))

    required = min_returns if min_returns is not None else max(10, int(window * 0.75))
    if len(log_returns) < required:
        return None

    tail = log_returns[-window:] if len(log_returns) >= window else log_returns
    n = len(tail)
    if n < 2:
        return None

    mean_r = sum(tail) / n
    var = sum((r - mean_r) ** 2 for r in tail) / (n - 1)
    if var < 0 or not math.isfinite(var):
        return None
    hv = math.sqrt(var * annualization_factor)
    return round(hv, 6)


def calculate_vrp(
    atm_iv: Optional[float],
    hv20: Optional[float],
) -> Tuple[Optional[float], Optional[float]]:
    """
    Computes Volatility Risk Premium:
      vrp_vol_points = (atm_iv - hv20) * 100
      iv_rv_ratio    = atm_iv / hv20
    """
    if not positive(atm_iv) or not positive(hv20):
        return None, None
    vrp_vol = round((atm_iv - hv20) * 100.0, 2)
    ratio = round(atm_iv / hv20, 3)
    return vrp_vol, ratio


class SessionVolatility(NamedTuple):
    hv20: Optional[float] = None
    hv30: Optional[float] = None
    vrp: Optional[float] = None
    ratio: Optional[float] = None
    consecutive_prices: int = 0


def session_volatility(rows, *, as_of=None, include_hv30=False):
    """Last revision per symbol/session. Callers supply a single isolated data source."""
    final = {(r.symbol, r.valuation_date): r for r in rows
             if as_of is None or r.valuation_date <= as_of}
    result = {}
    prices = []
    previous = None
    for (symbol, day), row in sorted(final.items()):
        if not is_us_equity_trading_day(date.fromisoformat(day)):
            continue
        if previous != (symbol, lag_day(day, 1)) or not positive(row.underlying_price):
            prices.clear()
        previous = symbol, day
        if positive(row.underlying_price):
            prices.append(row.underlying_price)
            del prices[:-31]
        hv20 = calculate_realized_volatility(prices[-21:], window=20, min_returns=15)
        hv30 = calculate_realized_volatility(prices, window=30, min_returns=22) if include_hv30 else None
        vrp, ratio = calculate_vrp(row.atm_iv if row.status == "valid" else None, hv20)
        result[symbol, day] = SessionVolatility(hv20, hv30, vrp, ratio, len(prices))
    return result


def calculate_butterfly_25d(
    put_25d_iv: Optional[float],
    call_25d_iv: Optional[float],
    atm_iv: Optional[float],
) -> Optional[float]:
    """
    Computes 25-Delta Butterfly (Smile Curvature / Convexity) in vol points:
      Butterfly_25d = (0.5 * (Put_25d_IV + Call_25d_IV) - ATM_IV) * 100
    Positive values indicate fatter two-sided wings relative to ATM.
    """
    if put_25d_iv is None or call_25d_iv is None or atm_iv is None:
        return None
    bf = (0.5 * (put_25d_iv + call_25d_iv) - atm_iv) * 100.0
    return round(float(bf), 2)


def calculate_normalized_skew(
    raw_put_skew: Optional[float],
    atm_iv: Optional[float],
) -> Optional[float]:
    """
    Computes ATM-normalized put skew:
      Normalized_Skew = (Put_25d_IV - Call_25d_IV) / ATM_IV
    Enables scale-free cross-sectional comparison across low-vol ETFs and high-vol equities.
    """
    if raw_put_skew is None or atm_iv is None or atm_iv <= 0:
        return None
    return round(float(raw_put_skew / atm_iv), 4)


def calculate_implied_move(
    underlying_price: Optional[float],
    atm_iv: Optional[float],
    dte: Optional[int],
) -> Tuple[Optional[float], Optional[float]]:
    """
    Computes 1-sigma implied expected move over the option's DTE horizon:
      implied_move_pct = atm_iv * sqrt(dte / 365) * 100
      implied_move_usd = underlying_price * atm_iv * sqrt(dte / 365)
    """
    if (
        underlying_price is None
        or atm_iv is None
        or dte is None
        or underlying_price <= 0
        or atm_iv <= 0
        or dte <= 0
    ):
        return None, None
    frac = atm_iv * math.sqrt(dte / 365.0)
    return round(frac * 100.0, 2), round(underlying_price * frac, 2)


def calculate_chain_volume_metrics(
    chain: List[OptionEODObservation],
    solved: Optional[List[ContractDetail]] = None,
) -> Tuple[Optional[int], Optional[int], Optional[float]]:
    """
    Aggregates EOD option volume from the fetched Free EOD option chain (never touches OI).
    Returns (put_volume, call_volume, put_call_volume_ratio).
    """
    if not chain:
        return None, None, None
    # Volume is observed even on some unpriceable contracts. Prefer the selected
    # market when available, and count each contract only once.
    selected = {(c.strike, c.option_type): (c.bid, c.ask) for c in solved or []}
    best = {}
    for obs in chain:
        if obs.volume is None or obs.volume < 0:
            continue
        key = observation_key(obs)
        if market_ok(obs) and positive(obs.mid):
            matches = selected.get((obs.strike, obs.option_type)) == (obs.bid, obs.ask)
            rank = (0 if matches else 1, raw_rank(obs))
        else:
            rank = (2, -obs.volume)
        if key not in best or rank < best[key][0]:
            best[key] = rank, obs

    def total(side):
        values = [obs.volume for _, obs in best.values() if obs.option_type == side]
        return sum(values) if values else None

    put_vol, call_vol = total("put"), total("call")
    ratio = round(put_vol / call_vol, 3) if call_vol and put_vol is not None else None
    return put_vol, call_vol, ratio


def extract_iv_smile_points(
    contracts: List[ContractDetail],
    forward_or_spot: float,
    max_points: int = 11,
) -> List[SmilePoint]:
    """
    Samples a clean OTM-wing + ATM volatility smile profile from solved BSM contracts:
      - OTM Puts (strike < forward_or_spot, delta in [-0.48, -0.05])
      - ATM contract(s) nearest forward_or_spot
      - OTM Calls (strike > forward_or_spot, delta in [0.05, 0.48])
    Sorted by ascending strike (put wing -> ATM -> call wing).
    """
    contracts = canonical_contracts(contracts)
    if not contracts or forward_or_spot <= 0:
        return []

    target_deltas_put = [-0.10, -0.15, -0.25, -0.35, -0.45]
    target_deltas_call = [0.45, 0.35, 0.25, 0.15, 0.10]

    puts = [c for c in contracts if c.option_type == "put" and -0.55 <= c.delta <= -0.04 and c.iv > 0]
    calls = [c for c in contracts if c.option_type == "call" and 0.04 <= c.delta <= 0.55 and c.iv > 0]

    selected_by_key: Dict[Tuple[float, str], SmilePoint] = {}

    def _to_point(c: ContractDetail, bucket: str) -> SmilePoint:
        mon = ((c.strike / forward_or_spot) - 1.0) * 100.0
        return SmilePoint(
            strike=round(c.strike, 2),
            moneyness_pct=round(mon, 2),
            delta=round(c.delta, 3),
            iv=round(c.iv, 6),
            option_type=c.option_type,
            bid=round(c.bid, 2),
            ask=round(c.ask, 2),
            bucket=bucket,
        )

    for td in target_deltas_put:
        if not puts:
            break
        best = min(puts, key=lambda c: abs(c.delta - td))
        if abs(best.delta - td) <= 0.08:
            selected_by_key[(best.strike, "put")] = _to_point(best, f"{int(abs(td) * 100)}d_put")

    # ATM nearest strike
    nearest_atm = min(contracts, key=lambda c: (abs(c.strike - forward_or_spot), c.strike))
    atm_strike = nearest_atm.strike
    atm_puts = [c for c in contracts if c.strike == atm_strike and c.option_type == "put"]
    atm_calls = [c for c in contracts if c.strike == atm_strike and c.option_type == "call"]
    if atm_puts and atm_calls:
        avg_iv = (atm_puts[0].iv + atm_calls[0].iv) / 2.0
        mon = ((atm_strike / forward_or_spot) - 1.0) * 100.0
        selected_by_key[(atm_strike, "atm")] = SmilePoint(
            strike=round(atm_strike, 2),
            moneyness_pct=round(mon, 2),
            delta=0.50,
            iv=round(avg_iv, 6),
            option_type="call",
            bid=round((atm_puts[0].bid + atm_calls[0].bid) / 2.0, 2),
            ask=round((atm_puts[0].ask + atm_calls[0].ask) / 2.0, 2),
            bucket="atm",
        )
    else:
        selected_by_key[(atm_strike, nearest_atm.option_type)] = _to_point(nearest_atm, "atm")

    for td in target_deltas_call:
        if not calls:
            break
        best = min(calls, key=lambda c: abs(c.delta - td))
        if abs(best.delta - td) <= 0.08:
            selected_by_key[(best.strike, "call")] = _to_point(best, f"{int(td * 100)}d_call")

    points = sorted(selected_by_key.values(), key=lambda p: (p.strike, 0 if p.option_type == "put" else 1))
    return points[:max_points]


def classify_joint_regime(
    skew_score: Optional[float],
    iv_rank: Optional[float],
    skew_low_max: float = 25.0,
    skew_high_min: float = 80.0,
    iv_low_max: float = 30.0,
    iv_high_min: float = 60.0,
) -> Optional[str]:
    """
    Returns canonical 3x3 regime key matching UniverseMatrixView & JointMatrixCard:
      '{high|neutral|low}_{low|balanced|high}' or None if either rank is absent.
    """
    if skew_score is None or iv_rank is None:
        return None
    y_key = "high" if iv_rank >= iv_high_min else ("neutral" if iv_rank >= iv_low_max else "low")
    x_key = "high" if skew_score >= skew_high_min else ("balanced" if skew_score > skew_low_max else "low")
    return f"{y_key}_{x_key}"
