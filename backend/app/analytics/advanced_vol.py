from __future__ import annotations
import math
import statistics
from datetime import date
from typing import Any, Dict, List, Optional, Sequence
from ..config import settings
from ..models.dashboard import TickerSkewRecord
from .pricing import bsm_delta, bsm_greeks, bsm_price
from .quality import positive, finite_or_none
from .volatility_surface import verified_slices, direct_quality


def calculate_forward_volatility(
    iv_short: Optional[float],
    dte_short: Optional[int],
    iv_long: Optional[float],
    dte_long: Optional[int],
) -> Dict[str, Any]:
    """
    Computes 30D->90D (short->long) annualized forward implied volatility from
    two ATM implied volatilities using total variance additivity:
        sigma_fwd = sqrt( (sigma_long^2 * T_long - sigma_short^2 * T_short) / (T_long - T_short) )

    Returns strictly None for forward_vol if inputs are missing or if total variance
    is inverted (calendar arbitrage warning). Never fabricates or coerces to 0.
    """
    if (
        iv_short is None
        or iv_long is None
        or dte_short is None
        or dte_long is None
        or iv_short <= 0
        or iv_long <= 0
        or dte_short <= 0
        or dte_long <= dte_short
    ):
        return {
            "forward_vol": None,
            "forward_vol_pct": None,
            "forward_variance": None,
            "is_calendar_arb": False,
        }

    t1 = dte_short / 365.0
    t2 = dte_long / 365.0
    var1 = (iv_short ** 2) * t1
    var2 = (iv_long ** 2) * t2
    fwd_var = (var2 - var1) / (t2 - t1)

    if fwd_var <= 0 or not math.isfinite(fwd_var):
        return {
            "forward_vol": None,
            "forward_vol_pct": None,
            "forward_variance": round(float(fwd_var), 6) if math.isfinite(fwd_var) else None,
            "is_calendar_arb": True,
        }

    fwd_vol = math.sqrt(fwd_var)
    return {
        "forward_vol": round(fwd_vol, 6),
        "forward_vol_pct": round(fwd_vol * 100.0, 2),
        "forward_variance": round(fwd_var, 6),
        "is_calendar_arb": False,
    }


def calculate_earnings_implied_move(
    atm_iv: Optional[float],
    dte: Optional[int],
    iv_90d: Optional[float],
    term_dte: Optional[int],
    days_to_earnings: Optional[int],
) -> Optional[float]:
    """
    Extracts the single-event 1-sigma implied earnings move (%) when an upcoming earnings
    release falls strictly inside the near-term expiration (0 <= days_to_earnings <= dte)
    and a cleaner longer-dated volatility (iv_90d) is available to estimate baseline daily variance:
        sigma_base^2 = forward variance (dte -> term_dte)
        event_var    = max(0, atm_iv^2 * (dte/365) - sigma_base^2 * (dte/365))
        implied_move = sqrt(event_var) * 100

    Returns None (never fabricated) when earnings fall outside the 30D window or
    forward variance is unavailable/higher than front-month variance.
    """
    if (
        atm_iv is None
        or dte is None
        or days_to_earnings is None
        or atm_iv <= 0
        or dte <= 0
        or days_to_earnings < 0
        or days_to_earnings > dte
    ):
        return None

    fwd = calculate_forward_volatility(atm_iv, dte, iv_90d, term_dte)
    fwd_var = fwd.get("forward_variance")
    if fwd_var is None or fwd_var <= 0:
        return None

    t_near = dte / 365.0
    total_near_var = (atm_iv ** 2) * t_near
    baseline_var = fwd_var * t_near
    event_var = total_near_var - baseline_var
    if event_var <= 0 or not math.isfinite(event_var):
        return None

    return round(math.sqrt(event_var) * 100.0, 2)


