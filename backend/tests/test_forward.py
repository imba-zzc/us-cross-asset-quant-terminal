import pytest
from app.models.market_data import OptionEODObservation
from app.analytics.forward import estimate_implied_forward_and_carry

def make_obs(strike: float, opt_type: str, bid: float, ask: float):
    mid = (bid + ask) / 2.0
    return OptionEODObservation(
        underlying="TEST",
        valuation_date="2026-09-01",
        expiration="2026-10-01",
        dte=30,
        strike=strike,
        option_type=opt_type,
        bid=bid,
        ask=ask,
        mid=mid,
        close=mid,
        volume=100
    )

def test_forward_estimation_single_and_multiple_pairs():
    spot = 100.0
    T = 30.0 / 365.0
    r = 0.05

    # Near spot strikes
    quotes = [
        make_obs(95.0, "call", 7.20, 7.40),
        make_obs(95.0, "put", 1.80, 2.00),
        make_obs(100.0, "call", 3.40, 3.60),
        make_obs(100.0, "put", 3.00, 3.20),
        make_obs(105.0, "call", 1.20, 1.40),
        make_obs(105.0, "put", 5.80, 6.00),
    ]

    f_val, carry_q, samples, disp, warnings = estimate_implied_forward_and_carry(quotes, spot, T, r)

    assert f_val is not None
    assert 98.0 < f_val < 103.0
    assert samples == 3
    assert disp is not None and disp >= 0.0
    assert carry_q is not None

def test_forward_missing_pairs():
    spot = 100.0
    T = 0.1
    r = 0.05

    # Only calls, no puts
    quotes = [
        make_obs(100.0, "call", 3.5, 3.7),
        make_obs(105.0, "call", 1.2, 1.4),
    ]

    f_val, carry_q, samples, disp, warnings = estimate_implied_forward_and_carry(quotes, spot, T, r)
    assert samples == 0
    assert "missing_call_put_pair_for_forward" in warnings
    assert f_val is not None  # Fallback to S * exp(r * T)

def test_forward_wide_spread_pair_filtered():
    spot = 100.0
    T = 0.1
    r = 0.05

    # Strike 100 has excessive relative spread > 0.50: bid 1.0, ask 5.0, mid 3.0 -> (5-1)/3 = 1.33
    quotes = [
        make_obs(100.0, "call", 1.0, 5.0),
        make_obs(100.0, "put", 1.0, 5.0),
    ]

    f_val, carry_q, samples, disp, warnings = estimate_implied_forward_and_carry(quotes, spot, T, r)
    assert samples == 0
