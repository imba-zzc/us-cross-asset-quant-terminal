import json
from math import sqrt

import pytest

from app.analytics.advanced_vol import calculate_implied_correlation_and_dispersion as correlation
from app.db.repository import upsert_records
from app.models.dashboard import TickerSkewRecord


def index_for(rho, ivs):
    # Independent variance expansion over unordered pairs.
    pairs = sum(a*b for i, a in enumerate(ivs) for b in ivs[i+1:])
    return sqrt(sum(x*x for x in ivs) + 2*rho*pairs) / len(ivs)


@pytest.mark.parametrize("rho,valid", [
    (-.25, True), (-1/3, True), (-1/3 - 5e-13, True), (-1/3 - 1e-7, False),
    (1., True), (1. + 5e-13, True), (1. + 1e-7, False), (.5, True),
])
def test_unequal_member_bounds(rho, valid):
    ivs = [.19, .23, .31, .48]
    res = correlation(index_for(rho, ivs), [*ivs, None, 0., -1., float("nan"), float("inf")])
    assert res["constituent_count"] == 4 and res["correlation_lower_bound"] == -1/3
    assert res["implied_correlation_raw"] == pytest.approx(rho, abs=1e-14)
    assert res["dispersion_vol_points"] is not None
    if valid:
        assert res["correlation_status"] == "valid"
        assert res["implied_correlation"] == pytest.approx(rho, abs=5e-5)
    else:
        assert res["correlation_status"] == "infeasible"
        assert res["implied_correlation"] is res["implied_correlation_pct"] is None


@pytest.mark.parametrize("idx,ivs,status", [
    (None, [.3]*3, "insufficient_data"), (.1, [.25, None, .31], "insufficient_data"),
    (0., [.3]*3, "invalid_input"), (-1., [.3]*3, "invalid_input"),
    (float("inf"), [.3]*3, "invalid_input"), (float("nan"), [.3]*3, "invalid_input"),
    (.1, [1e-200]*3, "invalid_input"), (.1, [1e250]*3, "invalid_input"),
])
def test_bad_inputs_do_not_leak_nonfinite_json(idx, ivs, status):
    res = correlation(idx, ivs, float("inf"), [float("inf")])
    assert res["correlation_status"] == status and res["correlation_reason"]
    assert res["implied_correlation"] is res["implied_correlation_pct"] is None
    json.dumps(res, allow_nan=False)


def test_mixed_history_and_card_via_api(api_client, db_session):
    def add(i, iv, status="valid"):
        upsert_records(db_session, [
            TickerSkewRecord(symbol=s, valuation_date=f"2025-02-{i:02}", atm_iv=v,
                             status=status, provider="SYNTHETIC_OFFLINE_AUDIT")
            for s, v in zip(("SPY", "AAPL", "MSFT", "NVDA"), (iv, .30, .30, .30))
        ])

    def snapshot():
        response = api_client.get("/api/analytics/dispersion?lookback_days=180")
        assert response.status_code == 200
        data = response.json()
        return next(b for b in data["baskets"] if b["id"] == "spy_universe"), data["series"]

    zero = .3/sqrt(3)
    add(3, .1)
    card, _ = snapshot()
    assert card["implied_correlation_pct"] == -33.3 and card["corr_percentile"] is None
    add(4, zero)
    card, _ = snapshot()
    assert card["implied_correlation_pct"] == 0 and card["correlation_status"] == "valid"
    add(5, .4)
    add(6, .3, "missing_25d_call")
    add(7, .25)
    add(10, zero)
    add(11, index_for(.00002, [.30]*3))
    card, series = snapshot()
    assert [p["spy_universe__corr_pct"] for p in series] == [-33.3, 0., None, None, 54.2, 0., 0.]
    assert series[2]["spy_universe__corr_status"] == "infeasible"
    assert series[2]["spy_universe__corr_raw"] == pytest.approx(13/6)
    assert series[3]["spy_universe__corr_status"] == "insufficient_data"
    assert card["corr_valid_count"] == 5
    assert card["corr_percentile"] == 75.  # both earlier zeros are below +0.00002
    add(12, zero)
    card, _ = snapshot()
    assert card["corr_percentile"] == 20.  # only the negative value is strictly lower
    add(13, .4)
    card, series = snapshot()
    assert card["corr_valid_count"] == 6
    assert card["corr_percentile"] is card["implied_correlation_pct"] is None
    assert card["correlation_status"] == series[-1]["spy_universe__corr_status"] == "infeasible"
    assert card["dispersion_vol_points"] == series[-1]["spy_universe__disp_vol"] == -10
    add(18, .1)
    _, series = snapshot()
    assert series[-2]["date"] == "2025-02-14" and series[-2]["spy_universe__corr_pct"] is None
