from __future__ import annotations
import math
from datetime import date, datetime
from typing import Literal, Tuple, Union
import numpy as np
from scipy.stats import norm
from scipy.special import ndtr  # Same standard normal CDF used by scipy.stats.norm.cdf.

def year_fraction(valuation_date: Union[date, datetime, str], expiration_date: Union[date, datetime, str]) -> float:
    """
    Computes time-to-expiration in years using calendar days / 365.0.
    Encapsulated for future sub-day or market-calendar enhancements.
    """
    if isinstance(valuation_date, str):
        valuation_date = datetime.strptime(valuation_date, "%Y-%m-%d").date()
    elif isinstance(valuation_date, datetime):
        valuation_date = valuation_date.date()

    if isinstance(expiration_date, str):
        expiration_date = datetime.strptime(expiration_date, "%Y-%m-%d").date()
    elif isinstance(expiration_date, datetime):
        expiration_date = expiration_date.date()

    days = (expiration_date - valuation_date).days
    return max(0.0, days / 365.0)

def bsm_price_bounds(
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    option_type: Literal["call", "put"]
) -> Tuple[float, float]:
    """
    Computes theoretical no-arbitrage lower and upper bounds for European options.
    """
    disc_s = S * math.exp(-q * T)
    disc_k = K * math.exp(-r * T)

    if option_type.lower() == "call":
        lower = max(0.0, disc_s - disc_k)
        upper = disc_s
    elif option_type.lower() == "put":
        lower = max(0.0, disc_k - disc_s)
        upper = disc_k
    else:
        raise ValueError(f"Invalid option_type: {option_type}")

    return lower, upper

def bsm_price(
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    sigma: float,
    option_type: Literal["call", "put"]
) -> float:
    """
    Computes Black-Scholes-Merton European option price with continuous dividend/carry q.
    """
    if S <= 0 or K <= 0:
        raise ValueError(f"Spot S={S} and Strike K={K} must be strictly positive.")
    if T <= 0:
        # Intrinsic value at expiration
        if option_type.lower() == "call":
            return max(0.0, S - K)
        else:
            return max(0.0, K - S)
    if sigma <= 0:
        disc_s = S * math.exp(-q * T)
        disc_k = K * math.exp(-r * T)
        if option_type.lower() == "call":
            return max(0.0, disc_s - disc_k)
        else:
            return max(0.0, disc_k - disc_s)

    vol_sqrt_t = sigma * math.sqrt(T)
    d1 = (math.log(S / K) + (r - q + 0.5 * sigma * sigma) * T) / vol_sqrt_t
    d2 = d1 - vol_sqrt_t

    disc_s = S * math.exp(-q * T)
    disc_k = K * math.exp(-r * T)

    if option_type.lower() == "call":
        price = disc_s * ndtr(d1) - disc_k * ndtr(d2)
    elif option_type.lower() == "put":
        price = disc_k * ndtr(-d2) - disc_s * ndtr(-d1)
    else:
        raise ValueError(f"Invalid option_type: {option_type}")

    return float(max(0.0, price))

def bsm_delta(
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    sigma: float,
    option_type: Literal["call", "put"]
) -> float:
    """
    Computes Black-Scholes-Merton Delta with continuous dividend/carry q.
    Call Delta = exp(-q*T) * N(d1)
    Put Delta = exp(-q*T) * (N(d1) - 1)
    """
    if S <= 0 or K <= 0:
        raise ValueError(f"Spot S={S} and Strike K={K} must be strictly positive.")
    if T <= 0 or sigma <= 0:
        if option_type.lower() == "call":
            return 1.0 if S > K else (0.5 if S == K else 0.0)
        else:
            return -1.0 if S < K else (-0.5 if S == K else 0.0)

    vol_sqrt_t = sigma * math.sqrt(T)
    d1 = (math.log(S / K) + (r - q + 0.5 * sigma * sigma) * T) / vol_sqrt_t
    discount = math.exp(-q * T)

    if option_type.lower() == "call":
        delta = discount * ndtr(d1)
    elif option_type.lower() == "put":
        delta = discount * (ndtr(d1) - 1.0)
    else:
        raise ValueError(f"Invalid option_type: {option_type}")

    return float(delta)


def bsm_greeks(
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    sigma: float,
    option_type: Literal["call", "put"],
    *,
    full_precision: bool = False,
) -> dict:
    """
    Computes locally model-derived Black-Scholes-Merton first- and second-order Greeks
    with continuous dividend/carry q:
      - price: BSM European option theoretical value ($)
      - delta: dV/dS
      - gamma: d^2V/dS^2
      - vega:  dV/d(sigma) scaled per +1 vol point (+0.01)
      - theta: dV/dt scaled per calendar day (1/365)
      - vanna: d(Delta)/d(sigma) scaled per +1 vol point (+0.01)
      - volga: d(Vega)/d(sigma) scaled per +1 vol point (+0.01)
    """
    if S <= 0 or K <= 0:
        raise ValueError(f"Spot S={S} and Strike K={K} must be strictly positive.")

    # Preserve display rounding for existing callers, aggregate before rounding for strategies.
    def display(value, digits):
        return float(value) if full_precision else round(float(value), digits)

    opt = option_type.lower()
    if opt not in ("call", "put"):
        raise ValueError(f"Invalid option_type: {option_type}")

    price = bsm_price(S, K, T, r, q, sigma, opt)
    delta = bsm_delta(S, K, T, r, q, sigma, opt)

    if T <= 0 or sigma <= 0:
        return {
            "price": display(price, 4),
            "delta": display(delta, 4),
            "gamma": 0.0,
            "vega": 0.0,
            "theta": 0.0,
            "vanna": 0.0,
            "volga": 0.0,
            "method": "local_bsm",
        }

    sqrt_t = math.sqrt(T)
    vol_sqrt_t = sigma * sqrt_t
    d1 = (math.log(S / K) + (r - q + 0.5 * sigma * sigma) * T) / vol_sqrt_t
    d2 = d1 - vol_sqrt_t

    disc_s = math.exp(-q * T)
    disc_k = math.exp(-r * T)
    pdf_d1 = float(norm.pdf(d1))

    gamma = (disc_s * pdf_d1) / (S * vol_sqrt_t)
    vega_raw = S * disc_s * pdf_d1 * sqrt_t  # per 1.00 (100 vol pts)
    vega_per_vol = vega_raw / 100.0

    term1 = -(S * disc_s * pdf_d1 * sigma) / (2.0 * sqrt_t)
    if opt == "call":
        theta_annual = term1 + q * S * disc_s * float(ndtr(d1)) - r * K * disc_k * float(ndtr(d2))
    else:
        theta_annual = term1 - q * S * disc_s * float(ndtr(-d1)) + r * K * disc_k * float(ndtr(-d2))
    theta_daily = theta_annual / 365.0

    # Vanna = -e^{-qT} * n(d1) * d2 / sigma (scaled per +0.01 vol)
    vanna_per_vol = (-disc_s * pdf_d1 * d2 / sigma) / 100.0
    # Volga (Vomma) = Vega_raw * d1 * d2 / sigma (scaled per +0.01 vol^2)
    volga_per_vol = (vega_raw * d1 * d2 / sigma) / 10000.0

    return {
        "price": display(price, 4),
        "delta": display(delta, 4),
        "gamma": display(gamma, 6),
        "vega": display(vega_per_vol, 4),
        "theta": display(theta_daily, 4),
        "vanna": display(vanna_per_vol, 5),
        "volga": display(volga_per_vol, 5),
        "method": "local_bsm",
    }
