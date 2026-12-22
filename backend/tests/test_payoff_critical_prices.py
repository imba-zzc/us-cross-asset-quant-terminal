"""Synthetic strategies with independent analytical roots and extrema."""
import pytest
from app.analytics.advanced_vol import evaluate_option_strategy
from app.analytics.pricing import bsm_price


def leg(k, qty, price=0, side="call", days=30):
    return dict(option_type=side, strike=k, quantity=qty, iv=.2, dte=days, entry_price=price)


def run(legs, size=100):
    out = evaluate_option_strategy(500, .02, 0, legs, contract_multiplier=size, days_elapsed=7)
    prices = [p["spot"] for p in out["payoff_curve"]]
    assert prices == sorted(set(prices))
    assert (prices[0], prices[-1]) == (325, 675)
    assert {500, *out["breakevens_exact"]}.issubset(prices)
    assert all(p["pnl_expiry_usd"] == 0 for p in out["payoff_curve"] if p["spot"] in out["breakevens_exact"])
    return out


@pytest.mark.parametrize("side", ["call", "put"])
@pytest.mark.parametrize("sign,size", [(1, 100), (-1, 50), (1, 10)])
def test_butterfly(side, sign, size):
    legs = [leg(k, sign*n, px, side) for k, n, px in [(500, 1, 12), (501, -2, 11.5), (502, 1, 11.1)]]
    out = run(legs, size)
    assert out["net_entry_usd"] == sign * size * .1
    assert out["breakevens"] == [500.10, 501.90]
    points = {p["spot"]: p["pnl_expiry_usd"] for p in out["payoff_curve"]}
    assert [points[k] for k in [500, 501, 502]] == [sign * size * pnl for pnl in [-.1, .9, -.1]]
    assert (out["max_profit_grid_usd"], out["max_loss_grid_usd"]) == (max(points.values()), min(points.values()))


def test_subcent_vertical_no_crossing_kink_and_range_boundaries():
    narrow = run([leg(501.001, 1, .001), leg(501.004, -1)])
    assert narrow["breakevens_exact"] == pytest.approx([501.002])
    assert narrow["max_profit_grid_usd"] == .2 and narrow["max_loss_grid_usd"] == -.1
    assert run([leg(500, 1, 180)])["breakevens"] == []
    assert run([leg(500, 1, 175)])["breakevens"] == [675]
    assert run([leg(500, 1, 175, "put")])["breakevens"] == [325]
    assert run([leg(500, 1), leg(500, 1, side="put")])["breakevens"] == [500]


def test_more_than_four_roots_and_flat_intervals():
    legs = [leg(k + i, n) for k in (490, 500, 510) for i, n in enumerate([1, -2, 1])]
    legs[0]["entry_price"] = .5
    assert run(legs)["breakevens"] == [490.5, 491.5, 500.5, 501.5, 510.5, 511.5]
    out = run([leg(490, 1, side="put"), leg(510, 1)])
    assert out["zero_intervals"] == [[490, 510]] and out["breakevens"] == [490, 510]
    flat = run([leg(501, 1, 2), leg(501, -1, 2)])
    assert flat["zero_intervals"] == [[325, 675]] and flat["breakevens"] == [325, 675]


def test_calendar_survivor_and_curved_interior_minimum():
    live = dict(leg(501, 1, 7, days=90), rate=.045, carry=.03)
    out = run([leg(501, -1, 1), live])
    peak = next(p for p in out["payoff_curve"] if p["spot"] == 501)
    assert peak["pnl_expiry_usd"] == round((bsm_price(501, 501, 60/365, .045, .03, .2, "call") - 6)*100, 2)
    assert len(out["breakevens_exact"]) == 2

    # A short expired call and two surviving calls have a stationary
    # minimum where Delta=0.5, between regular grid points.
    import math
    from scipy.special import ndtri
    t = 60 / 365
    critical = 501 * math.exp(.2 * math.sqrt(t) * ndtri(.5 * math.exp(.03*t)) - (.045-.03+.02)*t)
    debit = 2 * bsm_price(critical, 501, t, .045, .03, .2, "call") - (critical - 400)
    for offset in (0, .001):
        curve = run([leg(400, -1, 14-debit-offset), dict(live, quantity=2)])
        assert curve["max_loss_grid_usd"] == round(-100 * offset, 2)
        if offset:
            a, b = curve["breakevens_exact"]
            assert a < critical < b and b-a < 1
        else:
            assert curve["breakevens_exact"] == pytest.approx([critical])