def estimate_risk_neutral_tail_probs(
    spot: Optional[float],
    forward: Optional[float],
    r: Optional[float],
    q: Optional[float],
    dte: Optional[int],
    smile_points: Sequence[Any],
) -> Dict[str, Any]:
    """
    Estimates local BSM risk-neutral tail probabilities and implied probability density
    (Implied PDF) from a ticker's volatility smile using the Breeden-Litzenberger identity:
        f_Q(K) = e^{rT} * d^2 C(K) / dK^2

    Requires at least 5 distinct valid smile strikes so curvature is grounded in real quotes;
    otherwise returns strictly None values (never fabricated).
    """
    empty = {
        "prob_down_10pct": None,
        "prob_down_20pct": None,
        "prob_up_10pct": None,
        "prob_up_20pct": None,
        "expected_tail_skew": None,
        "pdf_points": [],
        "method": "local_bsm_breeden_litzenberger",
        "valid": False,
    }
    import numpy as np
    from scipy.special import ndtr
    from scipy.interpolate import PchipInterpolator

    def invalid(reason):
        return {**empty, "diagnostic": reason}

    if (not all(v is not None and math.isfinite(v) for v in (spot, dte, r))
            or spot <= 0 or dte <= 0 or (q is not None and not math.isfinite(q))
            or (forward is not None and (not math.isfinite(forward) or forward <= 0))
            or (q is None and forward is None)):
        return invalid("invalid_input")
    T = dte / 365.0
    carry = q if q is not None else r - (math.log(forward) - math.log(spot)) / T
    if not math.isfinite((r - carry) * T):
        return invalid("invalid_input")

    nodes = {}
    for point in smile_points or []:
        get = point.get if isinstance(point, dict) else lambda k: getattr(point, k, None)
        try:
            strike, iv = float(get("strike")), float(get("iv"))
        except (TypeError, ValueError):
            continue
        x = strike / spot
        if math.isfinite(x) and x > 0 and settings.TAIL_MIN_IV <= iv <= settings.TAIL_MAX_IV:
            nodes.setdefault(x, []).append(iv)
    if len(nodes) < settings.TAIL_MIN_STRIKES:
        return invalid("insufficient_strikes")

    xs = sorted(nodes)
    log_x = np.log(xs)
    ivs = [statistics.mean(nodes[x]) for x in xs]
    try:
        fit = PchipInterpolator(log_x, ivs, extrapolate=False)
        derivative = fit.derivative()
    except (ValueError, FloatingPointError):
        return invalid("invalid_smile")

    # C/S is a function of x=K/S. Differentiate the fitted call, including
    # the vega term: F(x)=1+exp(rT)*d(C/S)/dx=Phi(-d2)+phi(d2)*sqrt(T)*dIV/dlog(x).
    # Exact digital evaluations include partial intervals and both outside tails.
    sqrt_t = math.sqrt(T)

    def cdf(x):
        m = np.log(x)
        fitted = np.clip(m, log_x[0], log_x[-1])
        # Shape-preserving interpolation keeps local slopes instead of replacing
        # the observed smile by one global polynomial. Taper the wing tangent
        # smoothly to zero so a hard extrapolation cutoff cannot create an atom.
        width = settings.TAIL_LOG_WING_EXTENSION
        wing = np.tanh((m - fitted) / width)
        iv = fit(fitted) + derivative(fitted) * width * wing
        slope = derivative(fitted) * (1 - wing**2)
        if not np.isfinite(iv).all() or np.any(iv <= 0):
            return None
        d2 = ((r - carry - .5 * iv**2) * T - m) / (iv * sqrt_t)
        return ndtr(-d2) + np.exp(-.5 * d2**2) / math.sqrt(2 * math.pi) * sqrt_t * slope

    centers = np.arange(-35, 36)
    left, right = (centers + 99.5) / 100, (centers + 100.5) / 100
    targets = [.8, .9, 1.1, 1.2]
    # Include smile knots, exact thresholds and bin edges in the monotonicity audit.
    grid = np.unique(np.concatenate((np.linspace(.55, 1.55, 501), xs, left, right, targets)))
    values = cdf(grid)
    if values is None or not np.isfinite(values).all():
        return invalid("invalid_smile")
    tol = settings.TAIL_MASS_TOLERANCE
    # The first/last terms are the outside masses. Interior bins telescope.
    masses = np.diff(np.r_[0., values, 1.])
    if values.min() < -tol or values.max() > 1 + tol or abs(masses.sum() - 1.) > tol:
        return invalid("invalid_probability_mass")
    if -masses[masses < 0].sum() > tol:
        return invalid("non_convex_smile")
    values = np.maximum.accumulate(np.clip(values, 0., 1.))
    down20, down10, f110, f120 = values[np.searchsorted(grid, targets)]
    up10, up20 = 1 - f110, 1 - f120
    bins = values[np.searchsorted(grid, right)] - values[np.searchsorted(grid, left)]
    return {
        "prob_down_10pct": round(float(down10) * 100, 2),
        "prob_down_20pct": round(float(down20) * 100, 2),
        "prob_up_10pct": round(float(up10) * 100, 2),
        "prob_up_20pct": round(float(up20) * 100, 2),
        "expected_tail_skew": round(float(down10 - up10) * 100, 2),
        "pdf_points": [
            {"return_pct": int(center), "strike": round(spot * (1 + int(center)/100), 2),
             "density": round(float(mass), 4)} for center, mass in zip(centers, bins)
        ],
        "method": empty["method"], "valid": True, "diagnostic": None,
    }


