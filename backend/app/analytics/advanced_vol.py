from __future__ import annotations
import math
import statistics
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple
from .pricing import bsm_greeks, bsm_price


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
    if spot is None or spot <= 0 or dte is None or dte <= 0 or not smile_points:
        return empty

    pts: List[Tuple[float, float]] = []
    seen_k: Dict[float, List[float]] = {}
    for p in smile_points:
        k = getattr(p, "strike", None) if not isinstance(p, dict) else p.get("strike")
        iv = getattr(p, "iv", None) if not isinstance(p, dict) else p.get("iv")
        if k is not None and iv is not None and float(k) > 0 and 0.01 <= float(iv) <= 5.0:
            seen_k.setdefault(round(float(k), 4), []).append(float(iv))

    for k, ivs in sorted(seen_k.items()):
        pts.append((k, sum(ivs) / len(ivs)))

    if len(pts) < 5:
        return empty

    T = dte / 365.0
    if r is None or (q is None and (forward is None or forward <= 0)):
        return empty
    rf = float(r)
    carry = float(q) if q is not None else rf - math.log(forward / spot) / T

    ks = [p[0] for p in pts]
    ivs = [p[1] for p in pts]

    # Fit smooth quadratic smile in log-moneyness x = ln(K / S) clamped to observed wings
    import numpy as np

    log_m = np.array([math.log(k / spot) for k in ks], dtype=float)
    iv_arr = np.array(ivs, dtype=float)
    deg = 2 if len(pts) >= 5 else 1
    try:
        coeffs = np.polyfit(log_m, iv_arr, deg)
    except Exception:
        return empty

    min_lm = float(log_m.min())
    max_lm = float(log_m.max())
    min_iv = max(0.03, float(iv_arr.min()) * 0.75)
    max_iv = min(5.0, float(iv_arr.max()) * 1.45)

    def _interp_iv(strike_val: float) -> float:
        lm = math.log(strike_val / spot)
        # Flat wing extrapolation beyond observed smile bounds to avoid wild polynomial blow-up
        lm_c = min(max(lm, min_lm - 0.08), max_lm + 0.08)
        v = float(np.polyval(coeffs, lm_c))
        return min(max(v, min_iv), max_iv)

    # Dense uniform strike grid covering [0.55*S, 1.55*S]
    n_grid = 161
    k_lo = max(0.05, spot * 0.55)
    k_hi = spot * 1.55
    grid = np.linspace(k_lo, k_hi, n_grid)
    dk = float(grid[1] - grid[0])

    calls = np.array(
        [bsm_price(spot, float(k), T, rf, carry, _interp_iv(float(k)), "call") for k in grid],
        dtype=float,
    )
    erT = math.exp(rf * T)

    # Second finite difference -> risk-neutral density; clip tiny numerical negatives to 0
    d2c = np.zeros(n_grid, dtype=float)
    d2c[1:-1] = (calls[2:] - 2.0 * calls[1:-1] + calls[:-2]) / (dk * dk)
    pdf = np.maximum(0.0, erT * d2c)
    # Boundary probability mass outside [k_lo, k_hi] via digital call slopes:
    # P(S_T < k_lo) = 1 + e^{rT} * dC/dK|_{k_lo},  P(S_T > k_hi) = -e^{rT} * dC/dK|_{k_hi}
    slope_lo = (calls[1] - calls[0]) / dk
    slope_hi = (calls[-1] - calls[-2]) / dk
    mass_below = min(max(1.0 + erT * slope_lo, 0.0), 0.5)
    mass_above = min(max(-erT * slope_hi, 0.0), 0.5)

    interior_mass = float(np.trapezoid(pdf, grid))
    if interior_mass <= 0.25 or not math.isfinite(interior_mass):
        return empty

    # Normalize total probability mass (interior + tails) to 1.0
    total_mass = interior_mass + mass_below + mass_above
    pdf_norm = pdf / total_mass
    mass_below_n = mass_below / total_mass
    mass_above_n = mass_above / total_mass

    def _prob_below(target_k: float) -> float:
        if target_k <= k_lo:
            return mass_below_n
        mask = grid <= target_k
        sub_g = grid[mask]
        sub_p = pdf_norm[mask]
        val = mass_below_n + (float(np.trapezoid(sub_p, sub_g)) if len(sub_g) >= 2 else 0.0)
        return min(max(val, 0.0), 1.0)

    def _prob_above(target_k: float) -> float:
        if target_k >= k_hi:
            return mass_above_n
        mask = grid >= target_k
        sub_g = grid[mask]
        sub_p = pdf_norm[mask]
        val = mass_above_n + (float(np.trapezoid(sub_p, sub_g)) if len(sub_g) >= 2 else 0.0)
        return min(max(val, 0.0), 1.0)

    p_dn_10 = round(_prob_below(spot * 0.90) * 100.0, 2)
    p_dn_20 = round(_prob_below(spot * 0.80) * 100.0, 2)
    p_up_10 = round(_prob_above(spot * 1.10) * 100.0, 2)
    p_up_20 = round(_prob_above(spot * 1.20) * 100.0, 2)

    # Compact 33-point PDF curve in return space (-30% to +30%) for frontend mini-chart
    pdf_points = []
    step_idx = max(1, (n_grid - 1) // 32)
    for idx in range(0, n_grid, step_idx):
        ret_pct = ((float(grid[idx]) / spot) - 1.0) * 100.0
        if -35.0 <= ret_pct <= 35.0:
            # Density per 1% return move = f(K) * (S / 100)
            dens_pct = float(pdf_norm[idx]) * (spot / 100.0)
            pdf_points.append(
                {
                    "return_pct": round(ret_pct, 1),
                    "strike": round(float(grid[idx]), 2),
                    "density": round(dens_pct, 4),
                }
            )

    return {
        "prob_down_10pct": p_dn_10,
        "prob_down_20pct": p_dn_20,
        "prob_up_10pct": p_up_10,
        "prob_up_20pct": p_up_20,
        "expected_tail_skew": round(p_dn_10 - p_up_10, 2),
        "pdf_points": pdf_points,
        "method": "local_bsm_breeden_litzenberger",
        "valid": True,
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
    valid_ivs = [float(v) for v in constituent_ivs if v is not None and v > 0 and math.isfinite(v)]
    if index_iv is None or index_iv <= 0 or len(valid_ivs) < 3:
        return {
            "implied_correlation": None,
            "implied_correlation_pct": None,
            "dispersion_vol_points": None,
            "mean_constituent_iv_pct": None,
            "median_constituent_iv_pct": None,
            "index_iv_pct": round(index_iv * 100.0, 2) if (index_iv and index_iv > 0) else None,
            "iv_ratio": None,
            "skew_dispersion_vol": None,
            "constituent_count": len(valid_ivs),
        }

    n = len(valid_ivs)
    sum_s = sum(valid_ivs)
    sum_s2 = sum(v * v for v in valid_ivs)
    denom = (sum_s * sum_s) - sum_s2

    rho: Optional[float] = None
    if denom > 1e-12:
        raw_rho = ((n * n) * (index_iv * index_iv) - sum_s2) / denom
        # Clamp strictly to mathematical correlation bounds [0.0, 1.0] for display while preserving precision
        rho = round(min(max(raw_rho, 0.0), 1.0), 4)

    med_iv = statistics.median(valid_ivs)
    mean_iv = sum_s / n
    disp_vol = round((med_iv - index_iv) * 100.0, 2)

    skew_disp: Optional[float] = None
    if index_skew_vol is not None and constituent_skews_vol:
        valid_sk = [float(x) for x in constituent_skews_vol if x is not None and math.isfinite(x)]
        if valid_sk:
            skew_disp = round(statistics.median(valid_sk) - float(index_skew_vol), 2)

    return {
        "implied_correlation": rho,
        "implied_correlation_pct": round(rho * 100.0, 1) if rho is not None else None,
        "dispersion_vol_points": disp_vol,
        "mean_constituent_iv_pct": round(mean_iv * 100.0, 2),
        "median_constituent_iv_pct": round(med_iv * 100.0, 2),
        "index_iv_pct": round(index_iv * 100.0, 2),
        "iv_ratio": round(med_iv / index_iv, 3) if index_iv > 0 else None,
        "skew_dispersion_vol": skew_disp,
        "constituent_count": n,
    }


def _strike_for_delta(
    spot: float,
    T: float,
    r: float,
    q: float,
    sigma: float,
    target_delta: float,
    option_type: Literal["call", "put"],
) -> float:
    """Analytical inverse BSM strike for a target delta (used when no exact bracket strike exists)."""
    from scipy.stats import norm

    if T <= 0 or sigma <= 0:
        return round(spot, 2)
    disc = math.exp(-q * T)
    if option_type == "call":
        p = min(max(target_delta / disc, 0.01), 0.99)
    else:
        p = min(max((target_delta / disc) + 1.0, 0.01), 0.99)
    d1 = float(norm.ppf(p))
    k = spot * math.exp((r - q + 0.5 * sigma * sigma) * T - d1 * sigma * math.sqrt(T))
    # Snap cleanly to realistic strike grid ($0.50 / $1 / $5)
    step = 5.0 if spot >= 200 else (1.0 if spot >= 25 else 0.5)
    return round(round(k / step) * step, 2)


def build_strategy_template(
    template_id: str,
    spot: float,
    r: float,
    q: float,
    dte: int,
    atm_iv: float,
    put_25d_iv: Optional[float] = None,
    call_25d_iv: Optional[float] = None,
    put_25d_strike: Optional[float] = None,
    call_25d_strike: Optional[float] = None,
    iv_90d: Optional[float] = None,
    term_dte: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Builds a canonical multi-leg option strategy template anchored on real EOD IV / strikes.
    Templates:
      - put_spread:        Long ATM/40D Put, Short 25D Put (Silent Tail Hedge / Downside Bias)
      - put_backspread:    Short 1x ATM Put, Long 2x 25D Put (Convex Crash Protection)
      - risk_reversal:     Short 25D Put, Long 25D Call (High Put Skew Monetization / Bullish)
      - short_strangle:    Short 25D Put, Short 25D Call (Rich VRP Vol Selling)
      - iron_condor:       Short 25D Put/Call + Long 10D Put/Call Wings (Defined-Risk VRP Sell)
      - calendar_spread:   Short 30D ATM Put, Long 90D ATM Put (Event Backwardation)
    """
    T = max(dte, 1) / 365.0
    p_iv = put_25d_iv if (put_25d_iv and put_25d_iv > 0) else atm_iv * 1.08
    c_iv = call_25d_iv if (call_25d_iv and call_25d_iv > 0) else atm_iv * 0.95
    step = 5.0 if spot >= 200 else (1.0 if spot >= 25 else 0.5)
    k_atm = round(round(spot / step) * step, 2)
    k_p25 = round(put_25d_strike, 2) if (put_25d_strike and put_25d_strike > 0) else _strike_for_delta(spot, T, r, q, p_iv, -0.25, "put")
    k_c25 = round(call_25d_strike, 2) if (call_25d_strike and call_25d_strike > 0) else _strike_for_delta(spot, T, r, q, c_iv, 0.25, "call")
    k_p10 = _strike_for_delta(spot, T, r, q, p_iv * 1.08, -0.10, "put")
    k_c10 = _strike_for_delta(spot, T, r, q, c_iv * 1.05, 0.10, "call")

    t_long = int(term_dte) if (term_dte and term_dte > dte) else max(dte + 60, 90)
    iv_long = iv_90d if (iv_90d and iv_90d > 0) else atm_iv * 0.92

    def _leg(opt_type: Literal["call", "put"], strike: float, qty: int, iv: float, leg_dte: int, label: str) -> Dict[str, Any]:
        px = bsm_price(spot, strike, leg_dte / 365.0, r, q, iv, opt_type)
        return {
            "option_type": opt_type,
            "strike": strike,
            "quantity": qty,
            "iv": round(iv, 4),
            "dte": leg_dte,
            "entry_price": round(px, 2),
            "label": label,
        }

    tid = template_id.lower()
    if tid == "put_spread":
        return [
            _leg("put", k_atm, 1, atm_iv, dte, "Long ATM Put"),
            _leg("put", k_p25, -1, p_iv, dte, "Short 25Δ Put"),
        ]
    if tid == "put_backspread":
        return [
            _leg("put", k_atm, -1, atm_iv, dte, "Short 1x ATM Put"),
            _leg("put", k_p25, 2, p_iv, dte, "Long 2x 25Δ Put"),
        ]
    if tid == "risk_reversal":
        return [
            _leg("put", k_p25, -1, p_iv, dte, "Short 25Δ Put"),
            _leg("call", k_c25, 1, c_iv, dte, "Long 25Δ Call"),
        ]
    if tid == "short_strangle":
        return [
            _leg("put", k_p25, -1, p_iv, dte, "Short 25Δ Put"),
            _leg("call", k_c25, -1, c_iv, dte, "Short 25Δ Call"),
        ]
    if tid == "iron_condor":
        return [
            _leg("put", k_p10, 1, p_iv * 1.08, dte, "Long 10Δ Put Wing"),
            _leg("put", k_p25, -1, p_iv, dte, "Short 25Δ Put"),
            _leg("call", k_c25, -1, c_iv, dte, "Short 25Δ Call"),
            _leg("call", k_c10, 1, c_iv * 1.05, dte, "Long 10Δ Call Wing"),
        ]
    if tid == "calendar_spread":
        return [
            _leg("put", k_atm, -1, atm_iv, dte, f"Short {dte}D ATM Put"),
            _leg("put", k_atm, 1, iv_long, t_long, f"Long {t_long}D ATM Put"),
        ]
    # Default fallback: Long 25Δ Put Tail Hedge
    return [_leg("put", k_p25, 1, p_iv, dte, "Long 25Δ Put")]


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
    min_dte = min(int(l.get("dte", 30)) for l in legs)

    for leg in legs:
        opt_type = str(leg["option_type"]).lower()
        k = float(leg["strike"])
        qty = float(leg["quantity"])
        iv = float(leg["iv"])
        leg_dte = max(1, int(leg.get("dte", 30)))
        T = leg_dte / 365.0
        g = bsm_greeks(spot, k, T, r, q, iv, opt_type)
        entry_px = float(leg.get("entry_price") if leg.get("entry_price") is not None else g["price"])
        net_entry_per_share += qty * entry_px

        for gk in agg_greeks:
            agg_greeks[gk] += qty * g[gk]

        normalized_legs.append(
            {
                "option_type": opt_type,
                "strike": k,
                "quantity": qty,
                "iv": round(iv, 4),
                "dte": leg_dte,
                "entry_price": round(entry_px, 2),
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
                iv_new = max(0.02, nl["iv"] + iv_sh / 100.0)
                px_new = bsm_price(s_new, nl["strike"], rem_dte / 365.0, r, q, iv_new, nl["option_type"])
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
                s_val, nl["strike"], rem_at_front_exp / 365.0, r, q, nl["iv"], nl["option_type"]
            )
            rem_elapsed = max(0, nl["dte"] - elapsed)
            val_now_t += nl["quantity"] * bsm_price(
                s_val, nl["strike"], rem_elapsed / 365.0, r, q, nl["iv"], nl["option_type"]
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
        "net_entry_per_share": round(net_entry_per_share, 2),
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
