"""Actual ASGI routes and engine, isolated SQLite, no production state."""

import json
import httpx
import pytest
from jsonschema import Draft202012Validator

from app.main import app
from quant_terminal_mcp.server import TOOLS, invoke

DAY = "2025-04-01"
DEMO = dict(symbol="NVDA", valuation_date=DAY, data_mode="demo")
EMPTY = {
    "get_data_health": {},
    "screen_options": {},
    "get_ticker_analysis": {"symbol": "NVDA"},
    "compare_tickers": {"symbols": ["MSFT", "NVDA"]},
    "get_cross_asset_divergence": {},
    "get_index_valuation": {"index_id": "NDX"},
    "get_positioning": {},
    "get_macro_regime": {},
    "run_signal_backtest": {"symbol": "ALL"},
}


async def call(terminal, name, **args):
    res = await invoke(terminal, name, args)
    obj = res.structured_content
    assert obj == json.loads(res.content[0].text)
    Draft202012Validator(TOOLS[name].declare(name).output_schema).validate(obj)
    if res.is_error:
        # Re-run with test data to expose validation failures locally.
        spec = TOOLS[name]
        request = spec.request.model_validate(args)
        raw = await terminal.fetch(request)
        spec.envelope(tool=name, **spec.project(request, raw))
        pytest.fail(obj)
    TOOLS[name].request.model_validate(obj["request"])
    return obj


async def direct(path, **params):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1", headers={"X-UQT-Research": "1"}
    ) as client:
        if path.endswith("/evaluate"):
            return (await client.post("/api/" + path, json=params)).json()
        return (await client.get("/api/" + path, params=params)).json()


@pytest.mark.anyio
@pytest.mark.parametrize("name,args", EMPTY.items())
async def test_empty(terminal, readonly, name, args):
    readonly()
    result = await call(terminal, name, **args)
    assert result["status"] == "no_data"


@pytest.mark.anyio
async def test_demo(terminal, readonly):
    readonly()
    result = await call(terminal, "get_ticker_analysis", **DEMO, include_evidence=True)
    assert "DEMO DATA" in result["provenance"]["source"]
    data = result["data"]
    api = await direct("ticker/NVDA", valuation_date=DAY, force_mock=True)
    for side in ("put", "call"):
        wing = side + "_contract_details"
        assert data["evidence"][wing]["source_contracts"] == api[wing]["source_contracts"]
        assert data[side + "_25d_iv"] == api[side + "_25d_iv"]
    assert data["raw_put_skew_vol_points"] == pytest.approx(
        100 * (data["put_25d_iv"] - data["call_25d_iv"]), abs=0.0051
    )
    screen = await call(terminal, "screen_options", data_mode="demo", valuation_date=DAY, symbols=["NVDA"])
    assert screen["data"]["items"][0]["iv_rank"] == api["iv_rank"]


@pytest.mark.anyio
async def test_history(terminal, history):
    from synthetic import END, EVALUATION

    health = await call(terminal, "get_data_health", symbols=["MSFT"])
    api = await direct("analytics/data-health")
    assert health["data"]["options"]["latest_date"] == api["options"]["latest_date"] == END
    assert health["data"]["tickers"][0]["rolling_samples"] == 35
    screen = await call(terminal, "screen_options", symbols=["MSFT", "ORCL", "NVDA"], min_iv_rank=70)
    api = await direct("dashboard")
    expected = {x["symbol"]: x["iv_rank"] for x in api["items"] if x["iv_rank"] >= 70}
    assert "MSFT" in expected
    assert {x["symbol"]: x["iv_rank"] for x in screen["data"]["items"]} == expected
    syms = ["MSFT", "NVDA", "BRK.B"]
    comp = await call(terminal, "compare_tickers", symbols=syms)
    latest = (await direct("analytics/compare", symbols=",".join(syms)))["latest"]
    assert comp["data"]["missing_symbols"] == ["BRK.B"]
    assert comp["data"]["dates_aligned"] is False
    for row, card in zip(comp["data"]["latest"], latest, strict=True):
        assert all(row[k] == card[k] for k in row)
    cross = await call(terminal, "get_cross_asset_divergence", symbol="MSFT", as_of_date=EVALUATION)
    pair = (await direct("analytics/cross-asset", symbol="MSFT", as_of_date=EVALUATION))["focus_pair"]
    assert pair["latest_option_date"] == END and pair["latest_cds_date"] == EVALUATION
    assert pair["aligned_points"] == pair["atm_aligned_points"] == 34
    assert all(pair[k] == v for k, v in cross["data"]["pairs"][0].items())
    absent = await call(terminal, "get_cross_asset_divergence", symbol="XYZ")
    assert absent["status"] == "no_data" and "MSFT" not in json.dumps(absent)


