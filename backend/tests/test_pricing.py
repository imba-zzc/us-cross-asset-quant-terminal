import math
import pytest
from app.analytics.pricing import (
    bsm_price,
    bsm_delta,
    bsm_price_bounds,
    year_fraction,
)

def test_bsm_call_and_put():
    S = 100.0
    K = 100.0
    T = 0.25  # 3 months
    r = 0.05
    q = 0.02
    sigma = 0.30

    call = bsm_price(S, K, T, r, q, sigma, "call")
    put = bsm_price(S, K, T, r, q, sigma, "put")

    assert call > 0
    assert put > 0

    # Put-Call Parity: C - P == S*exp(-q*T) - K*exp(-r*T)
    disc_s = S * math.exp(-q * T)
    disc_k = K * math.exp(-r * T)
    parity_diff = (call - put) - (disc_s - disc_k)
    assert abs(parity_diff) < 1e-7

def test_bsm_delta():
    S = 100.0
    K = 100.0
    T = 0.5
    r = 0.04
    q = 0.01
    sigma = 0.25

    c_delta = bsm_delta(S, K, T, r, q, sigma, "call")
    p_delta = bsm_delta(S, K, T, r, q, sigma, "put")

    assert 0.0 < c_delta < 1.0
    assert -1.0 < p_delta < 0.0

    # Delta parity: Call Delta - Put Delta == exp(-q*T)
    assert abs((c_delta - p_delta) - math.exp(-q * T)) < 1e-7

def test_zero_dividend_and_positive_carry():
    S = 150.0
    K = 140.0
    T = 30.0 / 365.0
    r = 0.05
    sigma = 0.40

    call_no_div = bsm_price(S, K, T, r, 0.0, sigma, "call")
    call_with_div = bsm_price(S, K, T, r, 0.03, sigma, "call")

    # Higher dividend yield reduces call value
    assert call_no_div > call_with_div

def test_high_iv_and_short_maturity():
    S = 50.0
    K = 50.0
    r = 0.05
    q = 0.0

    # High IV
    call_high_iv = bsm_price(S, K, 0.25, r, q, 2.50, "call")
    assert call_high_iv > 15.0

    # Short maturity (1 day)
    call_short = bsm_price(S, K, 1.0 / 365.0, r, q, 0.30, "call")
    assert 0.0 < call_short < 2.0

def test_year_fraction():
    yf = year_fraction("2026-09-01", "2026-10-01")
    assert math.isclose(yf, 30.0 / 365.0, rel_tol=1e-5)
