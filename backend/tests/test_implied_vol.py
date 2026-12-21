import pytest
from app.analytics.pricing import bsm_price
from app.analytics.implied_vol import solve_implied_vol

def test_iv_solver_recovery():
    S = 180.0
    K = 185.0
    T = 28.0 / 365.0
    r = 0.052
    q = 0.015
    target_sigma = 0.425

    # Test Call
    call_price = bsm_price(S, K, T, r, q, target_sigma, "call")
    solved_call_iv = solve_implied_vol(call_price, S, K, T, r, q, "call")
    assert solved_call_iv is not None
    assert abs(solved_call_iv - target_sigma) < 1e-4

    # Test Put
    put_price = bsm_price(S, K, T, r, q, target_sigma, "put")
    solved_put_iv = solve_implied_vol(put_price, S, K, T, r, q, "put")
    assert solved_put_iv is not None
    assert abs(solved_put_iv - target_sigma) < 1e-4

def test_iv_solver_low_and_high_iv():
    S = 100.0
    K = 100.0
    T = 0.1
    r = 0.03
    q = 0.0

    # Low IV (5%)
    low_sigma = 0.05
    p_low = bsm_price(S, K, T, r, q, low_sigma, "call")
    solved_low = solve_implied_vol(p_low, S, K, T, r, q, "call")
    assert solved_low is not None
    assert abs(solved_low - low_sigma) < 1e-4

    # High IV (250%)
    high_sigma = 2.50
    p_high = bsm_price(S, K, T, r, q, high_sigma, "call")
    solved_high = solve_implied_vol(p_high, S, K, T, r, q, "call")
    assert solved_high is not None
    assert abs(solved_high - high_sigma) < 1e-3

def test_iv_solver_invalid_price_and_bounds():
    S = 100.0
    K = 100.0
    T = 0.1
    r = 0.03
    q = 0.0

    # Negative price
    assert solve_implied_vol(-1.0, S, K, T, r, q, "call") is None

    # Zero price
    assert solve_implied_vol(0.0, S, K, T, r, q, "call") is None

    # Price exceeding upper bound (Call price cannot exceed spot)
    assert solve_implied_vol(120.0, S, K, T, r, q, "call") is None

    # Price below intrinsic value for ITM Call (S=100, K=80, intrinsic discounted > 20)
    assert solve_implied_vol(10.0, 100.0, 80.0, T, r, q, "call") is None