def calculate_implied_correlation_and_dispersion(
    index_iv: Optional[float],
    constituent_ivs: Sequence[float],
    index_skew_vol: Optional[float] = None,
    constituent_skews_vol: Optional[Sequence[float]] = None,
) -> Dict[str, Any]:
    """
    Computes exact equal-weight implied average pairwise correlation proxy and volatility dispersion:
      For N equal-weight constituents with volatilities sigma_i and common correlation rho:
        sigma_idx^2 = (1/N^2) * sum(sigma_i^2) + (rho / N^2) * sum_{i!=j}(sigma_i * sigma_j)
        => rho_imp = (N^2 * sigma_idx^2 - sum(sigma_i^2)) / ( (sum(sigma_i))^2 - sum(sigma_i^2) )

    Also returns IV Dispersion (median constituent IV - index IV, in vol points) and
    Skew Dispersion (median constituent raw skew - index raw skew, in vol points).
    """
    valid_ivs = [float(v) for v in constituent_ivs if positive(v)]
    n = len(valid_ivs)
    lower = -1 / (n - 1) if n >= 3 else None
    out = dict(
        implied_correlation=None, implied_correlation_pct=None, implied_correlation_raw=None,
        correlation_status="insufficient_data", correlation_lower_bound=lower,
        correlation_reason="missing_index_iv" if index_iv is None else "too_few_constituents",
        constituent_count=n, dispersion_vol_points=None, mean_constituent_iv_pct=None,
        median_constituent_iv_pct=None, index_iv_pct=None, iv_ratio=None, skew_dispersion_vol=None,
    )
    if index_iv is None:
        return out
    if not positive(index_iv) or not math.isfinite(index_iv * 100):
        out.update(correlation_status="invalid_input", correlation_reason="invalid_index_iv")
        return out
    out["index_iv_pct"] = round(index_iv * 100, 2)
    if n < 3:
        return out

    med_iv = statistics.median(valid_ivs)
    total = sum(valid_ivs)
    out.update(
        dispersion_vol_points=finite_or_none(round((med_iv - index_iv) * 100, 2)),
        mean_constituent_iv_pct=finite_or_none(round(total / n * 100, 2)),
        median_constituent_iv_pct=finite_or_none(round(med_iv * 100, 2)),
        iv_ratio=finite_or_none(round(med_iv / index_iv, 3)),
    )
    if finite_or_none(index_skew_vol) is not None and constituent_skews_vol:
        skews = [v for v in constituent_skews_vol if finite_or_none(v) is not None]
        if skews:
            out["skew_dispersion_vol"] = finite_or_none(round(statistics.median(skews) - index_skew_vol, 2))

    squares = sum(v*v for v in valid_ivs)
    denom = total*total - squares
    if not positive(denom):
        out.update(correlation_status="invalid_input", correlation_reason="degenerate_denominator")
        return out
    raw = (n*n * (index_iv*index_iv) - squares) / denom
    if not math.isfinite(raw):
        out.update(correlation_status="invalid_input", correlation_reason="nonfinite_correlation")
        return out
    out["implied_correlation_raw"] = raw
    # Roundoff allowance in decimal rho units, never a display-rounding tolerance.
    eps = 1e-12
    if not lower - eps <= raw <= 1 + eps:
        out.update(correlation_status="infeasible", correlation_reason="outside_equicorrelation_bounds")
        return out
    rho = min(1., max(lower, raw))
    out.update(correlation_status="valid", correlation_reason=None,
               implied_correlation=round(rho, 4), implied_correlation_pct=round(rho * 100, 1))
    return out


