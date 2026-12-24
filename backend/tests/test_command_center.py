"""Only isolated SQLite fixtures. No providers, desktop session or user database."""

from datetime import date
from types import SimpleNamespace as NS

import pytest
from sqlalchemy import event

from app.analytics.command_center import assess_five
from app.analytics.pillars import assess
from app.analytics.overview_signals import divergence_signals, option_signals, rank_signals
from app.config import settings

TODAY = date(2025, 5, 6)
DAY = "2025-05-05"
URL = "/api/overview/command-center"


def test_empty_read_only_and_legacy_contract(api_client, test_engine):
    legacy = "/api/analytics/tri-pillar"
    before = api_client.get(legacy).json()
    statements = []

    def record(conn, cursor, statement, *args):
        statements.append(statement.split()[0].upper())

    event.listen(test_engine, "before_cursor_execute", record)
    try:
        response = api_client.get(URL)
    finally:
        event.remove(test_engine, "before_cursor_execute", record)
    assert response.status_code == 200
    assert set(statements) <= {"SELECT", "PRAGMA"}
    data = response.json()
    assert data["valid_pillar_count"] == 0 and data["signals"] == []
    assert data["regime_clock"]["regime"] == "unavailable"
    assert all(v is None for v in data["market_pulse"].values())
    assert all(p["state"] == "unavailable" for p in data["pillars"].values())
    assert data["overall_coverage"] == 0 and data["confidence"] == "low"
    assert data["portfolio_summary"]["position_count"] == 0
    assert all(x is None for x in data["portfolio_summary"]["totals"].values())
    assert len(data["data_freshness"]) == len(data["pillars"]) == 5
    assert all(0 <= e["days_until"] <= 14 for e in data["upcoming_catalysts"])
    assert "THETADATA FREE EOD · 1-DAY DELAYED" in data["option_source"]
    assert api_client.get(legacy).json() == before
    assert api_client.get(URL + "?pillar=unknown").status_code == 422


def inputs():
    obs = (DAY, 0, 1)
    tri = assess(TODAY, obs, obs, obs, obs, obs)
    indices = [
        NS(
            index_id=s,
            as_of_date=DAY,
            pe=NS(latest=20, percentile=45, sample_count=100),
            fcf_yield_pct=NS(latest=0),
            constituent_count=100,
            covered_pe=90,
            covered_fcf=80,
        )
        for s in ("SPX", "NDX", "DJI")
    ]
    cta = NS(as_of_date=DAY, cta_position_pct=0, regime="neutral")
    contracts = [NS(as_of_date=DAY, symbol=s, cta_position_pct=0) for s in ("ES", "NQ", "RTY", "YM")]
    week = NS(report_date="2025-04-29", lev_missing=[], lev_funds_net_notional_b=0)
    positioning = NS(
        metadata=NS(cftc_as_of_date=None),
        cta_composite_card=cta,
        cta_contracts=contracts,
        cftc_equity_aggregate=[week],
        diagnosis=NS(equity_lev_percentile_3y=50),
    )
    return tri, NS(indices=indices), positioning


def test_all_normal_and_zero_is_preserved():
    tri, val, pos = inputs()
    result = assess_five(tri, val, pos)
    assert result["regime_clock"]["regime"] == "broad_risk_on"
    assert result["valid_pillar_count"] == 5
    assert result["pillars"]["valuation"]["metrics"]["spx_fcf_yield_pct"] == 0
    assert result["pillars"]["positioning"]["metrics"]["cftc_net_notional_b"] == 0
    assert "metrics" not in tri["pillars"]["options"]


@pytest.mark.parametrize("idx", range(5))
def test_one_stale_cannot_clear(idx):
    tri, val, pos = inputs()
    old = "2024-01-03"
    if idx < 3:
        observations = [(DAY, 0, 1)] * 5
        observations[(0, 1, 3)[idx]] = (old, 0, 1)
        tri = assess(TODAY, *observations)
    elif idx == 3:
        val.indices[1].as_of_date = old
    else:
        pos.cftc_equity_aggregate[0].report_date = old
    data = assess_five(tri, val, pos)
    assert data["stale_pillars"] == [list(data["pillars"])[idx]]
    assert data["regime_clock"]["regime"] != "broad_risk_on"
    assert data["valid_pillar_count"] == 4


