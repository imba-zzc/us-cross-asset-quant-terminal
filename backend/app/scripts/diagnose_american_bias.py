"""Offline synthetic model comparison. No market provider, database, or production pricing changes."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from itertools import product
import math

import numpy as np
from scipy.special import ndtri

from ..analytics.forward import parity_from_mids
from ..analytics.implied_vol import solve_implied_vol
from ..analytics.pricing import bsm_price
from ..config import settings


@dataclass(frozen=True)
class Scenario:
    r: float
    q: float
    sigma: float
    dte: int
    spot: float = 100.0

    @property
    def tau(self) -> float:
        return self.dte / 365.0


# Explicit experiment inputs, never used as market observations.
SCENARIOS = tuple(Scenario(r, q, vol, dte) for (r, q), vol, dte in product(
    [(0., 0.), (.05, 0.), (.02, .08)], [.20, .50], [30, 90]))
MONEYNESS = (.90, .95, 1., 1.05, 1.10)


def wing_strike(s: Scenario, delta: float) -> float:
    """Solve the European spot-delta equation at the known input volatility and carry."""
    probability = delta * math.exp(s.q * s.tau) + (1 if delta < 0 else 0)
    if not 0 < probability < 1:
        raise ValueError("Unattainable spot delta")
    return s.spot * math.exp((s.r - s.q + .5 * s.sigma**2) * s.tau
                             - ndtri(probability) * s.sigma * math.sqrt(s.tau))


def crr_prices(s: Scenario, strike: float, side: str, steps: int) -> tuple[float, float]:
    """Return American and European values on the same recombining CRR tree."""
    if steps < 1 or min(s.tau, s.sigma, s.spot, strike) <= 0 or side not in ("put", "call"):
        raise ValueError("Invalid CRR inputs")
    dt = s.tau / steps
    u = math.exp(s.sigma * math.sqrt(dt))
    d = 1 / u
    p = (math.exp((s.r - s.q) * dt) - d) / (u - d)
    if not 0 <= p <= 1:
        raise ValueError("Invalid risk-neutral probability. Increase --steps.")
    discount = math.exp(-s.r * dt)
    sign = 1 if side == "call" else -1
    nodes = s.spot * np.power(u, 2 * np.arange(steps + 1) - steps)
    american = european = np.maximum(sign * (nodes - strike), 0.)
    for level in range(steps, 0, -1):
        nodes = nodes[:level] * u
        european = discount * (p * european[1:] + (1 - p) * european[:-1])
        continuation = discount * (p * american[1:] + (1 - p) * american[:-1])
        american = np.maximum(continuation, sign * (nodes - strike))
    return float(american[0]), float(european[0])


def compare(s: Scenario, steps: int):
    """Measure direct CRR differences and isolate exercise with a matched European tree."""
    calls, puts = {}, {}
    rows = []
    for ratio in MONEYNESS:
        strike = ratio * s.spot
        premiums = []
        for side, prices in (("put", puts), ("call", calls)):
            american, european = crr_prices(s, strike, side, steps)
            prices[strike] = american
            premiums.append(american - european)
        rows.append((ratio, *premiums))
    _, q_hat, _, _, warnings = parity_from_mids(calls, puts, s.spot, s.tau, s.r)

    def iv_error(price, strike, side, carry):
        if carry is None:
            return None
        iv = solve_implied_vol(price, s.spot, strike, s.tau, s.r, carry, side, settings.IV_MIN, settings.IV_MAX)
        return None if iv is None else (iv - s.sigma) * 100

    wings = {}
    for side, delta in (("put", -.25), ("call", .25)):
        strike = wing_strike(s, delta)
        american, european = crr_prices(s, strike, side, steps)
        bsm = bsm_price(s.spot, strike, s.tau, s.r, s.q, s.sigma, side)
        adjusted = bsm + (american - european)
        wings[side] = dict(strike=strike, direct=iv_error(american, strike, side, s.q),
                           exercise=iv_error(adjusted, strike, side, s.q),
                           inferred=iv_error(adjusted, strike, side, q_hat))
    return wings, None if q_hat is None else (q_hat - s.q) * 10000, rows, warnings


def table(steps: int) -> str:
    """Markdown output. A failed solve always remains N/A."""
    def show(x):
        return "N/A" if x is None else f"{x:+z.4f}"

    summary = [
        "| r | q | σ | DTE | Put K | Call K | Direct P | Direct C | Exercise P | Exercise C | Δq bp | Inferred P | Inferred C |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    details = ["| r | q | σ | DTE | K/S | Put premium | Call premium |",
               "|---:|---:|---:|---:|---:|---:|---:|"]
    for s in SCENARIOS:
        wings, q_error, rows, warnings = compare(s, steps)
        prefix = f"| {s.r:.0%} | {s.q:.0%} | {s.sigma:.0%} | {s.dte} |"
        put, call = wings["put"], wings["call"]
        values = [put["direct"], call["direct"], put["exercise"], call["exercise"],
                  q_error, put["inferred"], call["inferred"]]
        summary.append(f"{prefix} {put['strike']:.2f} | {call['strike']:.2f} | " +
                       " | ".join(map(show, values)) + " |")
        if warnings:
            details.append(f"{prefix} N/A | {' '.join(warnings)} | N/A |")
        for ratio, p, c in rows:
            details.append(f"{prefix} {ratio:.2f} | {show(p)} | {show(c)} |")
    return "\n".join([f"Synthetic only · CRR {steps} steps · S=100 · IV errors in vol points", "",
                      *summary, "", "Matched-tree premiums per share", "", *details])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=settings.AMERICAN_BIAS_CRR_STEPS)
    try:
        print(table(parser.parse_args().steps))
    except ValueError as e:
        parser.error("Invalid diagnostic parameters (" + type(e).__name__ + ")")


if __name__ == "__main__":
    main()
