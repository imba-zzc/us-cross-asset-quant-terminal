"""Recorded mock-transport requests, wire validation and adversarial synthetic responses."""

import gzip
import json
import math

import httpx
import pytest

from quant_terminal_mcp import client, server
from quant_terminal_mcp.client import Terminal
from quant_terminal_mcp.server import invoke, TOOLS
from test_connection import HEALTH
from test_contract import direct, DEMO, DAY

pytestmark = pytest.mark.anyio
MARKER = "SECRET_DO_NOT_RETURN"
CASES = [
    ("get_data_health", {"symbols": ["msft"]}, "analytics/data-health", {}),
    (
        "get_ticker_analysis",
        {**DEMO, "include_evidence": True},
        "ticker/NVDA",
        {"valuation_date": DAY, "force_mock": True},
    ),
    ("screen_options", {"symbols": ["MSFT"], "limit": 1, "min_iv_rank": 0}, "dashboard", {}),
    (
        "compare_tickers",
        {"symbols": [" brk.b ", "MSFT", "MSFT", "BRK-B"]},
        "analytics/compare",
        {"symbols": "BRK.B,MSFT,BRK-B", "lookback_days": 180},
    ),
    (
        "get_cross_asset_divergence",
        {"symbol": "msft", "as_of_date": DAY},
        "analytics/cross-asset",
        {"symbol": "MSFT", "as_of_date": DAY, "lookback_days": 180},
    ),
    (
        "get_macro_regime",
        {"as_of_date": DAY},
        "analytics/tri-pillar",
        {"as_of_date": DAY, "lookback_days": 365},
    ),
    (
        "run_signal_backtest",
        {"symbol": "msft", "min_vrp": -10, "max_term_slope": 0},
        "analytics/backtest/custom",
        dict(
            symbol="MSFT",
            min_vrp=-10.0,
            max_term_slope=0.0,
            horizon=10,
            direction="long",
            cooldown_days=5,
            lookback_days=365,
            liquidity_filter="all",
        ),
    ),
    (
        "run_signal_backtest",
        {"symbol": "ALL", "study": "regime"},
        "analytics/backtest",
        dict(
            symbol="ALL",
            horizons="5,10,20",
            transitions_only=False,
            cooldown_days=0,
            lookback_days=365,
            liquidity_filter="all",
        ),
    ),
    (
        "get_index_valuation",
        {"index_id": "NDX"},
        "valuation/dashboard",
        dict(basis="ex_financials", mode="point_in_time", years=5),
    ),
    (
        "get_positioning",
        {"symbols": ["ES", "6e"]},
        "positioning/dashboard",
        dict(lookback_days=730, report_mode="futures_only"),
    ),
    *[
        (
            "evaluate_option_strategy",
            dict(symbol="NVDA", valuation_date=DAY, template_id=t),
            "ticker/NVDA/strategy/evaluate",
            dict(valuation_date=DAY, template_id=t, days_elapsed=0),
        )
        for t in (
            "put_spread",
            "put_backspread",
            "short_strangle",
            "risk_reversal",
            "calendar_spread",
            "iron_condor",
        )
    ],
]


def mock(body, *, calls=None, provider=client.REAL, status=200):
    def respond(req):
        if calls is not None:
            calls.append(req)
        if req.url.path == "/api/health":
            return httpx.Response(
                200, json={**HEALTH, "provider_name": provider, "auto_sync": {"webhook": MARKER}}
            )
        return httpx.Response(status, json=body)

    return Terminal(httpx.MockTransport(respond))


def poison(obj):
    if isinstance(obj, dict):
        for value in obj.values():
            poison(value)
        obj["private_notes"] = {"webhook": MARKER}
        if "warnings" in obj:
            obj["warnings"].append(MARKER)
    elif isinstance(obj, list):
        for value in obj:
            poison(value)


