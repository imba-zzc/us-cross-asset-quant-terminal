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
    assert (f_val, carry_q, disp) == (100.40164721799266, 0.0012307964545991007, 0.0168118482381282)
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
    assert f_val is carry_q is disp is None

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


def test_parity_failure_and_single_sample(monkeypatch):
    from app.analytics.forward import parity_from_mids

    assert parity_from_mids({100: 1}, {100: 200}, 100, .1, 0) == (
        None, None, 0, None, ["forward_estimation_failed"])
    assert parity_from_mids({100: 1}, {100: 1}, 100, .1, 0) == (100, 0, 1, None, [])

    def invalid_log(_):
        raise ValueError

    monkeypatch.setattr("app.analytics.forward.math.log", invalid_log)
    assert parity_from_mids({100: 1}, {100: 1}, 100, .1, 0) == (
        None, None, 0, None, ["carry_calculation_error"])


def test_manual_dispersion_repair(tmp_path):
    from contextlib import closing
    import sqlite3
    from app.scripts.repair_dispersion import repair

    path = tmp_path / "snapshot"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE option_skew_records(status TEXT, forward_dispersion REAL)")
        db.executemany("INSERT INTO option_skew_records VALUES (?, ?)",
                       [("missing_carry", 0.), ("valid", 0.), ("missing_carry", .1), ("iv_solver_failed", 0.)])
        db.commit()
        assert repair(path) == repair(path, True) == 1
        assert repair(path, True) == 0
        assert db.execute("SELECT forward_dispersion FROM option_skew_records ORDER BY rowid").fetchall() == [
            (None,), (0.,), (.1,), (0.,)]
