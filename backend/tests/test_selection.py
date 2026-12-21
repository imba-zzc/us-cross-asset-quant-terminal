import pytest
from app.models.dashboard import ContractDetail
from app.analytics.option_selection import (
    select_target_expiration,
    select_25delta_iv,
    calculate_atm_iv,
)

def test_expiration_selection_target_and_boundaries():
    val_date = "2026-09-01"
    # DTEs: 15D, 22D, 29D, 35D, 44D, 55D
    expirations = [
        "2026-09-16",  # 15D - too short
        "2026-09-23",  # 22D - within [21, 45]
        "2026-09-30",  # 29D - closest to 30D (dist=1)
        "2026-10-06",  # 35D - within [21, 45] (dist=5)
        "2026-10-15",  # 44D - boundary
        "2026-10-26",  # 55D - too long
    ]

    selected, dte, status = select_target_expiration(expirations, val_date, 30, 21, 45)
    assert status == "valid"
    assert selected == "2026-09-30"
    assert dte == 29

def test_expiration_selection_no_valid():
    val_date = "2026-09-01"
    # Only 7D and 60D
    expirations = ["2026-09-08", "2026-11-01"]
    selected, dte, status = select_target_expiration(expirations, val_date, 30, 21, 45)
    assert status == "no_valid_expiration"
    assert selected is None

def test_25delta_interpolation_call():
    # Target Call Delta = +0.25
    contracts = [
        ContractDetail(strike=105.0, option_type="call", bid=2.4, ask=2.6, mid=2.5, iv=0.30, delta=0.30),
        ContractDetail(strike=110.0, option_type="call", bid=1.2, ask=1.4, mid=1.3, iv=0.32, delta=0.20),
    ]

    iv, eff_delta, summary, err = select_25delta_iv(contracts, "call", 0.25)
    assert err is None
    assert summary.selection_method == "interpolated"
    assert eff_delta == 0.25
    # Weight = (0.25 - 0.20)/(0.30 - 0.20) = 0.5 -> iv = 0.32 + 0.5*(0.30 - 0.32) = 0.31
    assert abs(iv - 0.31) < 1e-4

def test_25delta_interpolation_put():
    # Target Put Delta = -0.25
    contracts = [
        ContractDetail(strike=90.0, option_type="put", bid=1.5, ask=1.7, mid=1.6, iv=0.38, delta=-0.20),
        ContractDetail(strike=95.0, option_type="put", bid=2.8, ask=3.0, mid=2.9, iv=0.34, delta=-0.30),
    ]

    iv, eff_delta, summary, err = select_25delta_iv(contracts, "put", -0.25)
    assert err is None
    assert summary.selection_method == "interpolated"
    assert eff_delta == -0.25
    # Midpoint of 0.34 and 0.38 -> 0.36
    assert abs(iv - 0.36) < 1e-4

def test_25delta_nearest_fallback():
    # Only contract with delta 0.28 (distance 0.03 <= 0.08)
    contracts = [
        ContractDetail(strike=105.0, option_type="call", bid=2.0, ask=2.2, mid=2.1, iv=0.29, delta=0.28),
        ContractDetail(strike=100.0, option_type="call", bid=4.0, ask=4.2, mid=4.1, iv=0.28, delta=0.45),
    ]

    iv, eff_delta, summary, err = select_25delta_iv(contracts, "call", 0.25, max_delta_distance=0.08)
    assert err is None
    assert summary.selection_method == "nearest"
    assert eff_delta == 0.28
    assert iv == 0.29

def test_25delta_delta_too_far():
    # Closest delta is 0.40 (distance 0.15 > 0.08)
    contracts = [
        ContractDetail(strike=100.0, option_type="call", bid=4.0, ask=4.2, mid=4.1, iv=0.28, delta=0.40),
    ]

    iv, eff_delta, summary, err = select_25delta_iv(contracts, "call", 0.25, max_delta_distance=0.08)
    assert err == "delta_too_far"
    assert iv is None

def test_calculate_atm_iv():
    contracts = [
        ContractDetail(strike=100.0, option_type="call", bid=3.0, ask=3.2, mid=3.1, iv=0.32, delta=0.52),
        ContractDetail(strike=100.0, option_type="put", bid=2.8, ask=3.0, mid=2.9, iv=0.34, delta=-0.48),
    ]
    atm_iv, method = calculate_atm_iv(contracts, forward_or_spot=100.0)
    assert atm_iv == 0.33
    assert method == "forward_nearest_pair"
