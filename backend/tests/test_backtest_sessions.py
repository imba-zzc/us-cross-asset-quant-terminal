"""Session and portfolio invariants. All prices here are isolated test fixtures."""
from dataclasses import replace
import math
import statistics

import pytest

from app.analytics.backtest import BacktestObs, run_custom_signal_backtest, run_regime_forward_backtest
from app.config import settings
from app.db.repository import upsert_records
from app.models.dashboard import TickerSkewRecord


# Includes the MLK weekend. Jan 19 is not an equity trading session.
DAYS = ["2026-01-15", "2026-01-16", "2026-01-20", "2026-01-21",
        "2026-01-22", "2026-01-23", "2026-01-26", "2026-01-27", "2026-01-28"]


def series(prices, signals=(0,), symbol="AMD"):
    return [BacktestObs(symbol, day, px, 90 if i in signals else 40, 20, .2 + i / 100, i)
            for i, (day, px) in enumerate(zip(DAYS, prices))]


def custom(rows, h=2, **kwargs):
    return run_custom_signal_backtest({"AMD": rows}, horizon=h, min_skew_score=80, **kwargs)


def stats(rows, h=2, **kwargs):
    result = run_regime_forward_backtest({"AMD": rows}, horizons=(h,), **kwargs)
    return result["low_high"]["horizons"][f"{h}d"]


def test_signal_known_next_session_price_only_marks_and_true_drawdown():
    rows = series([50, 100, 150, 120])
    rows[2] = replace(rows[2], signal_valid=False)
    # A malformed weekend/holiday quote must not alter any session index.
    rows.insert(2, replace(rows[0], valuation_date="2026-01-19", underlying_price=999))
    trade = custom(rows)["recent_trades"][0]
    assert (trade["signal_date"], trade["entry_date"], trade["exit_date"]) == (DAYS[0], DAYS[1], DAYS[3])
    assert trade["return_pct"] == 20
    assert trade["iv_change_vol"] == 2
    result = stats(rows)
    assert result["avg_return_pct"] == 20
    assert result["avg_max_drawdown_pct"] == -20  # 150 to 120, despite a gain since entry
    assert result["avg_skew_change_vol"] == 2
    rows[-1] = replace(rows[-1], signal_valid=False)
    assert stats(rows)["samples"] == 1
    assert stats(rows)["avg_iv_change_vol"] is None
    assert custom(rows)["avg_iv_change_vol"] is None


@pytest.mark.parametrize("missing", [1, 2, 3])
def test_gaps_never_roll_to_later_price(missing):
    rows = series([100, 101, 102, 103, 104, 105])
    del rows[missing]
    assert stats(rows)["samples"] == 0
    assert stats(rows)["skipped_missing_prices"] == 1
    res = custom(rows)
    assert res["samples"] == 0 and res["avg_return_pct"] is None
    assert res["max_equity_drawdown_pct"] is None
    if missing == 1:
        assert res["skipped_missing_entry"] == 1 and res["equity_curve"] == []
    else:
        assert res["equity_gap_date"] == DAYS[missing]
        assert res["equity_curve"][-1]["date"] == DAYS[missing - 1]


def test_sparse_hyg_and_missing_previous_session():
    rows = series([100] * 7, signals=(2,))
    del rows[1]
    assert stats(rows, transitions_only=True)["samples"] == 0
    sparse = [replace(r, valuation_date=d) for r, d in zip(rows, [
        "2025-11-26", "2025-12-15", "2025-12-18", "2026-03-16", "2026-09-15", "2026-11-27"])]
    assert run_custom_signal_backtest({"HYG": sparse}, horizon=5)["samples"] == 0


def test_same_symbol_cooldown_uses_entry_sessions_even_if_exit_missing():
    rows = series([100, 110, None, 130, 140, 150, 160, 170], signals=(0, 2, 4))
    result = custom(rows, cooldown_days=4)
    assert [t["signal_date"] for t in result["recent_trades"]] == [DAYS[4]]
    assert result["equity_status"] == "missing_mark"
    assert stats(rows, cooldown_days=4)["samples"] == 1


def test_overlapping_positions_share_capital_daily_no_forward_booking():
    a = series([50, 100, 110, 121, 130])
    b = series([100, 100, 100, 90, 99], signals=(1,), symbol="SPY")
    res = run_custom_signal_backtest({"AMD": a, "SPY": b}, horizon=2, min_skew_score=80)
    assert res["samples"] == 2
    assert [pt["equity"] for pt in res["equity_curve"]] == [100, 110, 110, 121]
    assert [pt["active_positions"] for pt in res["equity_curve"]] == [0, 1, 2, 1]
    # An unobservable future gap must not change allocation or returns before the gap.
    b[-1] = replace(b[-1], underlying_price=None)
    gap = run_custom_signal_backtest({"AMD": a, "SPY": b}, horizon=2, min_skew_score=80)
    assert gap["equity_curve"] == res["equity_curve"][:-1]
    assert gap["equity_status"] == "missing_mark" and gap["sharpe_approx"] is None


def test_daily_sharpe_includes_cash_and_no_fake_profit_factor():
    rows = series([99, 100, 110, 121, 100, 100, 90, 108], signals=(0, 4))
    result = custom(rows, cooldown_days=0)
    returns = [.1, .1, 0, 0, -.1, .2]
    expected = statistics.fmean(returns) / statistics.stdev(returns) * math.sqrt(252)
    assert result["sharpe_approx"] == round(expected, 2)
    assert result["max_equity_drawdown_pct"] == -10
    assert result["profit_factor"] is None
    assert result["equity_curve"][-1]["equity"] == 130.68
    short = custom(rows, cooldown_days=0, direction="short")
    assert short["equity_curve"][1]["equity"] == 90
    assert short["profit_factor"] == 0


def test_api_rejected_option_rows_are_prices_only_and_replay_is_bounded(api_client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "iv_ranges", {"AMD": {"low": .20, "high": .40}})
    monkeypatch.setattr(settings, "MIN_HISTORY_FOR_ROLLING_52W", 3)
    records = [TickerSkewRecord(symbol="AMD", valuation_date=d, status="valid" if i == 0 else "delta_too_far",
                                raw_put_skew_vol_points=5, atm_iv=.24, iv_rank=99, underlying_price=px)
               for i, (d, px) in enumerate(zip(DAYS, [60, 100, 110, 115, 120]))]
    upsert_records(db_session, records)
    url = "/api/analytics/backtest/custom?symbol=AMD&horizon=2&cooldown_days=0"
    res = api_client.get(url).json()
    assert res["samples"] == 1 and res["avg_return_pct"] == 15
    assert res["recent_trades"][0]["entry_date"] == DAYS[1]
    replay = api_client.get(url + "&as_of_date=" + DAYS[2]).json()
    assert replay["samples"] == 0 and replay["open_positions"] == 1
    assert replay["equity_curve"][-1]["date"] == DAYS[2]
    regime = api_client.get("/api/analytics/backtest?symbol=AMD&horizons=2").json()
    assert sum(r["horizons"]["2d"]["samples"] for r in regime["regimes"]) == 1
    assert sum(r["horizons"]["2d"]["samples"] for r in regime["regimes"]
               if r["regime_key"].startswith("low_")) == 1
    bounded = api_client.get("/api/analytics/backtest?symbol=AMD&horizons=2&as_of_date=" + DAYS[2]).json()
    assert sum(r["horizons"]["2d"]["samples"] for r in bounded["regimes"]) == 0
    assert api_client.get(url + "&direction=unknown").status_code == 422
