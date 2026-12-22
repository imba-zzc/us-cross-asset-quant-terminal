from __future__ import annotations
import datetime
import io
import math
import zipfile
import pytest

from app.analytics.positioning_engine import (
    CTA_MIN_WARMUP_BARS,
    build_cftc_contract_card,
    build_cta_contract_card,
    build_equity_aggregate_cftc_series,
    compute_cta_positioning_series,
    compute_us_equity_composite_cta,
    compute_zscore,
    deterministic_percentile_rank,
    simulate_cta_1w_scenarios,
)
from app.db.positioning_repository import (
    upsert_cftc_records,
    upsert_cta_records,
    upsert_cta_reference_snapshot,
)
from app.models.positioning import CONTRACT_BY_SYMBOL
from app.providers.positioning import PositioningDataProvider, parse_simplify_cta_xlsx


def _make_daily_series(n: int, start_price: float, daily_growth: float, start_date: str = "2024-01-02"):
    d0 = datetime.date.fromisoformat(start_date)
    dates = []
    closes = []
    p = start_price
    cur = d0
    while len(dates) < n:
        if cur.weekday() < 5:
            dates.append(cur.isoformat())
            # Slight deterministic wiggle so realized vol is strictly positive and realistic
            wiggle = 1.0 + (0.004 if len(dates) % 2 == 0 else -0.002)
            p = p * (1.0 + daily_growth) * wiggle
            closes.append(round(p, 4))
        cur += datetime.timedelta(days=1)
    return dates, closes


