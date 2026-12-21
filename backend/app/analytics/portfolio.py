"""Local portfolio valuation using only observed inputs and aligned return intervals."""
from __future__ import annotations

import math
import statistics
from datetime import date

from .market_calendar import is_us_equity_trading_day
from .pricing import bsm_greeks, year_fraction
from .quality import positive, rate_available, carry_available, lag_day
from ..config import settings


def aligned_returns(prices):
    return {d: math.log(px / prices[prior]) for d, px in prices.items()
            if positive(px) and is_us_equity_trading_day(date.fromisoformat(d))
            and positive(prices.get(prior := lag_day(d, 1)))}


def beta_and_corr(xs, ys):
    if len(xs) != len(ys) or len(xs) < settings.PORTFOLIO_MIN_RETURNS:
        return None, None
    sx, sy = statistics.stdev(xs), statistics.stdev(ys)
    if min(sx, sy) <= 1e-12:
        return None, None
    cov = statistics.covariance(xs, ys)
    return cov / sy**2, min(1.0, max(-1.0, cov / (sx * sy)))


def empirical_beta(sym, benchmark, returns):
    a, b = returns.get(sym, {}), returns.get(benchmark, {})
    days = sorted(a.keys() & b.keys())
    beta, _ = beta_and_corr([a[d] for d in days], [b[d] for d in days])
    return beta, len(days)


def portfolio_sigma(risk, returns):
    # A common panel keeps the implied covariance matrix positive semidefinite.
    nonzero = {s: r for s, r in risk.items() if r != 0}
    if len(nonzero) <= 1:
        return abs(sum(nonzero.values())), None
    days = sorted(set.intersection(*(set(returns.get(s, {})) for s in nonzero)))
    if len(days) < settings.PORTFOLIO_MIN_RETURNS:
        return None, len(days)
    standardized = []
    for sym, weight in nonzero.items():
        values = [returns[sym][d] for d in days]
        mean, sd = statistics.fmean(values), statistics.stdev(values)
        if sd <= 1e-12:
            return None, len(days)
        standardized.append([weight * (v - mean) / sd for v in values])
    return statistics.stdev([math.fsum(row) for row in zip(*standardized)]), len(days)


def mark_position(pos, rec, as_of):
    fields = dict.fromkeys(("mark_price", "market_value_usd", "unrealized_pnl_usd", "delta_usd",
                            "gamma_1pct_usd", "vega_usd", "theta_daily_usd"))
    errors = []
    spot = rec.underlying_price if rec and positive(rec.underlying_price) else None
    if spot is None:
        errors.append("missing_spot")
    if pos.asset_type == "stock":
        fields.update(gamma_1pct_usd=0.0, vega_usd=0.0, theta_daily_usd=0.0)
        if spot is not None:
            fields.update(mark_price=spot, market_value_usd=pos.quantity * spot, delta_usd=pos.quantity * spot)
        multiplier = 1
    else:
        multiplier = 100
        if pos.option_type not in ("put", "call") or not positive(pos.strike):
            errors.append("invalid_contract")
        try:
            expiration = date.fromisoformat(pos.expiration)
            if as_of is None:
                errors.append("no_snapshot")
            elif expiration <= as_of:
                errors.append("expired")
        except (TypeError, ValueError):
            errors.append("invalid_expiration")
        if not rec or rec.status != "valid" or not positive(rec.atm_iv):
            errors.append("missing_iv")
        if not rate_available(rec):
            errors.append("missing_rate")
        if not carry_available(rec):
            errors.append("missing_carry")
        if not errors:
            t = year_fraction(as_of, expiration)
            g = bsm_greeks(spot, pos.strike, t, rec.risk_free_rate, rec.implied_carry, rec.atm_iv, pos.option_type)
            units = pos.quantity * multiplier
            fields.update(mark_price=g["price"], market_value_usd=units * g["price"],
                          delta_usd=units * g["delta"] * spot, gamma_1pct_usd=.5 * units * g["gamma"] * (.01 * spot)**2,
                          vega_usd=units * g["vega"], theta_daily_usd=units * g["theta"])
    if fields["mark_price"] is not None and pos.avg_cost is not None:
        fields["unrealized_pnl_usd"] = (fields["mark_price"] - pos.avg_cost) * pos.quantity * multiplier
    return fields, errors


def tail_hedge(rec, beta_delta, gross, as_of):
    if beta_delta is None:
        return None, "incomplete_beta_delta"
    if beta_delta <= 0:
        return None, "no_long_beta"
    if not rec or rec.status != "valid" or not positive(rec.underlying_price):
        return None, "missing_benchmark"
    if not rate_available(rec) or not carry_available(rec):
        return None, "missing_benchmark_inputs"
    try:
        expiry = date.fromisoformat(rec.expiration)
    except (TypeError, ValueError):
        return None, "invalid_expiration"
    if not as_of or expiry <= as_of or (expiry - as_of).days != rec.dte:
        return None, "invalid_expiration"
    contracts = rec.put_contract_details.source_contracts if rec.put_contract_details else []
    puts = [p for p in contracts if p.option_type == "put" and positive(p.strike) and positive(p.iv)
            and -1 <= p.delta < 0 and 0 <= p.bid <= p.mid <= p.ask and p.mid >= settings.MIN_OPTION_MID
            and (p.ask - p.bid) <= settings.MAX_RELATIVE_SPREAD * p.mid]
    if not puts:
        return None, "missing_put_quote"
    p = min(puts, key=lambda c: abs(c.delta - settings.TARGET_PUT_DELTA))
    spot, rate, q = rec.underlying_price, rec.risk_free_rate, rec.implied_carry
    g = bsm_greeks(spot, p.strike, year_fraction(as_of, expiry), rate, q, p.iv, "put")
    size = -g["delta"] * 100 * spot
    if size <= 0 or not positive(g["price"]):
        return None, "missing_put_quote"
    full, tail = math.ceil(beta_delta / size), math.ceil(beta_delta * .35 / size)
    cost = tail * 100 * g["price"]
    gain = None
    if rec.dte > 5:
        shocked = bsm_greeks(.90 * spot, p.strike, (rec.dte - 5) / 365, rate, q, p.iv + .06, "put")
        gain = round(tail * 100 * (shocked["price"] - g["price"]), 2)
    return dict(benchmark=rec.symbol, benchmark_spot=round(spot, 2), expiration=rec.expiration,
                dte=rec.dte, put_25d_strike=p.strike, put_25d_iv_pct=round(p.iv * 100, 2),
                est_put_price=round(g["price"], 2), put_delta=g["delta"], contracts_tail_35pct=tail,
                cost_tail_35pct_usd=round(cost, 2), cost_pct_of_exposure=round(cost / gross * 100, 2) if gross else None,
                contracts_full_delta=full, est_gain_on_10pct_crash_usd=gain, method="local_bsm"), None
