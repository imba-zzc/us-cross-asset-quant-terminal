from datetime import date
from math import log, sqrt
from statistics import stdev

import pytest

from app.analytics.backtest import run_custom_signal_backtest
from app.analytics.market_calendar import add_us_business_days
from app.analytics.volatility_metrics import session_volatility
from app.db.repository import upsert_records
from app.models.dashboard import TickerSkewRecord
from app.services.analytics_service import _backtest_inputs, get_peer_comparison, get_tri_pillar_overview
from app.services.dashboard_service import _enrich_records_from_history
from app.services.history_service import get_ticker_history_data


def day(i):
    return add_us_business_days(date(2025, 1, 2), i).isoformat()


def observation(i, symbol="SPY"):
    return TickerSkewRecord(symbol=symbol, valuation_date=day(i), provider="SYNTHETIC_OFFLINE_AUDIT",
                            underlying_price=100 + i/4 + (.35 if i % 2 else 0), atm_iv=.28,
                            raw_put_skew_vol_points=2)


def expected(rows, n):
    px = [r.underlying_price for r in rows[-n-1:]]
    return round(stdev(log(b/a) for a, b in zip(px, px[1:])) * sqrt(252), 6)


def test_windows_revisions_and_closed_days():
    rows = [observation(i) for i in range(36)]
    other = [observation(i, "QQQ").model_copy(update={"underlying_price": 500 + i**2}) for i in range(36)]
    # Weekend, special closure and MLK Day must not create returns.
    noise = [observation(0).model_copy(update={"valuation_date": d, "underlying_price": 900.})
             for d in ("2025-01-05", "2025-01-09", "2025-01-20")]
    mixed = [v for pair in zip(reversed(rows), other) for v in pair] + noise
    vols = session_volatility(mixed, include_hv30=True)
    assert len(vols) == 72
    for i in (14, 15, 19, 20, 21, 22, 30, 35):
        for symbol, history in (("SPY", rows), ("QQQ", other)):
            v = vols[symbol, day(i)]
            assert v.hv20 == (expected(history[:i+1], 20) if i >= 15 else None)
            assert v.hv30 == (expected(history[:i+1], 30) if i >= 22 else None)
    corrected = rows[20].model_copy(update={"underlying_price": 110})
    revised = session_volatility([*mixed, corrected], as_of=day(21), include_hv30=True)
    assert max(d for _, d in revised) == day(21)
    assert revised["SPY", day(19)] == vols["SPY", day(19)]
    assert revised["SPY", day(21)].hv20 == expected([*rows[:20], corrected, rows[21]], 20)
    assert revised["QQQ", day(21)] == vols["QQQ", day(21)]


@pytest.mark.parametrize("bad", [0, -1, None, float("nan"), float("inf")])
def test_break_and_recovery(bad):
    rows = [observation(i) for i in range(46)]
    rows[20].underlying_price = bad
    vols = session_volatility(rows, include_hv30=True)
    assert vols["SPY", day(19)].vrp is not None
    assert all(vols["SPY", day(i)].vrp is None for i in range(20, 36))
    assert vols["SPY", day(36)].hv20 == expected(rows[21:37], 20)
    assert vols["SPY", day(42)].hv30 is None
    assert vols["SPY", day(43)].hv30 == expected(rows[21:44], 30)


def test_failed_chain_zero_vrp_and_short_warmup(db_session):
    rows = [observation(i) for i in range(32)]
    rows[-3].status = "missing_25d_call"
    rows[-1].atm_iv = expected(rows, 20)
    upsert_records(db_session, rows)
    last = rows[-1]
    _enrich_records_from_history(db_session, [last], day(31))
    assert (last.hv20, last.hv30) == (expected(rows, 20), expected(rows, 30))
    assert (last.vrp_vol_points, last.iv_rv_ratio) == (0, 1)
    hist = get_ticker_history_data(db_session, "SPY", limit=1)
    assert len(hist.history) == 1 and hist.history[0].vrp_vol_points == 0
    peer = get_peer_comparison(db_session, ["SPY"], lookback_days=1)
    assert peer["latest"][0]["vrp_vol"] == peer["series"][-1]["SPY__vrp_vol"] == 0
    assert all(p["date"] >= day(30) for p in peer["series"])
    full = get_peer_comparison(db_session, ["SPY"], lookback_days=0)
    assert full["series"][-3]["SPY__vrp_vol"] is None
    bt = _backtest_inputs(db_session, "SPY", 1, "all")[0]["SPY"]
    assert bt[-1].vrp_vol_points == 0 and bt[0].valuation_date >= day(30)
    full_bt = _backtest_inputs(db_session, "SPY", 0, "all")[0]["SPY"]
    assert not full_bt[-3].signal_valid and full_bt[-3].vrp_vol_points is None
    tri = get_tri_pillar_overview(db_session, lookback_days=1, as_of_date=day(32))
    assert tri["series"][-1]["date"] == day(31) and tri["series"][-1]["spy_vrp_vol"] == 0
    upsert_records(db_session, [observation(32), observation(33)])
    assert get_tri_pillar_overview(db_session, lookback_days=1, as_of_date=day(32))["series"] == tri["series"]
    assert get_ticker_history_data(db_session, "SPY", limit=1, as_of_date=day(31)) == hist
    all_obs = _backtest_inputs(db_session, "SPY", 0, "all")[0]
    assert run_custom_signal_backtest(all_obs, min_vrp=0, max_vrp=0, horizon=1)["samples"] == 1
    assert run_custom_signal_backtest({"SPY": full_bt[:14]}, min_vrp=0, horizon=1)["samples"] == 0


@pytest.mark.parametrize("bad", [None, 0., float("inf")])
def test_bad_spot_across_short_views(db_session, bad):
    rows = [observation(i) for i in range(25)]
    rows[20].underlying_price = bad
    upsert_records(db_session, rows)
    last = rows[-1]
    _enrich_records_from_history(db_session, [last], day(24))
    history = get_ticker_history_data(db_session, "SPY", limit=1).history[-1]
    comparison = get_peer_comparison(db_session, ["SPY"], lookback_days=1)
    bt = _backtest_inputs(db_session, "SPY", 1, "all")[0]["SPY"][-1]
    pillar = get_tri_pillar_overview(db_session, lookback_days=1, as_of_date=day(25))["series"][-1]
    assert last.hv20 is last.hv30 is last.iv_rv_ratio is history.hv20 is None
    assert comparison["latest"][-1]["date"] == pillar["date"] == day(24)
    assert last.vrp_vol_points is history.vrp_vol_points is bt.vrp_vol_points is None
    assert comparison["latest"][-1]["vrp_vol"] is comparison["series"][-1]["SPY__vrp_vol"] is None
    assert pillar["spy_vrp_vol"] is None