def test_coverage_partial_week_and_independent_warning(monkeypatch):
    tri, val, pos = inputs()
    val.indices[2].covered_pe = 2
    pos.cftc_equity_aggregate[0].lev_missing = ["YM"]
    pos.diagnosis.equity_lev_percentile_3y = 100
    res = assess_five(tri, val, pos)
    assert res["missing_pillars"] == ["valuation", "positioning"]
    assert res["regime_clock"]["regime"] == "insufficient_data"
    assert res["pillars"]["positioning"]["metrics"]["cftc_percentile_3y"] is None
    assert res["pillars"]["positioning"]["metrics"]["cftc_net_notional_b"] is None
    monkeypatch.setattr(settings, "PILLAR_PE_HIGH", 88)
    val.indices[2].pe.percentile = 88
    res = assess_five(tri, val, pos)
    assert res["stressed_pillars"] == ["valuation"] and res["confidence"] == "low"
    assert res["regime_clock"]["regime"] == "partial_stress"
    pos.cta_composite_card.cta_position_pct = -90
    assert assess_five(tri, val, pos)["stressed_pillars"] == ["valuation", "positioning"]


@pytest.mark.parametrize("pct", [0, 15, 85, 100])
def test_cftc_extremes_and_cta_age(pct):
    tri, val, pos = inputs()
    pos.diagnosis.equity_lev_percentile_3y = pct
    pos.cta_composite_card.as_of_date = "2025-03-01"
    data = assess_five(tri, val, pos)
    assert data["stale_pillars"] == data["stressed_pillars"] == ["positioning"]
    assert data["pillars"]["positioning"]["metrics"]["cftc_percentile_3y"] == pct


def test_rank_filters_and_aligned_pairs():
    row = NS(
        symbol="NVDA", valuation_date=DAY, skew_score=0, iv_rank=None, vrp_vol_points=12, term_slope_30_90=1
    )
    pair = dict(
        option_symbol="NVDA",
        latest_option_date=DAY,
        latest_cds_date=DAY,
        cds_stale=False,
        cds_5y_bps=42,
        divergence_signal="options_leading_stress",
        divergence_z=-3,
        merton_residual_bps=50,
        atm_iv_pct=22,
        put_25d_iv_pct=27,
    )
    rows = list(option_signals([row])) + list(divergence_signals(TODAY, [pair], 180))
    ranked = rank_signals(rows, None, None, 10)
    assert len(ranked) == 5 and ranked == rank_signals(reversed(rows), None, None, 10)
    assert ranked[0]["href"] == "/analytics?tab=cross-asset&symbol=NVDA"
    assert rank_signals(rows, "options", "info", 1)[0]["metric_value"] == 0
    assert not list(divergence_signals(TODAY, [dict(pair, latest_cds_date="2025-05-02")], 180))


def test_endpoint_uses_real_eod_projection_and_encoded_links(api_client, db_session, monkeypatch):
    from app.db.models import OptionSkewRecordDB, CtaPositioningRecordDB, CalendarEventDB, WatchlistGroupDB
    from app.services import analytics_service, calendar_service

    monkeypatch.setattr(analytics_service, "us_eastern_today", lambda: TODAY)
    monkeypatch.setattr(calendar_service, "us_eastern_today", lambda: TODAY)
    db_session.add_all(
        [
            OptionSkewRecordDB(symbol="NVDA", valuation_date=DAY, atm_iv=0.32, raw_put_skew_vol_points=25),
            OptionSkewRecordDB(symbol="SPY", valuation_date=DAY, atm_iv=0.2, raw_put_skew_vol_points=0),
            OptionSkewRecordDB(symbol="QQQ", valuation_date=DAY, provider="MockProvider", atm_iv=0.9),
            OptionSkewRecordDB(symbol="SPY", valuation_date=TODAY.isoformat(), atm_iv=0.6),
            CtaPositioningRecordDB(symbol="ES", obs_date=DAY, asset_class="equities", cta_position_pct=90),
            WatchlistGroupDB(group_id="default", name="My list", symbols_json='["MYWATCH"]'),
            CalendarEventDB(
                symbol="MYWATCH", event_type="earnings", event_date="2025-05-08", title="MYWATCH"
            ),
            CalendarEventDB(
                symbol="OUTSIDE", event_type="earnings", event_date="2025-05-08", title="OUTSIDE"
            ),
        ]
    )
    db_session.commit()
    monkeypatch.setattr(settings, "SKEW_SCORE_METHOD", "cross_sectional_percentile")
    legacy = api_client.get("/api/analytics/tri-pillar").json()
    data = api_client.get(URL).json()
    assert data["market_pulse"]["spy_atm_iv_pct"] == 20
    assert data["market_pulse"]["qqq_atm_iv_pct"] is None
    assert [e["symbol"] for e in data["upcoming_catalysts"] if e["event_type"] == "earnings"] == ["MYWATCH"]
    assert any(r["href"] == "/positioning" for r in data["signals"])
    assert data["data_freshness"]["positioning"]["date"] == DAY
    assert data["pillars"]["positioning"]["date"] is None
    assert data["market_pulse"]["cta_position_pct"] is None
    options = api_client.get(URL + "?pillar=options").json()["signals"]
    assert options and all(r["href"] == "/options?inspect=" + r["symbol"] for r in options)
    assert api_client.get("/api/analytics/tri-pillar").json() == legacy
    for key, pillar in legacy["pillars"].items():
        assert all(data["pillars"][key][k] == v for k, v in pillar.items())