@pytest.mark.parametrize("name,args,path,expected", CASES)
async def test_routes(history, name, args, path, expected):
    raw = await direct(path, **expected)
    poison(raw)
    if name == "get_data_health":
        raw["options"]["repair"] = raw["storage"]["auto_sync"] = MARKER
        raw["options"]["anomalies"][MARKER] = 32
    calls = []
    res = await invoke(mock(raw, calls=calls), name, args)
    assert not res.is_error, res.structured_content
    assert not any(
        value in res.content[0].text
        for value in (MARKER, "auto_sync", "private_notes", "pdf_points", "payoff_curve")
    )
    probe, req = calls
    assert probe.method == "GET" and probe.url.raw_path == b"/api/health"
    assert req.url.path == "/api/" + path and req.headers["X-UQT-Research"] == "1"
    if path.endswith("/evaluate"):
        assert req.method == "POST" and not req.url.params
        assert json.loads(req.content) == expected
    else:
        assert req.method == "GET" and not req.content
        assert dict(req.url.params) == dict(httpx.QueryParams(expected))


@pytest.mark.parametrize(
    "name,args",
    [
        *((n, {MARKER: "invalid"}) for n in TOOLS),
        ("get_data_health", {"symbols": ["A"] * 9}),
        ("screen_options", {"min_iv_rank": 1, "max_iv_rank": 0}),
        ("screen_options", {"min_skew_score": -1}),
        ("screen_options", {"limit": True}),
        ("screen_options", {"limit": 51}),
        ("screen_options", {"max_vrp": math.inf}),
        ("screen_options", {"min_term_slope": math.nan}),
        ("screen_options", {"min_iv_rank": False}),
        ("screen_options", {"order": "DESC"}),
        ("screen_options", {"valuation_date": "2025-02-29"}),
        ("screen_options", {"valuation_date": "20250505"}),
        ("get_macro_regime", {"lookback_days": 0}),
        ("get_positioning", {"symbols": ["NVDA"]}),
        ("get_index_valuation", {"index_id": "QQQ"}),
        ("get_cross_asset_divergence", {"symbol": "ALL"}),
        ("compare_tickers", {"symbols": ["a", "A"]}),
        ("compare_tickers", {"symbols": list("ABCDEFGHI")}),
        ("compare_tickers", {"symbols": ["A", "B"], "as_of_date": DAY}),
        *[
            ("get_ticker_analysis", {"symbol": s})
            for s in ("NVDA/..", "/config", "foo?", "%20", "a\n", " #", "ALL", "Ａ", "a\\b")
        ],
        ("run_signal_backtest", {}),
        ("run_signal_backtest", {"symbol": "A", "study": "regime", "horizon": 1}),
        ("run_signal_backtest", {"symbol": "ALL", "study": "regime", "min_iv_rank": None}),
        ("run_signal_backtest", {"symbol": "A", "transitions_only": False}),
        ("run_signal_backtest", {"symbol": "A", "study": "regime", "horizons": [1, 1]}),
        ("run_signal_backtest", {"symbol": "A", "study": "regime", "horizons": [True]}),
        ("run_signal_backtest", {"symbol": "A", "max_vrp": 101}),
        ("run_signal_backtest", {"symbol": "A", "min_term_slope": 5, "max_term_slope": 4}),
        ("evaluate_option_strategy", {**DEMO, "legs": []}),
        ("evaluate_option_strategy", {**DEMO, "price": 0}),
        ("evaluate_option_strategy", {**DEMO, "days_elapsed": "7"}),
        ("evaluate_option_strategy", {**DEMO, "template_id": "market_order"}),
        ("refresh", {}),
    ],
)
async def test_reject_before_probe(name, args):
    calls = []
    res = await invoke(mock({}, calls=calls), name, args)
    assert not calls and res.is_error and res.structured_content["error"]["code"] == "INVALID_INPUT"
    assert MARKER not in str(res)


def row(symbol, score, vrp=None):
    return dict(
        symbol=symbol,
        provider=client.REAL,
        valuation_date=DAY,
        status="valid",
        sector="mag7",
        atm_iv=0.5,
        skew_score_method="52w_rank",
        range_source="config_baseline",
        skew_range_source=None,
        skew_score=0,
        iv_rank=score,
        raw_put_skew=0,
        raw_put_skew_vol_points=0,
        vrp_vol_points=vrp,
        term_slope_30_90=None,
    )


def dashboard(items):
    return dict(
        valuation_date=DAY,
        skew_score_method="52w_rank",
        status_message="OK",
        provider={"name": client.REAL},
        is_stale=False,
        items=items,
    )