@pytest.mark.anyio
@pytest.mark.parametrize("evaluation,previous", [("2025-04-07", "2025-04-04"), ("2025-04-21", "2025-04-17")])
async def test_calendar(terminal, history, evaluation, previous):
    params = dict(as_of_date=evaluation)
    cross = await call(terminal, "get_cross_asset_divergence", symbol="MSFT", **params)
    assert cross["data"]["pairs"][0]["latest_option_date"] == previous
    data = (await call(terminal, "get_macro_regime", **params))["data"]
    actual = await direct("analytics/tri-pillar", **params)
    assert data["evaluated_on"] == evaluation and data["as_of_dates"]["options"] == previous
    assert data["pillars"] == actual["pillars"]
    assert data["overall_coverage"] == actual["overall_coverage"]
    assert data["regime_clock"]["regime"] != "risk_on_abundant" and data["missing_pillars"]


@pytest.mark.anyio
async def test_backtests(terminal, history):
    from synthetic import DAYS, END

    args = dict(symbol="MSFT", min_iv_rank=70, as_of_date=END, horizon=20)
    data = (await call(terminal, "run_signal_backtest", **args))["data"]
    raw = await direct("analytics/backtest/custom", **args, lookback_days=365)
    custom = data["custom"]
    assert custom["samples"] > 0 and custom["open_positions"] > 0
    assert data["entry_lag_sessions"] == 1 and data["return_basis"] == "underlying_price_return"
    assert all(raw[k] == v for k, v in custom.items() if k != "last_completed_trade")
    trade = custom["last_completed_trade"]
    assert DAYS.index(trade["entry_date"]) == DAYS.index(trade["signal_date"]) + 1
    assert DAYS.index(trade["exit_date"]) == DAYS.index(trade["entry_date"]) + 20
    assert data["date_start"] is data["date_end"] is None
    args = dict(symbol="MSFT", as_of_date=DAYS[4], min_vrp=-100)
    no = await call(terminal, "run_signal_backtest", **args)
    assert no["data"]["custom"]["equity_status"] == "no_entries"
    assert no["data"]["custom"]["avg_return_pct"] is None
    study = await call(terminal, "run_signal_backtest", study="regime", symbol="ALL")
    actual = await direct("analytics/backtest", symbol="ALL", lookback_days=365)
    assert study["data"]["thresholds"] == actual["thresholds"]
    assert study["coverage"]["populated_cells"] > 0
    for row, source in zip(study["data"]["regimes"], actual["regimes"], strict=True):
        assert row["horizons"] == source["horizons"]


@pytest.mark.anyio
@pytest.mark.parametrize("mode,pe", [("point_in_time", 25), ("restated", 35)])
async def test_valuation(terminal, history, mode, pe):
    raw = await direct("valuation/dashboard", mode=mode)
    card = next(x for x in raw["indices"] if x["index_id"] == "NDX")
    obj = await call(terminal, "get_index_valuation", index_id="NDX", mode=mode)
    data = obj["data"]
    assert data["metadata"]["mode"] == mode and data["metadata"]["survivorship_bias"]
    assert data["index"]["pe"]["latest"] == pe
    for key in ("pe", "pb", "ps", "pcf", "p_fcf", "fcf_yield_pct"):
        assert all(card[key][k] == v for k, v in data["index"][key].items())
    assert ("RESTATED" in str(obj["warnings"])) == (mode == "restated")


