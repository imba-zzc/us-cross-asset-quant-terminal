import pytest

from app.analytics.pricing import bsm_delta, bsm_price
from app.scripts.diagnose_american_bias import Scenario, crr_prices, compare, table, wing_strike


@pytest.mark.parametrize(("side", "delta"), [("put", -.25), ("call", .25)])
def test_wing_delta_and_tree_control(side, delta):
    s = Scenario(.03, .01, .35, 45)
    k = wing_strike(s, delta)
    assert bsm_delta(s.spot, k, s.tau, s.r, s.q, s.sigma, side) == pytest.approx(delta, abs=1e-12)
    american, european = crr_prices(s, k, side, 512)
    assert american >= european
    assert european == pytest.approx(bsm_price(s.spot, k, s.tau, s.r, s.q, s.sigma, side), abs=.006)


def test_no_exercise_control_and_carry_distortions():
    wings, q_bp, rows, warnings = compare(Scenario(0., 0., .2, 30), 128)
    assert len(rows) == 5 and not warnings
    assert q_bp == pytest.approx(0, abs=1e-8)
    for wing in wings.values():
        assert wing["exercise"] == pytest.approx(0, abs=3e-5)
    wings, q_bp, _, _ = compare(Scenario(.05, 0., .2, 30), 512)
    assert q_bp == pytest.approx(37.198, abs=.001)
    assert wings["put"]["exercise"] == pytest.approx(.1091, abs=.0001)
    assert wings["call"]["exercise"] == pytest.approx(0, abs=.0001)
    assert wings["call"]["inferred"] > wings["put"]["inferred"]
    assert compare(Scenario(.02, .08, .2, 90), 512)[1] == pytest.approx(-57.0303, abs=.001)


def test_invalid_steps_and_missing_iv(monkeypatch):
    with pytest.raises(ValueError):
        crr_prices(Scenario(.03, 0., .2, 30), 100, "put", 0)
    monkeypatch.setattr("app.scripts.diagnose_american_bias.solve_implied_vol", lambda *a: None)
    output = table(32)
    assert "Synthetic only" in output and "N/A" in output