async def test_screen():
    items = [
        row("CB", 0, -1),
        row("BA", None),
        row("AA", 0, 0),
        row("X", 90),
        dict(row("BAD", 99), status="invalid_quote"),
    ]
    terminal = mock(dashboard(items))
    for order, names in (("asc", ["AA", "CB", "X", "BA"]), ("desc", ["X", "AA", "CB", "BA"])):
        obj = (await invoke(terminal, "screen_options", {"order": order})).structured_content
        assert [r["symbol"] for r in obj["data"]["items"]] == names
        assert obj["coverage"]["invalid"] == 1
    filt = dict(min_iv_rank=0, max_iv_rank=0, min_vrp=-1, max_vrp=0, max_skew_score=0, limit=1)
    obj = (await invoke(terminal, "screen_options", filt)).structured_content
    assert obj["truncated"] and obj["total_count"] == 2 and obj["coverage"]["excluded_missing"] == 2
    assert obj["data"]["items"][0]["symbol"] == "AA"
    empty = (await invoke(terminal, "screen_options", {"min_iv_rank": 100})).structured_content
    assert empty["status"] == "ok" and empty["total_count"] == 0


async def test_dashboard_budget(monkeypatch):
    items = [
        dict(
            row(f"T{n}", n),
            smile_points=[
                dict(strike=j, bid=1.0, ask=1.1, delta=0.25, iv=0.32, moneyness_pct=5, option_type="put")
                for j in range(500)
            ],
        )
        for n in range(60)
    ]
    body = dashboard(items)
    assert 2_000_000 < len(json.dumps(body)) < client.MAX_BYTES
    res = await invoke(mock(body), "screen_options", {"limit": 50})
    assert (
        not res.is_error
        and res.structured_content["total_count"] == 60
        and res.structured_content["returned_count"] == 50
    )
    monkeypatch.setattr(server, "MAX_OUTPUT", 1024)
    res = await invoke(mock(body), "screen_options", {"limit": 50})
    assert res.is_error and res.structured_content["error"]["code"] == "RESPONSE_TOO_LARGE"


@pytest.mark.parametrize("name,args,path,expected", CASES)
async def test_malformed_and_global_mock(name, args, path, expected):
    bad = await invoke(mock({"private": MARKER}), name, args)
    assert bad.is_error and MARKER not in str(bad)
    if name not in ("get_index_valuation", "get_positioning", "get_data_health"):
        calls = []
        observed = {k: v for k, v in args.items() if k != "data_mode"}
        res = await invoke(mock({}, provider=client.MOCK, calls=calls), name, observed)
        assert res.is_error and res.structured_content["error"]["code"] == "SOURCE_MISMATCH"
        assert len(calls) == 1


async def test_source_guards(history):
    demo = await direct("ticker/NVDA", valuation_date=DAY, force_mock=True)
    for key, value in (("provider", client.REAL), ("symbol", "MSFT"), ("valuation_date", "2025-04-02")):
        result = await invoke(mock({**demo, key: value}), "get_ticker_analysis", DEMO)
        assert result.is_error and result.structured_content["error"]["code"] == "SOURCE_MISMATCH"
    observed = await invoke(mock(demo), "get_ticker_analysis", {"symbol": "NVDA"})
    assert observed.is_error
    demo["put_contract_details"]["source_contracts"].pop()
    demo["tail_probs"]["valid"] = False
    demo["tail_probs"]["diagnostic"] = "invalid_smile"
    partial = await invoke(mock(demo), "get_ticker_analysis", {**DEMO, "include_evidence": True})
    assert partial.structured_content["status"] == "partial"
    assert partial.structured_content["data"]["tail_probs"]["prob_up_10pct"] is None
    raw = await direct("ticker/NVDA/strategy/evaluate", valuation_date=DAY)
    for key, value in (
        ("mode", "user_scenario"),
        ("data_label", client.DEMO),
        ("provider", client.MOCK),
        ("symbol", "MSFT"),
        ("valuation_date", "2025-03-31"),
        ("template_id", "iron_condor"),
    ):
        res = await invoke(
            mock({**raw, key: value}), "evaluate_option_strategy", {"symbol": "NVDA", "valuation_date": DAY}
        )
        assert res.is_error
    for body in (
        dashboard([dict(row("A", 1), provider=client.MOCK)]),
        dict(dashboard([]), status_message="DEMO_MODE"),
        dict(dashboard([]), provider={"name": client.MOCK}),
    ):
        assert (await invoke(mock(body), "screen_options", {})).is_error


