"""Synthetic, date-bounded macro replay with real service and SQLite paths."""
from datetime import date, timedelta

from app.analytics.liquidity_metrics import (build_liquidity_dashboard, compute_derived_series_map,
                                             compute_daily_liquidity_stress_history)
from app.config import settings
from app.db.liquidity_repository import upsert_liquidity_points, get_liquidity_series_map
from app.db.repository import upsert_records
from app.models.dashboard import TickerSkewRecord
from app.models.liquidity import LiquidityRawPoint
from app.services.analytics_service import (
    get_regime_backtest, get_custom_signal_backtest, get_tri_pillar_overview, _backtest_inputs,
)


def day(i):
    return (date(2025, 4, 1) + timedelta(days=i)).isoformat()


def points(key, *values):
    return [LiquidityRawPoint(series_id=key, obs_date=day(i), value=v, source=key) for i, v in values]


def test_srf_daily_priority_and_prefixes():
    end = settings.LIQUIDITY_STALE_DAILY_DAYS + 6
    raw = {
        "fred_rpontsyd": points("fred_rpontsyd", (3, 1), (0, 20), (1, 9), (2, 4), (4, 2)),
        "nyfed_srf": points("nyfed_srf", (4, None), (2, float("nan")), (1, 0), (3, float("inf"))),
        "fred_rrpontsyd": points("fred_rrpontsyd", (5, 90)),
        "fred_hy_oas": points("fred_hy_oas", *((i, 4) for i in range(end + 1))),
        "yahoo_move": points("yahoo_move", *((i, 100) for i in range(end + 1))),
    }
    dash = build_liquidity_dashboard(raw, today=date.fromisoformat(day(0)))
    card = next(c for c in dash.indicators if c.id == "srf_usage")
    assert card.source_series == "RPONTSYD" and card.latest_meta["fallback"]
    assert card.latest_meta["source_date"] == day(0)
    pts = compute_derived_series_map(raw)["srf_usage"]
    assert [p.value for p in pts] == [20, 0, 4, 1, 2]
    assert [p.meta["fallback"] for p in pts] == [True, False, True, True, True]
    assert all(p.meta["source_series"] == p.source and p.meta["source_date"] == p.obs_date for p in pts)
    hist = compute_daily_liquidity_stress_history(raw)
    assert (hist[0]["composite_stress"], hist[0]["regime"], hist[0]["coverage"]) == (62.3, "caution", .6)
    assert hist[-1]["coverage"] == .4
    for d in (day(0), day(1), day(3), day(end)):
        prefix = {k: [p for p in rows if p.obs_date <= d] for k, rows in raw.items()}
        assert compute_daily_liquidity_stress_history(prefix) == [x for x in hist if x["date"] <= d]


def test_macro_replay_and_same_date_revision(db_session):
    db = db_session
    upsert_records(db, [TickerSkewRecord(
        provider="OFFLINE", symbol="NVDA", status="valid", valuation_date=day(i),
        underlying_price=100+i, atm_iv=.4, raw_put_skew_vol_points=5,
    ) for i in range(4)])
    upsert_liquidity_points(db, [points(k, (0, v))[0] for k, v in
                                [("fred_rpontsyd", 20), ("fred_hy_oas", 4), ("yahoo_move", 100)]])
    args = dict(symbol="NVDA", as_of_date=day(3), liquidity_filter="caution")

    def replay():
        return (_backtest_inputs(db, lookback_days=0, **args)[1],
                get_custom_signal_backtest(db, horizon=2, **args),
                get_regime_backtest(db, horizons=[2], **args),
                get_tri_pillar_overview(db, as_of_date=day(3))["snapshot"])

    initial = replay()
    assert initial[0] == {day(0): "caution"}
    assert initial[1]["samples"] == 1
    assert sum(r["horizons"]["2d"]["samples"] for r in initial[2]["regimes"]) == 1
    upsert_liquidity_points(db, [points(k, (6, v))[0] for k, v in
                                [("nyfed_srf", 0), ("fred_hy_oas", 4), ("yahoo_move", 100)]])
    assert replay() == initial
    assert "nyfed_srf" not in get_liquidity_series_map(db, end_date=day(3))
    upsert_liquidity_points(db, points("fred_rpontsyd", (0, 0)))
    assert replay()[0][day(0)] != "caution"