def test_absent_week_cannot_reuse_prior_report_or_apply_thin_cta():
    tri, val, pos = inputs()
    pos.metadata.cftc_as_of_date = TODAY.isoformat()
    pos.cta_contracts = pos.cta_contracts[:1]
    result = assess_five(tri, val, pos)
    indicators = result["pillars"]["positioning"]["indicators"]
    assert [i["state"] for i in indicators] == ["insufficient_data", "insufficient_data"]
    assert indicators[1]["value"] is None and indicators[1]["coverage"] == 0
    assert result["regime_clock"]["regime"] != "broad_risk_on"


def test_latest_dated_valuation_and_strict_portfolio(api_client, db_session, monkeypatch):
    from datetime import timedelta
    from app.db.models import IndexValuationSeriesDB, PortfolioPositionDB
    from app.services import analytics_service, valuation_service

    monkeypatch.setattr(analytics_service, "us_eastern_today", lambda: TODAY)
    monkeypatch.setattr(valuation_service, "us_eastern_today", lambda: TODAY)
    db_session.add(PortfolioPositionDB(symbol="NVDA", asset_type="stock", quantity=1))
    for index, obs in enumerate(range(60, -1, -1)):
        day = (TODAY - timedelta(weeks=obs)).isoformat()
        db_session.add(
            IndexValuationSeriesDB(
                index_id="SPX",
                basis="ex_financials",
                obs_date=day,
                pe=index + 1,
                fcf_yield_pct=0,
                constituent_count=10,
                covered_pe=9,
                covered_fcf=8,
            )
        )
    db_session.commit()
    result = api_client.get(URL + "?pillar=valuation&severity=warning").json()
    assert result["stressed_pillars"] == ["valuation"]
    assert result["market_pulse"]["spx_pe"] == 61
    assert result["signals"][0]["href"] == "/valuation"
    risk = result["portfolio_summary"]
    assert risk["strict"] and risk["position_count"] == 1 and risk["warning_count"] > 0
    assert risk["totals"]["net_delta_usd"] is None


def test_zero_liquidity_and_pivot_signals_exclude_stale_values():
    from app.analytics.overview_signals import macro_signals

    tri, val, pos = inputs()
    assessed = assess_five(tri, val, pos)["pillars"]
    card = NS(
        id="funder",
        status="stress",
        latest_value=0,
        latest_date=DAY,
        is_stale=False,
        threshold_bands=[],
        stress_score=90,
        name_zh="压力",
        name_en="Stress",
        unit="bp",
        source_name="FRED",
    )
    contract = NS(
        as_of_date=DAY,
        symbol="ES",
        cta_position_pct=0,
        price=10,
        nearest_pivot_price=10,
        nearest_pivot_dist_pct=0,
    )
    week = NS(symbol="NQ", percentile_3y=85, report_date=DAY, stat_unit="pct_oi", report_type="tff")
    dashboard = NS(cta_composite_card=contract, cta_contracts=[], cftc_contracts=[week])

    def rows():
        return list(
            macro_signals(
                TODAY, NS(indicators=[card]), assessed["valuation"], assessed["positioning"], dashboard
            )
        )

    assert [s["metric_value"] for s in rows()] == [0, 0, 85]
    assert rows()[0]["href"] == "/liquidity?indicator=funder"
    card.is_stale = True
    contract.as_of_date = week.report_date = "2025-03-03"
    assert rows() == []
