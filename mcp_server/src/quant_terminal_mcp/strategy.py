"""Strict strategy evidence. No user scenarios or repricing in the adapter."""

from math import isclose
from typing import Literal

from pydantic import Field

from . import inputs as i
from .client import Response
from .errors import require
from .schemas import Record, result


class Greeks(Record):
    delta: float
    gamma: float
    vega: float
    theta: float
    vanna: float
    volga: float


class PositionGreeks(Record):
    delta_dollars: float
    gamma_1pct_usd: float
    vega_usd: float
    theta_daily_usd: float


class Leg(Record):
    option_type: Literal["call", "put"]
    side: Literal["buy", "sell"]
    quantity: int
    strike: float
    expiration: i.Day
    dte: int
    bid: float
    ask: float
    entry_price: float
    price_source: Literal["quote_midpoint"]
    iv: float
    iv_source: Literal["local_bsm"]
    mark_method: Literal["market_quote"]
    quote_quality: Literal["filtered_nbbo_local_bsm", "legacy_verified_quotes", "legacy_single_contract_wing"]
    target_delta: float | None
    actual_delta: float
    greeks: Greeks
    model_price: float
    rate: float
    forward: float
    carry: float
    forward_sample_count: int | None = None
    warnings: list[str]


class StrategyData(Record):
    symbol: i.Symbol
    template_id: i.Template
    valuation_date: i.Day
    mode: Literal["strict"]
    spot: float
    front_dte: int
    days_elapsed: int
    legs: list[Leg]
    net_entry_per_share: float
    net_entry_usd: float
    is_credit: bool
    contract_multiplier: int
    greeks: Greeks
    greeks_position: PositionGreeks
    breakevens_exact: list[float]
    zero_intervals: list[list[float]]
    max_profit_grid_usd: float
    max_loss_grid_usd: float
    grid_spot_min: float
    grid_spot_max: float


class GridPoint(Record):
    spot: float = Field(gt=0)


def strategy(q: i.Strategy, r: Response):
    raw = r.body
    require(
        raw["mode"] == "strict"
        and raw["symbol"] == q.symbol
        and raw["template_id"] == q.template_id
        and (q.valuation_date is None or raw["valuation_date"] == q.valuation_date)
        and "data_label" in raw,
        "SOURCE_MISMATCH",
    )
    require(len(raw["legs"]) == (4 if q.template_id == "iron_condor" else 2))
    legs = []
    for item in raw["legs"]:
        n = item["quantity"]
        require(type(n) in (int, float) and n in (-1, 1, 2))
        warnings = [
            w
            for w in item["warnings"]
            if w in ("term_from_verified_chain", "legacy_verified_quotes", "legacy_single_contract_wing")
        ]
        leg = Leg.model_validate(
            {**item, "quantity": int(n), "side": "buy" if n > 0 else "sell", "warnings": warnings}
        )
        require(0 <= leg.bid <= leg.ask and leg.ask > 0 and isclose(leg.entry_price, (leg.bid + leg.ask) / 2))
        legs.append(leg)
    spots = [GridPoint.model_validate(p).spot for p in raw["payoff_curve"]]
    require(bool(spots))
    data = StrategyData.model_validate(
        {**raw, "legs": legs, "grid_spot_min": min(spots), "grid_spot_max": max(spots)}
    )
    warnings = [
        "Positive net entry is a debit. Negative is a credit. Midpoints do not guarantee execution.",
        "Signed expiry P&L extrema apply only inside the displayed spot grid. Global loss can exceed it or be unlimited.",
    ]
    if q.template_id == "calendar_spread":
        require(legs[0].expiration != legs[1].expiration and legs[0].strike == legs[1].strike)
        warnings.append(
            "Different expirations. First-expiry roots and extrema are numerical estimates with residual time value."
        )
    if data.days_elapsed != q.days_elapsed:
        require(data.days_elapsed == min(q.days_elapsed, data.front_dte))
        warnings.append("Elapsed days capped at the front expiry.")
    return result(
        q,
        r,
        data,
        time="Strict EOD quote midpoints. Payoff at first expiry.",
        dates={"options": data.valuation_date},
        units={
            "price": "USD/share",
            "entry_and_grid": "USD",
            "iv_rate_carry_delta": "decimal",
            "quantity": "signed contracts",
            "theta": "daily",
            "vega": "per vol point",
        },
        coverage={"quoted_legs": len(legs)},
        warnings=warnings,
        count=len(legs),
    )