class StrategyUnavailable(ValueError):
    def __init__(self, code, **context):
        super().__init__(code)
        self.detail = {"code": code, **context}


def _expiry_days(as_of, expiry, stated_days, *, far=False):
    try:
        days = (date.fromisoformat(expiry) - as_of).days
    except (TypeError, ValueError):
        days = None
    lo, hi = ((settings.TERM_MIN_DTE, settings.TERM_MAX_DTE) if far
              else (settings.MIN_DTE, settings.MAX_DTE))
    if days is None or not lo <= days <= hi or (stated_days is not None and days != stated_days):
        raise StrategyUnavailable("invalid_expiration", leg="far" if far else "front",
                                  expiration=expiry, dte=stated_days, actual_dte=days, window=[lo, hi])
    return days


def _quoted_leg(record, chain, exact, side, target, quantity, label, days, strike=None):
    candidates = []
    for (k, kind), (spread, mid, iv, bid, ask) in exact.items():
        if kind != side or (strike is not None and k != strike):
            continue
        delta = bsm_delta(record.underlying_price, k, days / 365, chain.rate, chain.carry, iv, kind)
        distance = abs(delta - target) if target is not None else abs(k - chain.forward)
        candidates.append((distance, spread, k, delta, mid, iv, bid, ask))
    context = dict(leg=label, option_type=side, target_delta=target, expiration=chain.expiration, dte=days)
    if not candidates:
        raise StrategyUnavailable("no_valid_quote", **context)
    distance, _, k, delta, mid, iv, bid, ask = min(candidates)
    if target is not None and distance > settings.MAX_DELTA_DISTANCE:
        raise StrategyUnavailable("delta_too_far", **context, actual_delta=delta, distance=distance,
                                  max_distance=settings.MAX_DELTA_DISTANCE)
    quality = direct_quality(record, chain, k, kind=side)
    return dict(option_type=side, strike=k, quantity=quantity, label=label, dte=days,
                expiration=chain.expiration, target_delta=target, actual_delta=delta,
                entry_price=mid, bid=bid, ask=ask, iv=iv, rate=chain.rate, carry=chain.carry,
                forward=chain.forward, quote_quality=quality, price_source="quote_midpoint",
                iv_source="local_bsm", mark_method="market_quote",
                warnings=[quality] if quality.startswith("legacy_") else [])