@pytest.mark.anyio
@pytest.mark.parametrize("mode,unit", [("futures_only", "pct_oi"), ("combined", "contracts")])
async def test_positioning(terminal, history, mode, unit):
    raw = await direct("positioning/dashboard", report_mode=mode)
    obj = await call(terminal, "get_positioning", report_mode=mode)
    data = obj["data"]
    assert data["cta_estimates"][0]["cta_position_pct"] == 0
    assert data["cta_estimates"][0]["samples_1y"] == data["cta_estimates"][0]["samples_3y"] == 1
    for card in data["cftc_reports"]:
        actual = next(x for x in raw["cftc_contracts"] if x["symbol"] == card["symbol"])
        assert all(actual[k] == v for k, v in card.items())
        assert card["report_mode"] == mode and card["stat_unit"] == unit
    agg = data["cftc_equity_aggregate"]
    assert agg["report_mode"] == mode
    assert agg["lev_missing"] == raw["cftc_equity_aggregate"][-1]["lev_missing"]
    if mode == "futures_only":
        assert agg["lev_missing"] == agg["asset_mgr_missing"] == agg["dealer_missing"] == ["NQ"]
        assert agg["lev_funds_net_notional_b"] is agg["asset_mgr_net_notional_b"] is None
        assert agg["dealer_net_notional_b"] is agg["equity_lev_wow_b"] is None
    else:
        assert agg["lev_missing"] == [] and agg["lev_funds_net_notional_b"] == 24


@pytest.mark.anyio
@pytest.mark.parametrize(
    "template",
    ["put_spread", "put_backspread", "short_strangle", "risk_reversal", "calendar_spread", "iron_condor"],
)
async def test_pricing(terminal, history, template):
    args = dict(valuation_date=DAY, template_id=template, days_elapsed=7)
    raw = await direct("ticker/NVDA/strategy/evaluate", **args)
    obj = await call(terminal, "evaluate_option_strategy", symbol="NVDA", **args)
    data = obj["data"]
    for key in (
        "net_entry_usd",
        "net_entry_per_share",
        "greeks",
        "greeks_position",
        "breakevens_exact",
        "zero_intervals",
        "max_profit_grid_usd",
        "max_loss_grid_usd",
    ):
        assert data[key] == raw[key]
    for leg, api in zip(data["legs"], raw["legs"], strict=True):
        assert leg["entry_price"] == (api["bid"] + api["ask"]) / 2
        assert leg["greeks"]["delta"] == api["actual_delta"]
        assert leg["quantity"] == api["quantity"]
    assert data["grid_spot_min"] == min(p["spot"] for p in raw["payoff_curve"])
    assert "Global loss" in str(obj["warnings"])
    assert "payoff_curve" not in data and "pnl_matrix" not in data


@pytest.mark.anyio
async def test_missing_strategy(terminal, readonly):
    readonly()
    res = await invoke(terminal, "evaluate_option_strategy", {"symbol": "NVDA"})
    assert res.is_error and res.structured_content["error"]["detail"]["http_status"] == 404


