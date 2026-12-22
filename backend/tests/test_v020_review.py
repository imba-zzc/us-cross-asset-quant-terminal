"""v0.2.0 的离线验收用例。使用本仓库 tests/conftest.py 的隔离环境。"""
from datetime import date
from math import log, sqrt
from statistics import NormalDist

import pytest

from app.analytics.advanced_vol import (
    calculate_implied_correlation_and_dispersion,
    estimate_risk_neutral_tail_probs,
)
from app.analytics.market_calendar import add_us_business_days
from app.analytics.pricing import bsm_delta
from app.analytics.volatility_surface import quote_iv
from app.config import settings
from app.db.repository import get_record_for_symbol_date, upsert_records
from app.models.dashboard import TickerSkewRecord
from app.services.analytics_service import (
    _backtest_inputs, get_peer_comparison, get_tri_pillar_overview,
)
from app.services.dashboard_service import _enrich_records_from_history
from app.services.history_service import get_ticker_history_data
from app.services.refresh_service import refresh_service

DAY = "2025-04-01"
FIXTURE = "SYNTHETIC_OFFLINE_AUDIT"


def _nearest(rec, side, target):
    # 本样本为完整、无重复的演示链。独立枚举合约，复用已验证的单张报价检查。
    chain = next(c for c in rec.chains if c.expiration == rec.expiration)
    tau = (date.fromisoformat(rec.expiration) - date.fromisoformat(DAY)).days / 365
    choices = []
    for q in chain.quotes:
        if q.option_type != side:
            continue
        solved = quote_iv(q, rec.underlying_price, tau, chain.rate, chain.carry)
        if not solved:
            continue
        iv, mid = solved
        delta = bsm_delta(rec.underlying_price, q.strike, tau, chain.rate, chain.carry, iv, side)
        choices.append((abs(delta - target), (q.ask - q.bid) / mid, q.strike, mid, iv, delta))
    return min(choices) if choices else None


def test_short_strangle_uses_contract_quotes(api_client):
    _, records = refresh_service.get_or_build_mock_snapshot(DAY)
    assert len(records) == 60  # 基线默认配置的覆盖保护
    targets = {"put": settings.TARGET_PUT_DELTA, "call": settings.TARGET_CALL_DELTA}
    problems, rejected = [], []
    priced = 0
    for rec in records:
        expected = {s: _nearest(rec, s, t) for s, t in targets.items()}
        res = api_client.post(f"/api/ticker/{rec.symbol}/strategy/evaluate", json={
            "template_id": "short_strangle", "valuation_date": DAY, "force_mock": True,
        })
        if any(v is None or v[0] > settings.MAX_DELTA_DISTANCE for v in expected.values()):
            rejected.append(rec.symbol)
            if res.status_code != 422 or not isinstance(res.json().get("detail"), dict):
                problems.append((rec.symbol, "expected explicit 422 for unavailable leg"))
            continue
        if res.status_code != 200:
            problems.append((rec.symbol, "unexpected rejection", res.status_code))
            continue
        body = res.json()
        legs = {x["option_type"]: x for x in body["legs"]}
        assert len(body["legs"]) == 2 and set(legs) == set(targets)
        priced += 1
        for side, leg in legs.items():
            _, _, strike, mid, iv, delta = expected[side]
            if (leg["strike"] != strike or abs(leg["entry_price"] - mid) > 1e-8
                    or abs(leg["iv"] - iv) > 5.1e-5 or leg["quantity"] != -1
                    or abs(leg["greeks"]["delta"] - delta) > 5.1e-5):
                problems.append((rec.symbol, side, "expected K/mid", strike, mid,
                                 "actual", leg["strike"], leg["entry_price"]))
        credit = sum(v[3] for v in expected.values()) * body["contract_multiplier"]
        if abs(body["net_entry_usd"] + credit) > .0051:
            problems.append((rec.symbol, "net premium", -credit, body["net_entry_usd"]))
    print("priced", priced, "rejected by independent check", rejected, "issues", len(problems))
    assert priced == len(records) - len(rejected) and priced > 0
    assert not problems, problems[:8]