def _calendar_legs(record, as_of, front, near_days, slices, expiries):
    chain, exact = front
    near = {k for k, side in exact if side == "put"}
    if not near:
        raise StrategyUnavailable("no_valid_quote", leg="front", option_type="put", expiration=chain.expiration)
    choices = []
    invalid = None
    has_quotes = False
    eligible = []
    for expiry in sorted(expiries):
        try:
            days = _expiry_days(as_of, expiry, record.term_dte, far=True)
        except StrategyUnavailable as exc:
            invalid = exc
            continue
        if days <= near_days:
            invalid = StrategyUnavailable("invalid_expiration", leg="far", expiration=expiry, dte=days)
            continue
        eligible.append(expiry)
        if expiry not in slices:
            continue
        _, far_exact = slices[expiry]
        far = {k for k, side in far_exact if side == "put"}
        has_quotes |= bool(far)
        for k in near & far:
            spread = exact[k, "put"][0] + far_exact[k, "put"][0]
            choices.append((abs(k - chain.forward), abs(days - settings.TERM_TARGET_DTE), spread, k, days, expiry))
    if not eligible and invalid:
        raise invalid
    if not choices:
        raise StrategyUnavailable("no_common_strike" if has_quotes else "no_valid_quote",
                                  leg="far", option_type="put", front_expiration=chain.expiration,
                                  expirations=eligible)
    _, _, _, k, days, expiry = min(choices)
    long_leg = _quoted_leg(record, *slices[expiry], "put", None, 1, f"Long {days}D ATM Put", days, k)
    if record.term_expiration is None or record.term_dte is None or record.iv_90d is None:
        long_leg["warnings"].append("term_from_verified_chain")
    return [_quoted_leg(record, *front, "put", None, -1, f"Short {near_days}D ATM Put", near_days, k),
            long_leg]


def build_strategy_template(template_id: str, record: TickerSkewRecord) -> List[Dict[str, Any]]:
    """Select individual contracts. Research IV anchors never supply a trade price or strike."""
    tid = template_id.lower()
    if tid not in {"put_spread", "put_backspread", "risk_reversal", "short_strangle",
                   "iron_condor", "calendar_spread"}:
        raise StrategyUnavailable("unknown_template", template_id=template_id)
    as_of = date.fromisoformat(record.valuation_date)
    days = _expiry_days(as_of, record.expiration, record.dte)
    need_call = tid in {"risk_reversal", "short_strangle", "iron_condor"}
    far_expiries = set()
    if tid == "calendar_spread":
        far_expiries = ({record.term_expiration} if record.term_expiration else
                        {c.expiration for c in record.chains if c.expiration != record.expiration})
        if not far_expiries:
            raise StrategyUnavailable("missing_term_structure", leg="far", option_type="put",
                                      front_expiration=record.expiration,
                                      window=[settings.TERM_MIN_DTE, settings.TERM_MAX_DTE])
    expirations = {record.expiration} | far_expiries
    slices = {}
    for _, chain, _, exact in verified_slices(record, as_of, expirations=expirations,
                                               sides=None if need_call else {"put"}):
        # Multiple slices for one date must have consistent pricing inputs.
        if chain.expiration in slices:
            prior, quotes = slices[chain.expiration]
            if (prior.forward, prior.rate, prior.carry) != (chain.forward, chain.rate, chain.carry):
                raise StrategyUnavailable("inconsistent_chain", expiration=chain.expiration)
            for key, candidate in exact.items():
                quotes[key] = min(candidate, quotes.get(key, candidate))
        else:
            slices[chain.expiration] = chain, exact
    if record.expiration not in slices:
        raise StrategyUnavailable("no_valid_quote", leg="front", expiration=record.expiration, dte=days)
    front = slices[record.expiration]
    if tid == "calendar_spread":
        return _calendar_legs(record, as_of, front, days, slices, far_expiries)

    def leg(side, target, qty):
        name = "ATM" if target is None else f"{abs(target)*100:g}Δ"
        label = f"{'Long' if qty > 0 else 'Short'} {name} {side.title()}"
        return _quoted_leg(record, *front, side, target, qty, label, days)

    p, c = settings.TARGET_PUT_DELTA, settings.TARGET_CALL_DELTA
    if not need_call:
        back = tid == "put_backspread"
        legs = [leg("put", None, -1 if back else 1), leg("put", p, 2 if back else -1)]
        ordered = legs[::-1]
    else:
        legs = [leg("put", p, -1), leg("call", c, 1 if tid == "risk_reversal" else -1)]
        if tid == "iron_condor":
            legs = [leg("put", settings.TARGET_PUT_WING_DELTA, 1), *legs,
                    leg("call", settings.TARGET_CALL_WING_DELTA, 1)]
        ordered = legs
    if any(a["strike"] >= b["strike"] for a, b in zip(ordered, ordered[1:])):
        raise StrategyUnavailable("invalid_strike_order", expiration=record.expiration,
                                  legs=[(x["label"], x["strike"]) for x in ordered])
    return legs