async def test_focus_fallback(history):
    raw = await direct("analytics/cross-asset", symbol="ORCL")
    assert raw["focus_pair"]["option_symbol"] == "ORCL"
    raw["series"] = [{"cds_filled": True, "note": MARKER}]
    for opt, credit in (("GOOG", "GOOGL"), ("SPY", "CDX_IG"), ("HYG", "CDX_HY")):
        pair = dict(raw["pairs"][0], option_symbol=opt, cds_symbol=credit, aligned_points=2)
        body = {**raw, "pairs": [raw["focus_pair"], pair]}
        for symbol in (opt, credit):
            result = await invoke(mock(body), "get_cross_asset_divergence", {"symbol": symbol})
            assert result.structured_content["data"]["pairs"][0]["aligned_points"] == 2
            assert "ORCL" not in str(result) and MARKER not in str(result)
    absent = await invoke(mock(raw), "get_cross_asset_divergence", {"symbol": "XYZ"})
    assert absent.structured_content["status"] == "no_data" and "ORCL" not in str(absent)


async def test_compressed_limit(monkeypatch):
    class Compressed(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield gzip.compress(b" " * 100000)

    def respond(req):
        if req.url.path == "/api/health":
            return httpx.Response(200, json=HEALTH)
        return httpx.Response(
            200, headers={"Content-Type": "application/json", "Content-Encoding": "gzip"}, stream=Compressed()
        )

    monkeypatch.setattr(client, "MAX_BYTES", 1024)
    result = await invoke(Terminal(httpx.MockTransport(respond)), "get_data_health", {})
    assert result.is_error and result.structured_content["error"]["code"] == "RESPONSE_TOO_LARGE"


async def test_error_redaction_and_404():
    private = {"detail": {"code": "no_valid_quote", "leg": MARKER, "reason": MARKER, "private": MARKER}}
    res = await invoke(mock(private, status=422), "evaluate_option_strategy", DEMO)
    assert res.is_error and MARKER not in str(res)
    assert res.structured_content["error"]["detail"]["code"] == "no_valid_quote"
    res = await invoke(mock({"detail": "Not Found"}, status=404), "get_ticker_analysis", DEMO)
    assert res.is_error and res.structured_content["error"]["code"] == "INVALID_RESPONSE"


async def test_wrong_index_mode_and_week(history):
    raw = await direct("valuation/dashboard")
    obj = await invoke(mock(raw), "get_index_valuation", {"index_id": "NDX", "mode": "restated"})
    assert obj.is_error and obj.structured_content["error"]["code"] == "SOURCE_MISMATCH"
    raw["indices"] = [c for c in raw["indices"] if c["index_id"] != "NDX"]
    obj = await invoke(mock(raw), "get_index_valuation", {"index_id": "NDX"})
    assert obj.structured_content["status"] == "no_data" and obj.structured_content["data"]["index"] is None
    pos = await direct("positioning/dashboard")
    pos["cftc_equity_aggregate"][-1]["lev_funds_net_notional_b"] = 123
    res = await invoke(mock(pos), "get_positioning", {})
    assert res.structured_content["data"]["cftc_equity_aggregate"]["lev_funds_net_notional_b"] is None
    pos["cftc_equity_aggregate"][-1]["report_mode"] = "combined"
    res = await invoke(mock(pos), "get_positioning", {})
    assert res.structured_content["data"]["cftc_equity_aggregate"] is None


async def test_legacy_version_and_late_data(history):
    raw = await direct("analytics/tri-pillar", as_of_date=DAY)
    raw["as_of_dates"]["options"] = DAY
    obj = await invoke(mock(raw), "get_macro_regime", {"as_of_date": DAY})
    assert obj.is_error and obj.structured_content["error"]["code"] == "SOURCE_MISMATCH"
    raw = await direct("analytics/cross-asset", symbol="MSFT", as_of_date="2025-04-21")
    for pair in raw["pairs"]:
        if pair["option_symbol"] == "MSFT":
            pair["latest_option_date"] = "2025-04-18"
    obj = await invoke(
        mock(raw), "get_cross_asset_divergence", {"symbol": "MSFT", "as_of_date": "2025-04-21"}
    )
    assert obj.is_error and obj.structured_content["error"]["code"] == "SOURCE_MISMATCH"