@pytest.mark.anyio
@pytest.mark.parametrize(
    "case,code",
    [
        ("no_carry", "missing_pricing_inputs"),
        ("no_far", "missing_term_structure"),
        ("no_common", "no_common_strike"),
        ("no_quotes", "no_valid_quote"),
    ],
)
async def test_unpriceable(db, terminal, readonly, case, code):
    from app.db.repository import upsert_records
    from synthetic import quoted

    rec = quoted()
    if case == "no_carry":
        rec.implied_carry = None
        rec.warnings = ["missing_call_put_pair_for_forward"]
    elif case == "no_far":
        rec.chains = rec.chains[:1]
        rec.iv_90d = rec.term_expiration = rec.term_dte = rec.term_slope_30_90 = None
    elif case == "no_common":
        for quote in rec.chains[1].quotes:
            quote.strike += 0.01
    else:
        rec.chains = []
    upsert_records(db, [rec])
    readonly()
    res = await invoke(
        terminal, "evaluate_option_strategy", {"symbol": "NVDA", "template_id": "calendar_spread"}
    )
    assert res.is_error and res.structured_content["error"]["code"] == "STRATEGY_UNAVAILABLE"
    detail = res.structured_content["error"]["detail"]
    assert detail["http_status"] == 422 and detail["code"] == code
    if case == "no_carry":
        assert detail["leg"] == "front" and detail["reason"] == "missing_call_put_pair_for_forward"
    assert "net_entry_usd" not in str(res)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "prices,reason",
    [
        ([100, None, 101, 102], "entry"),
        ([100, 100, None, 103], "path"),
        ([100, 100, 100, 100], "zero"),
        ([100, 100, 210, 220], "insolvent"),
    ],
)
async def test_gaps(db, terminal, readonly, prices, reason):
    from app.db.repository import upsert_records
    from app.models.dashboard import TickerSkewRecord
    from synthetic import DAYS

    upsert_records(
        db,
        [
            TickerSkewRecord(
                symbol="MSFT",
                provider="ThetaData",
                valuation_date=DAYS[j],
                status="valid" if j == 0 else "invalid_quote",
                underlying_price=price,
                atm_iv=0.35,
                raw_put_skew_vol_points=5.0,
            )
            for j, price in enumerate(prices)
        ],
    )
    readonly()
    obj = await call(terminal, "run_signal_backtest", symbol="MSFT", horizon=2, direction="short")
    stats = obj["data"]["custom"]
    if reason == "entry":
        assert stats["skipped_missing_entry"] == 1 and stats["equity_status"] == "no_entries"
    if reason == "path":
        assert stats["skipped_missing_path"] == 1 and stats["equity_status"] == "missing_mark"
        assert stats["equity_gap_date"] == DAYS[2] and stats["sharpe_approx"] is None
    if reason == "zero":
        assert stats["avg_return_pct"] == stats["median_return_pct"] == 0
    if reason == "insolvent":
        assert stats["equity_status"] == "insolvent"


@pytest.mark.anyio
async def test_mock_and_independent_sources(terminal, history, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "DATA_PROVIDER", "mock")
    for name, args in [
        ("run_signal_backtest", {"symbol": "MSFT"}),
        ("screen_options", {}),
        ("get_macro_regime", {}),
        ("get_ticker_analysis", {"symbol": "NVDA"}),
    ]:
        res = await invoke(terminal, name, args)
        assert res.is_error and res.structured_content["error"]["code"] == "SOURCE_MISMATCH"
    assert (await call(terminal, "get_data_health"))["data"]["options"]["valid_rows"] > 0
    assert (await call(terminal, "get_ticker_analysis", **DEMO))["provenance"]["data_mode"] == "demo"
    for name, args in [("get_index_valuation", {"index_id": "NDX"}), ("get_positioning", {})]:
        result = await call(terminal, name, **args)
        assert result["status"] != "no_data" and "DEMO DATA" not in str(result)


@pytest.mark.anyio
async def test_stale_clock_and_revisions(db, terminal, history):
    data = (await call(terminal, "get_macro_regime", as_of_date="2025-09-30"))["data"]
    assert data["stale_pillars"] and data["regime_clock"]["regime"] != "risk_on_abundant"


@pytest.mark.anyio
async def test_later_observations_do_not_change_replay(db, terminal):
    from synthetic import seed, DAYS
    from app.db.repository import upsert_records
    from app.models.dashboard import TickerSkewRecord

    seed(db)

    async def replay():
        return [
            (await call(terminal, name, **args, as_of_date=DAYS[20]))["data"]
            for name, args in (
                ("get_macro_regime", {}),
                ("get_cross_asset_divergence", {"symbol": "MSFT"}),
                ("run_signal_backtest", {"symbol": "MSFT"}),
            )
        ]

    before = await replay()
    upsert_records(
        db,
        [
            TickerSkewRecord(
                symbol="MSFT",
                provider="ThetaData",
                valuation_date=DAYS[-1],
                underlying_price=4321,
                atm_iv=0.99,
                raw_put_skew_vol_points=25.0,
            )
        ],
    )
    assert await replay() == before


def test_contract_universe():
    from typing import get_args
    from app.models.positioning import POSITIONING_CONTRACTS
    from quant_terminal_mcp.inputs import Contract

    assert set(get_args(Contract)) == {spec.symbol for spec in POSITIONING_CONTRACTS}
