from math import exp, log, sqrt
from statistics import NormalDist

import pytest

from app.analytics.advanced_vol import estimate_risk_neutral_tail_probs


def nodes(spot, vols):
    return [dict(strike=spot*k, iv=iv) for k, iv in zip((.8, .9, 1, 1.1, 1.2), vols)]


@pytest.mark.parametrize("rate,carry,dte,iv", [(0, 0, 30, .4), (.045, .017, 43, .31), (-.02, .01, 90, .85)])
def test_four_digitals_and_pdf_bins(rate, carry, dte, iv):
    t = dte / 365
    def below(k):
        z = ((rate-carry-iv**2/2)*t-log(k))/(iv*sqrt(t))
        return NormalDist().cdf(-z)
    actual = []
    exact = [100*below(.9), 100*below(.8), 100*(1-below(1.1)), 100*(1-below(1.2))]
    for spot in (100., 150., 200., 300., 83.761, .01234):
        f = spot*exp((rate-carry)*t)
        data = nodes(spot, [iv]*5)
        out = estimate_risk_neutral_tail_probs(spot, f, rate, carry, dte, data)
        recovered = estimate_risk_neutral_tail_probs(spot, f, rate, None, dte, data)
        assert out["valid"] and out == recovered
        values = [out[k] for k in ("prob_down_10pct", "prob_down_20pct", "prob_up_10pct", "prob_up_20pct")]
        assert 0 <= values[1] <= values[0] <= 100 and 0 <= values[3] <= values[2] <= 100
        actual.append(values)
        assert values == pytest.approx(exact, abs=.05)
        middle = next(p for p in out["pdf_points"] if p["return_pct"] == 0)
        assert middle["density"] == pytest.approx(below(1.005)-below(.995), abs=.000051)
        assert sum(p["density"] for p in out["pdf_points"]) == pytest.approx(below(1.355)-below(.645), abs=.0036)
    assert max(max(col)-min(col) for col in zip(*actual)) <= .01
    print("four tails", actual[0], "max error (pp)", max(abs(a-b) for row in actual for a,b in zip(row, exact)))


def test_smile_scaling_and_diagnostics():
    def run(spot, vols):
        return estimate_risk_neutral_tail_probs(spot, spot, 0., 0., 30, nodes(spot, vols))
    for spot in (100., 203.77):
        smile = run(spot, [.4, .35, .3, .29, .28])
        assert smile["valid"]
        tails = [smile["prob_down_10pct"], smile["prob_up_10pct"]]
        assert tails != [run(spot, [.3]*5)[k] for k in ("prob_down_10pct", "prob_up_10pct")]
        if spot == 100.:
            expected = tails
        else:
            assert tails == expected
    for vols in [[.4, .2, .5, .2, .4], [.8, .3, .4, .2, .5]]:
        invalid = run(100., vols)
        assert not invalid["valid"] and invalid["prob_up_10pct"] is None and not invalid["pdf_points"]
        assert invalid["diagnostic"] in {"non_convex_smile", "invalid_probability_mass", "invalid_smile"}
    sparse = run(100., [.3, .3, .3, .3, float("nan")])
    assert sparse["diagnostic"] == "insufficient_strikes"
    for field in ("spot", "forward", "r", "q", "dte"):
        inputs = dict(spot=100., forward=100., r=0., q=0., dte=30, smile_points=nodes(100., [.4]*5))
        inputs[field] = float("inf")
        assert estimate_risk_neutral_tail_probs(**inputs)["diagnostic"] == "invalid_input"


def test_detail_uses_verified_contracts_and_reports_sparse_legacy(api_client, db_session, quoted_terms):
    from app.db.repository import upsert_records
    from app.models.dashboard import SmilePoint

    rec = quoted_terms()
    legacy = quoted_terms(symbol="OLD")
    legacy.chains = []
    legacy.smile_points = [SmilePoint(strike=k, iv=.35, delta=.5, bid=3., ask=3.1, option_type="call",
                                      moneyness_pct=k/1.5-100, bucket="atm") for k in range(145, 156)]
    upsert_records(db_session, [rec, legacy])
    valid = api_client.get("/api/ticker/TEST").json()["tail_probs"]
    assert valid["valid"]
    assert valid["prob_up_10pct"] == estimate_risk_neutral_tail_probs(
        150., rec.implied_forward, .04, 0., 30, nodes(150., [.35]*5))["prob_up_10pct"]
    sparse = api_client.get("/api/ticker/OLD").json()["tail_probs"]
    assert sparse["diagnostic"] == "insufficient_strikes" and not sparse["valid"]


def test_materially_negative_density_is_not_renormalized():
    out = estimate_risk_neutral_tail_probs(100., 100., 0., 0., 30, nodes(100., [.5,.7,.5,.7,.5]))
    assert out["diagnostic"] == "non_convex_smile"
    assert out["pdf_points"] == [] and out["prob_down_10pct"] is None


def test_demo_detail_reports_tails_without_persisting(api_client):
    response = api_client.get("/api/ticker/NVDA?force_mock=true&valuation_date=2025-04-01")
    assert response.status_code == 200
    record = response.json()
    assert record["provider"].startswith("MockProvider")
    assert record["tail_probs"]["method"] == "local_bsm_breeden_litzenberger"
    assert record["tail_probs"]["valid"] or record["tail_probs"]["diagnostic"]
    assert api_client.get("/api/dates").json()["count"] == 0