def test_no_calendar_without_far_month(api_client, db_session):
    assert db_session.get_bind().url.database == ":memory:"
    _, records = refresh_service.get_or_build_mock_snapshot(DAY)
    rec = next(r for r in records if r.symbol == "NVDA")
    front = rec.model_copy(update={
        "provider": FIXTURE, "iv_90d": None, "term_dte": None, "term_expiration": None,
        "term_slope_30_90": None, "chains": [c for c in rec.chains if c.expiration == rec.expiration],
    })
    upsert_records(db_session, [front])
    res = api_client.post("/api/ticker/NVDA/strategy/evaluate", json={
        "valuation_date": DAY, "template_id": "calendar_spread",
    })
    body = res.json()
    assert res.status_code == 422, body.get("net_entry_usd")
    assert body["detail"]["code"] == "missing_term_structure"
    assert "pnl_matrix" not in body and "net_entry_usd" not in body


@pytest.mark.parametrize("gap", [None, 20], ids=["continuous", "missing_session"])
def test_vrp_same_day_across_five_paths(db_session, gap):
    assert db_session.get_bind().url.database == ":memory:"
    days = [add_us_business_days(date(2025, 1, 2), i).isoformat() for i in range(26)]
    rows = [
        TickerSkewRecord(
            valuation_date=d, symbol="SPY", provider=FIXTURE, status="valid",
            underlying_price=100 + i * .25 + (.35 if i % 2 else 0),
            atm_iv=.28, raw_put_skew_vol_points=2,
        )
        for i, d in enumerate(days[:25]) if i != gap
    ]
    db, last = db_session, days[24]
    upsert_records(db, rows)
    rec = get_record_for_symbol_date(db, "SPY", last)
    _enrich_records_from_history(db, [rec], last)
    hist = get_ticker_history_data(db, "SPY").history[-1]
    bt = _backtest_inputs(db, "SPY", 0, "all")[0]["SPY"][-1]
    peer = get_peer_comparison(db, ["SPY"])["latest"][-1]
    tri = get_tri_pillar_overview(db, as_of_date=days[25])["series"][-1]
    assert last == rec.valuation_date == hist.valuation_date == bt.valuation_date
    assert last == peer["date"] == tri["date"]
    values = [rec.vrp_vol_points, hist.vrp_vol_points, bt.vrp_vol_points,
              peer["vrp_vol"], tri["spy_vrp_vol"]]
    print("gap", gap, "VRP", values)
    assert values == [22.50 if gap is None else None] * 5


def test_tail_probabilities_scale_and_bsm():
    sigma, days = .4, 30
    std = sigma * sqrt(days / 365)
    exact = NormalDist().cdf((-log(1.10) - std**2 / 2) / std) * 100
    results = []
    for spot in (100., 150., 200., 300.):
        nodes = [dict(strike=spot * k, iv=sigma) for k in (.8, .9, 1., 1.1, 1.2)]
        out = estimate_risk_neutral_tail_probs(spot, spot, 0., 0., days, nodes)
        assert out["valid"] is True
        results.append(float(out["prob_up_10pct"]))
    print("BSM", exact, "computed", results)
    assert max(abs(x - exact) for x in results) <= .05
    assert max(results) - min(results) <= .01000001


@pytest.mark.parametrize("idx,raw,valid", [
    (.10, -1 / 3, True), (.30 / sqrt(3), 0., True), (.40, 13 / 6, False),
], ids=["negative", "zero", "infeasible"])
def test_implied_correlation_domain(idx, raw, valid):
    out = calculate_implied_correlation_and_dispersion(idx, [.30] * 3)
    if valid:
        assert out["implied_correlation"] == pytest.approx(raw, abs=5.1e-5)
        assert out["implied_correlation_pct"] == pytest.approx(100 * raw, abs=.051)
    else:
        assert out["implied_correlation"] is None
        assert out["implied_correlation_pct"] is None
        assert out["implied_correlation_raw"] == pytest.approx(raw, abs=1e-8)
        assert out["correlation_status"] == "infeasible"
    assert out["dispersion_vol_points"] == pytest.approx(round((.30 - idx) * 100, 2))
