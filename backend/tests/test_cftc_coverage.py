"""Synthetic weekly reports. Absolute notionals are in billions of USD."""
from datetime import date, timedelta

import pytest

from app.analytics.positioning_engine import (
    CONTRACT_BY_SYMBOL, build_asset_class_summaries, build_equity_aggregate_cftc_series,
    build_executive_diagnosis, build_cftc_contract_card,
)


def day(i):
    return (date(2025, 1, 7) + timedelta(weeks=i)).isoformat()


def panel(n=12):
    return {symbol: [dict(report_date=day(i), report_mode="futures_only", est_notional_b=value,
                          underlying_price=1000, asset_mgr_net=100000, dealer_net=-100000)
                     for i in range(n)]
            for symbol, value in zip(("ES", "NQ", "RTY", "YM", "VX"), (-30, 40, 5, 5, 500))}


def diagnosis(rows):
    return build_executive_diagnosis(None, [], [], build_equity_aggregate_cftc_series(rows))


def test_four_contract_gaps_recovery_and_mode():
    rows = panel()
    before = diagnosis(rows)
    assert (before.equity_lev_notional_b, before.equity_lev_wow_b, before.equity_lev_percentile_3y) == (20, 0, 50)
    nq = rows["NQ"].pop()
    rows["NQ"].append(dict(nq, report_mode="combined"))
    partial = build_equity_aggregate_cftc_series(rows)
    assert len(partial) == 12 and partial[-1].lev_missing == ["NQ"]
    assert partial[-1].es_net_b == -30 and partial[-1].nq_net_b is None
    assert build_equity_aggregate_cftc_series(rows, "combined")[0].lev_missing == ["ES", "RTY", "YM"]
    after = diagnosis(rows)
    assert after.equity_lev_notional_b is after.equity_lev_wow_b is None
    assert after.equity_lev_zscore_3y is after.equity_lev_percentile_3y is None
    assert after.equity_lev_regime == "unavailable" and "3/4" in after.narrative_en
    cards = [build_cftc_contract_card(CONTRACT_BY_SYMBOL[k], v, "futures_only") for k, v in rows.items()]
    eq = build_asset_class_summaries([], cards)[0]
    assert eq.cftc_total_notional_b is eq.cftc_avg_percentile is eq.cftc_crowded_count is None
    for k, v in panel(13).items():
        rows[k].append(v[-1])
    assert diagnosis(rows).equity_lev_notional_b == 20 and diagnosis(rows).equity_lev_wow_b is None
    for records in rows.values():
        records.pop(-2)
    assert diagnosis(rows).equity_lev_wow_b is None


def test_independent_groups_and_zero():
    rows = panel(1)
    rows["NQ"][0].update(est_notional_b=20, dealer_net=float("inf"))
    point = build_equity_aggregate_cftc_series(rows)[0]
    assert point.lev_funds_net_notional_b == 0 and point.asset_mgr_net_notional_b == 12.5
    assert point.dealer_net_notional_b is None and point.dealer_missing == ["NQ"]
    rows["ES"][0].update(underlying_price=0, est_notional_b=float("nan"))
    assert build_equity_aggregate_cftc_series(rows)[0].asset_mgr_missing == ["ES"]
    rows["ES"][0].update(underlying_price=1000)
    point = build_equity_aggregate_cftc_series(rows)[0]
    assert point.lev_missing == ["ES"] and point.asset_mgr_net_notional_b == 12.5
    assert "NaN" not in point.model_dump_json()


def card(rows):
    return build_cftc_contract_card(CONTRACT_BY_SYMBOL["ES"], rows[::-1], "futures_only")


def test_policy_whole_series_units_and_missing_latest():
    rows = [dict(report_date=day(i), open_interest=10000, focus_net=100*i, focus_pct_oi_net=i)
            for i in range(1, 13)]
    rows[4].update(open_interest=None, focus_pct_oi_net=None)
    c = card(rows)
    assert (c.stat_unit, c.samples_3y, c.zscore_3y, c.percentile_3y) == ("pct_oi", 11, 1.43, 100)
    rows[-1].update(focus_pct_oi_net=float("nan"))
    assert card(rows).focus_pct_oi_net == 12
    rows[-1].update(open_interest=0)
    c = card(rows)
    assert (c.stat_unit, c.samples_3y, c.zscore_3y, c.percentile_1y) == ("contracts", 12, 1.53, 100)
    rows[-1].update(focus_net=0)
    assert card(rows).percentile_3y == 0
    rows[-1].update(focus_net=None)
    c = card(rows)
    assert c.stat_unit is c.zscore_3y is c.percentile_3y is c.percentile_1y is None


@pytest.mark.parametrize("n", [1, 9, 10, 160])
def test_window_before_filtering_and_ties(n):
    rows = [dict(report_date=day(i), focus_pct_oi_net=0) for i in range(n)]
    if n > 52:
        rows[-2]["focus_pct_oi_net"] = None
    rows.append(dict(report_date=day(n), focus_pct_oi_net=100, report_mode="combined"))
    c = card(rows)
    assert c.zscore_3y is None and c.percentile_1y == (50 if n > 1 else None)
    assert (c.samples_1y, c.samples_3y) == ((51, 155) if n > 52 else (n, n))
    if n == 9:
        rows[0]["focus_pct_oi_net"] = 1
        assert card(rows).zscore_3y is None