def evaluate_option_strategy(
    spot: float,
    r: float,
    q: float,
    legs: List[Dict[str, Any]],
    spot_shocks_pct: Sequence[float] = (-20, -15, -10, -5, 0, 5, 10, 15, 20),
    iv_shocks_vol: Sequence[float] = (-10, -5, 0, 5, 10),
    days_elapsed: int = 0,
    contract_multiplier: int = 100,
) -> Dict[str, Any]:
    """
    Evaluates a multi-leg option structure via local BSM pricing:
      - Net entry premium (debit > 0, credit < 0) per share and per contract ($100x)
      - Aggregated local BSM Greeks (Delta, Gamma, Vega, Theta, Vanna, Volga)
      - 2D Scenario P&L Matrix across Spot Shocks (%) x IV Shocks (vol points) after `days_elapsed`
      - Expiry P&L curve & approximate breakeven prices
    """
    if spot <= 0 or not legs:
        return {"error": "Invalid spot or empty strategy legs."}

    normalized_legs = []
    net_entry_per_share = 0.0
    agg_greeks = {"delta": 0.0, "gamma": 0.0, "vega": 0.0, "theta": 0.0, "vanna": 0.0, "volga": 0.0}
    min_dte = min(int(l["dte"]) for l in legs)

    for leg in legs:
        opt_type = str(leg["option_type"]).lower()
        k = float(leg["strike"])
        qty = float(leg["quantity"])
        iv = float(leg["iv"])
        leg_dte = int(leg["dte"])
        T = leg_dte / 365.0
        rate, carry = leg.get("rate", r), leg.get("carry", q)
        g = bsm_greeks(spot, k, T, rate, carry, iv, opt_type, full_precision=True)
        entry_px = float(leg.get("entry_price") if leg.get("entry_price") is not None else g["price"])
        net_entry_per_share += qty * entry_px

        for gk in agg_greeks:
            agg_greeks[gk] += qty * g[gk]

        normalized_legs.append(
            {
                **leg,
                "rate": rate, "carry": carry,
                "actual_delta": g["delta"], "model_price": g["price"],
                "option_type": opt_type,
                "strike": k,
                "quantity": qty,
                "iv": iv,
                "dte": leg_dte,
                "entry_price": entry_px,
                "label": leg.get("label") or f"{'Long' if qty > 0 else 'Short'} {abs(qty):g}x {k:g}{opt_type[0].upper()}",
                "greeks": g,
            }
        )

    # 2D P&L matrix (USD per 1x strategy unit = contract_multiplier)
    elapsed = max(0, min(int(days_elapsed), min_dte))
    matrix_rows: List[Dict[str, Any]] = []
    for iv_sh in iv_shocks_vol:
        row_cells = []
        for sp_sh in spot_shocks_pct:
            s_new = max(0.01, spot * (1.0 + sp_sh / 100.0))
            val_per_share = 0.0
            for nl in normalized_legs:
                rem_dte = max(0, nl["dte"] - elapsed)
                iv_new = nl["iv"] if iv_sh == 0 else max(0.02, nl["iv"] + iv_sh / 100.0)
                px_new = bsm_price(s_new, nl["strike"], rem_dte / 365.0, nl["rate"], nl["carry"], iv_new, nl["option_type"])
                val_per_share += nl["quantity"] * px_new
            pnl_usd = (val_per_share - net_entry_per_share) * contract_multiplier
            row_cells.append(
                {
                    "spot_shock_pct": float(sp_sh),
                    "spot_price": round(s_new, 2),
                    "pnl_usd": round(pnl_usd, 2),
                }
            )
        matrix_rows.append({"iv_shock_vol": float(iv_sh), "cells": row_cells})

    # Expiry payoff profile (at earliest leg expiration) & breakevens
    payoff_curve = []
    breakevens = []
    prev_s: Optional[float] = None
    prev_pnl: Optional[float] = None
    grid_n = 81
    for i in range(grid_n):
        sh_pct = -35.0 + (70.0 * i / (grid_n - 1))
        s_val = max(0.01, spot * (1.0 + sh_pct / 100.0))
        val_exp = 0.0
        val_now_t = 0.0
        for nl in normalized_legs:
            rem_at_front_exp = max(0, nl["dte"] - min_dte)
            val_exp += nl["quantity"] * bsm_price(
                s_val, nl["strike"], rem_at_front_exp / 365.0, nl["rate"], nl["carry"], nl["iv"], nl["option_type"]
            )
            rem_elapsed = max(0, nl["dte"] - elapsed)
            val_now_t += nl["quantity"] * bsm_price(
                s_val, nl["strike"], rem_elapsed / 365.0, nl["rate"], nl["carry"], nl["iv"], nl["option_type"]
            )
        pnl_exp = (val_exp - net_entry_per_share) * contract_multiplier
        pnl_t = (val_now_t - net_entry_per_share) * contract_multiplier
        if i % 2 == 0:
            payoff_curve.append(
                {
                    "spot": round(s_val, 2),
                    "spot_pct": round(sh_pct, 1),
                    "pnl_expiry_usd": round(pnl_exp, 2),
                    "pnl_t_usd": round(pnl_t, 2),
                }
            )
        if prev_s is not None and prev_pnl is not None:
            if (prev_pnl <= 0 < pnl_exp) or (prev_pnl >= 0 > pnl_exp):
                frac = abs(prev_pnl) / max(abs(prev_pnl) + abs(pnl_exp), 1e-9)
                be = prev_s + frac * (s_val - prev_s)
                breakevens.append(round(be, 2))
        prev_s, prev_pnl = s_val, pnl_exp

    exp_pnls = [p["pnl_expiry_usd"] for p in payoff_curve]
    return {
        "spot": round(spot, 2),
        "days_elapsed": elapsed,
        "front_dte": min_dte,
        "contract_multiplier": contract_multiplier,
        "net_entry_per_share": net_entry_per_share,
        "net_entry_usd": round(net_entry_per_share * contract_multiplier, 2),
        "is_credit": net_entry_per_share < 0,
        "greeks": {k: round(v, 4) for k, v in agg_greeks.items()},
        "greeks_position": {
            "delta_dollars": round(agg_greeks["delta"] * contract_multiplier * spot, 2),
            "gamma_1pct_usd": round(0.5 * agg_greeks["gamma"] * ((spot * 0.01) ** 2) * contract_multiplier, 2),
            "vega_usd": round(agg_greeks["vega"] * contract_multiplier, 2),
            "theta_daily_usd": round(agg_greeks["theta"] * contract_multiplier, 2),
        },
        "max_profit_grid_usd": round(max(exp_pnls), 2) if exp_pnls else None,
        "max_loss_grid_usd": round(min(exp_pnls), 2) if exp_pnls else None,
        "breakevens": breakevens[:4],
        "legs": normalized_legs,
        "spot_shocks_pct": [float(x) for x in spot_shocks_pct],
        "iv_shocks_vol": [float(x) for x in iv_shocks_vol],
        "pnl_matrix": matrix_rows,
        "payoff_curve": payoff_curve,
        "method": "local_bsm",
    }