def _make_minimal_simplify_xlsx() -> bytes:
    """Builds a minimal valid Simplify EOD tracker XLSX in memory for offline parser tests."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        wb = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets>'
            '<sheet name="Simplify Portfolio Tracker" sheetId="1" r:id="rId1"/>'
            '<sheet name="CTA Est. Risk Profile" sheetId="2" r:id="rId2"/>'
            '</sheets></workbook>'
        )
        rels = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
            '</Relationships>'
        )

        def _row_xml(r_idx: int, cells: list[tuple[str, str]]) -> str:
            parts = []
            for c_idx, (ctype, val) in enumerate(cells):
                col = chr(ord("A") + c_idx)
                if ctype == "s":
                    parts.append(f'<c r="{col}{r_idx}" t="inlineStr"><is><t>{val}</t></is></c>')
                else:
                    parts.append(f'<c r="{col}{r_idx}"><v>{val}</v></c>')
            return f'<row r="{r_idx}">{"".join(parts)}</row>'

        s1_rows = [
            _row_xml(1, [("s", "Disclaimer"), ("s", "12/17/2026")]),
            _row_xml(2, [("s", "FUND NAME"), ("s", "SECURITY DESCRIPTION"), ("s", "TICKER")]),
            _row_xml(3, [
                ("s", "CTA"), ("s", "US 10YR NOTE (CBT)MAR27"), ("s", "TYH7 Comdty"), ("s", "US 10YR NOTE (CBT)MAR27"),
                ("n", "-12424"), ("n", "106.25"), ("n", "-1320050000"), ("n", "-1.5219"), ("n", "867173850"), ("n", "35650001"), ("n", "24.3246"),
            ]),
            _row_xml(4, [
                ("s", "CTA"), ("s", "WTI CRUDE FUTURE MAR27"), ("s", "CLH7 Comdty"), ("s", "WTI CRUDE FUTURE MAR27"),
                ("n", "1702"), ("n", "80.15"), ("n", "136415300"), ("n", "0.1573"), ("n", "867173850"), ("n", "35650001"), ("n", "24.3246"),
            ]),
            _row_xml(5, [
                ("s", "CTA"), ("s", "SIMPLIFY E GOVT MONEY MKT ETF"), ("s", "SBIL"), ("s", "BNVVNP8"),
                ("n", "7364401"), ("n", "100.275"), ("n", "738465310"), ("n", "0.8514"), ("n", "867173850"),
            ]),
            _row_xml(6, [("s", "CTA"), ("s", "Cash"), ("s", "Cash"), ("n", "11463503"), ("n", "1"), ("n", "11463503"), ("n", "0.0132")]),
        ]
        s1 = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'<sheetData>{"".join(s1_rows)}</sheetData></worksheet>'
        )

        s2_rows = [
            _row_xml(1, [("s", "Category"), ("s", "Weight*"), ("s", "Est. Initial Margin"), ("s", "Contrib to Vol")]),
            _row_xml(2, [("s", "US 10YR NOTE (CBT)"), ("n", "-1.1569"), ("n", "25618288"), ("n", "0.2326")]),
            _row_xml(3, [("s", "WTI CRUDE FUTURE"), ("n", "0.1573"), ("n", "11234902"), ("n", "0.1210")]),
        ]
        s2 = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'<sheetData>{"".join(s2_rows)}</sheetData></worksheet>'
        )

        zf.writestr("xl/workbook.xml", wb)
        zf.writestr("xl/_rels/workbook.xml.rels", rels)
        zf.writestr("xl/worksheets/sheet1.xml", s1)
        zf.writestr("xl/worksheets/sheet2.xml", s2)
    return buf.getvalue()


# ------------------------------------------------------------------
# 1. CTA Quantitative Engine Unit Tests
# ------------------------------------------------------------------

def test_cta_engine_warmup_and_directional_bounds():
    dates, up_closes = _make_daily_series(260, 5000.0, 0.0012)
    up_series = compute_cta_positioning_series(dates, up_closes, target_vol_pct=15.0)
    assert len(up_series) == 260
    # Warmup bars must be strictly None (N/A != 0)
    for idx in range(CTA_MIN_WARMUP_BARS):
        assert up_series[idx]["cta_position_pct"] is None
        assert up_series[idx]["short_signal"] is None
    # Sustained uptrend produces strong positive CTA positioning bounded in [-100, +100]
    latest_up = up_series[-1]
    assert latest_up["cta_position_pct"] is not None
    assert 50.0 < latest_up["cta_position_pct"] <= 100.0
    assert latest_up["short_signal"] > 0 and latest_up["med_signal"] > 0 and latest_up["long_signal"] > 0
    assert latest_up["pivot_short"] is not None and latest_up["pivot_short"] < latest_up["close_price"]

    # Sustained downtrend produces strong negative CTA positioning
    _, down_closes = _make_daily_series(260, 5000.0, -0.0012)
    down_series = compute_cta_positioning_series(dates, down_closes, target_vol_pct=15.0)
    latest_dn = down_series[-1]
    assert latest_dn["cta_position_pct"] is not None
    assert -100.0 <= latest_dn["cta_position_pct"] < -50.0


def test_cta_volatility_shock_delevers_position():
    dates, calm_closes = _make_daily_series(220, 5000.0, 0.0008)
    calm = compute_cta_positioning_series(dates, calm_closes, target_vol_pct=15.0)

    # Inject a high-vol oscillation on the trailing 25 days while keeping same drift
    shocked_closes = list(calm_closes)
    for i in range(195, 220):
        shocked_closes[i] = calm_closes[i] * (1.035 if i % 2 == 0 else 0.965)
    shocked = compute_cta_positioning_series(dates, shocked_closes, target_vol_pct=15.0)

    assert shocked[-1]["realized_vol_pct"] > calm[-1]["realized_vol_pct"] * 2.0
    assert shocked[-1]["vol_scalar"] < calm[-1]["vol_scalar"]
    assert abs(shocked[-1]["cta_position_pct"]) < abs(calm[-1]["cta_position_pct"])


def test_cta_1w_scenario_simulator_monotonic():
    dates, closes = _make_daily_series(260, 5000.0, 0.0003)
    # Add realistic variance
    closes = [c * (1.0 + 0.008 * math.sin(i * 0.7)) for i, c in enumerate(closes)]
    scenarios = simulate_cta_1w_scenarios(dates, closes, target_vol_pct=15.0)
    assert len(scenarios) == 5
    by_key = {s.scenario_key: s for s in scenarios}
    assert by_key["down_2sigma"].projected_position_pct <= by_key["down_1sigma"].projected_position_pct
    assert by_key["down_1sigma"].projected_position_pct <= by_key["flat"].projected_position_pct
    assert by_key["flat"].projected_position_pct <= by_key["up_1sigma"].projected_position_pct
    assert by_key["up_1sigma"].projected_position_pct <= by_key["up_2sigma"].projected_position_pct


def test_us_equity_composite_cta_weighting():
    dates, up = _make_daily_series(120, 5000.0, 0.001)
    _, flat = _make_daily_series(120, 2000.0, 0.0)
    per_sym = {
        "ES": compute_cta_positioning_series(dates, up, 15.0),
        "NQ": compute_cta_positioning_series(dates, up, 18.0),
        "RTY": compute_cta_positioning_series(dates, flat, 18.0),
        "YM": compute_cta_positioning_series(dates, up, 14.0),
    }
    comp = compute_us_equity_composite_cta(per_sym)
    valid_comp = [r for r in comp if r["cta_position_pct"] is not None]
    assert len(valid_comp) == 120 - CTA_MIN_WARMUP_BARS
    last_comp = valid_comp[-1]["cta_position_pct"]
    expected = (
        0.50 * per_sym["ES"][-1]["cta_position_pct"]
        + 0.25 * per_sym["NQ"][-1]["cta_position_pct"]
        + 0.15 * per_sym["RTY"][-1]["cta_position_pct"]
        + 0.10 * per_sym["YM"][-1]["cta_position_pct"]
    )
    assert abs(last_comp - expected) < 0.05


def test_deterministic_percentile_and_zscore_zero_fabrication():
    assert deterministic_percentile_rank([10.0], 10.0) is None
    assert compute_zscore([1.0, 2.0, 3.0], 2.0) is None
    # Ties use average-rank tie-breaking
    pct = deterministic_percentile_rank([10.0, 20.0, 20.0, 30.0], 20.0)
    assert pct == 50.0
    z = compute_zscore([float(i) for i in range(20)], 19.0)
    assert z is not None and z > 1.5


# ------------------------------------------------------------------
# 2. Offline Parser Tests (CFTC & Simplify CTA XLSX)
# ------------------------------------------------------------------

def test_parse_simplify_cta_xlsx_offline():
    raw = _make_minimal_simplify_xlsx()
    book = parse_simplify_cta_xlsx(raw, source_url="https://www.simplify.us/test.xlsx")
    assert book is not None
    assert book.as_of_date == "2026-12-17"
    assert book.aum_usd_m == pytest.approx(867.17, abs=0.05)
    assert book.nav == pytest.approx(24.3246, abs=0.001)
    # SBIL and Cash must be filtered out; only the 2 actual futures contracts remain
    assert len(book.holdings) == 2
    assert book.holdings[0].ticker == "TYH7 Comdty"
    assert book.holdings[0].direction == "short"
    assert book.holdings[0].weight_pct == pytest.approx(-152.19, abs=0.01)
    assert book.holdings[0].vol_contrib_pct == pytest.approx(23.26, abs=0.01)
    assert book.holdings[1].ticker == "CLH7 Comdty"
    assert book.holdings[1].direction == "long"
    assert book.holdings[1].asset_bucket == "energy"


def test_cftc_row_parser_preserves_none_and_computes_net():
    prov = PositioningDataProvider()
    tff_row = {
        "cftc_contract_market_code": "13874A",
        "report_date_as_yyyy_mm_dd": "2026-12-16T00:00:00.000",
        "market_and_exchange_names": "E-MINI S&P 500 - CHICAGO MERCANTILE EXCHANGE",
        "open_interest_all": "2500000",
        "lev_money_positions_long": "300000",
        "lev_money_positions_short": "450000",
        "lev_money_positions_spread": "50000",
        "change_in_lev_money_long": "10000",
        "change_in_lev_money_short": "-5000",
        "asset_mgr_positions_long": "1200000",
        "asset_mgr_positions_short": "500000",
        "dealer_positions_long_all": ".",
        "dealer_positions_short_all": "100000",
    }
    obs = prov._parse_cftc_row(tff_row, report_type="tff", report_mode="futures_only", dataset_id="gpe5-46if")
    assert obs is not None
    assert obs.symbol == "ES"
    assert obs.focus_group == "leveraged_funds"
    assert obs.focus_net == -150000.0
    assert obs.focus_pct_oi_net == pytest.approx(-6.0, abs=0.01)
    assert obs.focus_change_net == 15000.0
    assert obs.asset_mgr_net == 700000.0
    # Missing dealer_long ('.') must remain None, never coerced to 0!
    assert obs.dealer_long is None
    assert obs.dealer_net is None


# ------------------------------------------------------------------
# 3. Repository & FastAPI Endpoint Tests (100% Offline In-Memory DB)
# ------------------------------------------------------------------

def test_positioning_api_empty_db_never_fabricates(api_client):
    r = api_client.get("/api/positioning/dashboard")
    assert r.status_code == 200
    body = r.json()
    assert body["diagnosis"]["equity_cta_position_pct"] is None
    assert body["diagnosis"]["equity_lev_notional_b"] is None
    assert body["metadata"]["cta_as_of_date"] is None
    assert body["metadata"]["cftc_as_of_date"] is None
    assert body["status_message"] is not None

    r404_cta = api_client.get("/api/positioning/cta/UNKNOWN/history")
    assert r404_cta.status_code == 404
    r404_cftc = api_client.get("/api/positioning/cftc/UNKNOWN/history")
    assert r404_cftc.status_code == 404


def test_positioning_api_end_to_end_with_persisted_data(api_client, db_session):
    dates, closes = _make_daily_series(130, 5800.0, 0.0009, start_date="2026-01-02")
    es_cta = compute_cta_positioning_series(dates, closes, target_vol_pct=15.0)
    cta_rows = [
        {
            "symbol": "ES",
            "asset_class": "equities",
            "obs_date": item["obs_date"],
            "close_price": item["close_price"],
            "daily_return_pct": item["daily_return_pct"],
            "short_signal": item["short_signal"],
            "med_signal": item["med_signal"],
            "long_signal": item["long_signal"],
            "composite_signal": item["composite_signal"],
            "realized_vol_pct": item["realized_vol_pct"],
            "vol_scalar": item["vol_scalar"],
            "cta_position_pct": item["cta_position_pct"],
            "pivot_short": item["pivot_short"],
            "pivot_med": item["pivot_med"],
            "pivot_long": item["pivot_long"],
            "is_live_quote": 1 if idx == len(es_cta) - 1 else 0,
            "quote_timestamp": "2026-07-02T19:30:00+00:00" if idx == len(es_cta) - 1 else None,
            "source": "yahoo_futures_cta_model",
        }
        for idx, item in enumerate(es_cta)
    ]
    comp_cta = compute_us_equity_composite_cta({"ES": es_cta})
    for idx, item in enumerate(comp_cta):
        cta_rows.append(
            {
                "symbol": "US_EQ_COMP",
                "asset_class": "composite",
                **item,
                "is_live_quote": 1 if idx == len(comp_cta) - 1 else 0,
                "quote_timestamp": "2026-07-02T19:30:00+00:00" if idx == len(comp_cta) - 1 else None,
                "source": "yahoo_futures_cta_model",
            }
        )
    assert upsert_cta_records(db_session, cta_rows) > 0

    # Insert 20 weekly CFTC ES observations
    cftc_rows = []
    base_dt = datetime.date(2026, 2, 17)
    for w in range(20):
        rd = (base_dt + datetime.timedelta(days=7 * w)).isoformat()
        net = -120000.0 + w * 4000.0
        px = 6000.0 + w * 20.0
        cftc_rows.append(
            {
                "symbol": "ES",
                "cftc_code": "13874A",
                "report_type": "tff",
                "report_mode": "futures_only",
                "report_date": rd,
                "market_name": "E-MINI S&P 500 - CHICAGO MERCANTILE EXCHANGE",
                "asset_class": "equities",
                "open_interest": 2500000.0,
                "focus_group": "leveraged_funds",
                "focus_long": 300000.0 + w * 4000.0,
                "focus_short": 420000.0,
                "focus_spread": 50000.0,
                "focus_net": net,
                "focus_pct_oi_long": 12.0,
                "focus_pct_oi_short": 16.8,
                "focus_pct_oi_net": round((net / 2500000.0) * 100.0, 4),
                "focus_change_long": 4000.0,
                "focus_change_short": 0.0,
                "focus_change_net": 4000.0,
                "traders_focus_long": 85,
                "traders_focus_short": 92,
                "asset_mgr_long": 1400000.0,
                "asset_mgr_short": 600000.0,
                "asset_mgr_net": 800000.0,
                "dealer_long": 200000.0,
                "dealer_short": 500000.0,
                "dealer_net": -300000.0,
                "other_long": 150000.0,
                "other_short": 120000.0,
                "other_net": 30000.0,
                "underlying_price": px,
                "est_notional_b": round((net * 50.0 * px) / 1e9, 4),
                "source_dataset": "gpe5-46if",
            }
        )
    assert upsert_cftc_records(db_session, cftc_rows) == 20

    # Verify dashboard endpoint
    r = api_client.get("/api/positioning/dashboard?lookback_days=730&report_mode=futures_only")
    assert r.status_code == 200
    body = r.json()
    assert body["cta_composite_card"]["cta_position_pct"] > 0
    assert len(body["cta_composite_card"]["scenarios_1w"]) == 5
    assert len(body["cftc_equity_aggregate"]) == 20
    assert all(p["lev_funds_net_notional_b"] is None and p["lev_missing"] == ["NQ", "RTY", "YM"]
               for p in body["cftc_equity_aggregate"])
    es_cftc = next(c for c in body["cftc_contracts"] if c["symbol"] == "ES")
    assert es_cftc["focus_net"] == -44000.0
    assert es_cftc["percentile_3y"] == 100.0  # monotonically rising series -> latest is max

    # Verify deep-dive endpoints & CSV export
    r_cta = api_client.get("/api/positioning/cta/ES/history?lookback_days=365")
    assert r_cta.status_code == 200
    assert len(r_cta.json()["history"]) > 40

    r_cftc = api_client.get("/api/positioning/cftc/ES/history?lookback_days=365&report_mode=futures_only")
    assert r_cftc.status_code == 200
    assert len(r_cftc.json()["history"]) == 20

    r_csv = api_client.get("/api/positioning/export?scope=all&report_mode=futures_only")
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers["content-type"]
    assert "stat_unit,samples_1y,samples_3y" in r_csv.text
    assert "pct_oi,20,20" in r_csv.text
    assert f"futures_only,{rd},,NQ RTY YM," in r_csv.text
    assert "E-mini S&P 500" in r_csv.text
