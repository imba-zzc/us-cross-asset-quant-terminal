from __future__ import annotations
import datetime
import json
import math
import pytest

from app.analytics.liquidity_metrics import (
    INDICATOR_SPECS,
    build_liquidity_dashboard,
    classify_and_score,
    compute_derived_series_map,
)
from app.db.liquidity_repository import (
    get_liquidity_series_counts,
    get_liquidity_series_map,
    upsert_liquidity_points,
)
from app.models.liquidity import LiquidityRawPoint
from app.providers.macro_liquidity import MacroLiquidityProvider


# ------------------------------------------------------------------
# 1. Offline Parser Unit Tests (Zero Network Required)
# ------------------------------------------------------------------
def test_parse_fred_csv_skips_missing_dots_and_blanks():
    csv_text = (
        "observation_date,SOFR\n"
        "2026-11-30,3.95\n"
        "2026-12-01,.\n"
        "2026-12-02,\n"
        "2026-12-03,3.93\n"
    )
    pts = MacroLiquidityProvider.parse_fred_csv(csv_text, "fred_sofr", "SOFR")
    assert len(pts) == 2
    assert pts[0].obs_date == "2026-11-30"
    assert pts[0].value == pytest.approx(3.95)
    assert pts[1].obs_date == "2026-12-03"
    assert pts[1].value == pytest.approx(3.93)
    assert pts[1].source == "FRED:SOFR"


def test_parse_nyfed_rde_csv_parses_mdy_and_credible_intervals():
    csv_text = (
        "Date,Elasticity - 50th percentile (main),Elasticity - 2.5th percentile,"
        "Elasticity - 97.5th percentile,Elasticity - 16th percentile,Elasticity - 84th percentile\n"
        "10/27/2026,-0.353098,-0.760750,0.072632,-0.558325,-0.149702\n"
        "11/16/2026,-0.326848,-0.703618,0.106498,-0.535796,-0.109748\n"
    )
    pts = MacroLiquidityProvider.parse_nyfed_rde_csv(csv_text)
    assert len(pts) == 2
    assert pts[1].obs_date == "2026-11-16"
    assert pts[1].value == pytest.approx(-0.326848)
    assert pts[1].meta["p16"] == pytest.approx(-0.535796)
    assert pts[1].meta["p84"] == pytest.approx(-0.109748)
    assert pts[1].meta["p025"] == pytest.approx(-0.703618)
    assert pts[1].meta["p975"] == pytest.approx(0.106498)


def test_parse_nyfed_srf_json_sums_am_and_pm_operations_per_day():
    payload = {
        "repo": {
            "operations": [
                {
                    "operationDate": "2026-12-03",
                    "operationType": "Repo",
                    "totalAmtSubmitted": 1002000000,
                    "totalAmtAccepted": 1002000000,
                    "details": [{"awardRate": 4.00}],
                },
                {
                    "operationDate": "2026-12-03",
                    "operationType": "Repo",
                    "totalAmtSubmitted": 8000000,
                    "totalAmtAccepted": 8000000,
                    "details": [{"awardRate": 4.00}],
                },
                {
                    "operationDate": "2026-12-04",
                    "operationType": "Repo",
                    "totalAmtSubmitted": 0,
                    "totalAmtAccepted": 0,
                    "details": [],
                },
                {
                    "operationDate": "2026-12-04",
                    "operationType": "Reverse Repo",
                    "totalAmtSubmitted": 50000000000,
                    "totalAmtAccepted": 50000000000,
                    "details": [],
                },
            ]
        }
    }
    pts = MacroLiquidityProvider.parse_nyfed_srf_json(json.dumps(payload))
    assert len(pts) == 2
    assert pts[0].obs_date == "2026-12-03"
    assert pts[0].value == pytest.approx(1.01, abs=1e-6)
    assert pts[0].meta["operation_count"] == 2
    assert pts[0].meta["award_rate_pct"] == pytest.approx(4.0)
    # Valid $0 accepted SRF day must be preserved as 0.0 (not dropped), and Reverse Repo excluded
    assert pts[1].obs_date == "2026-12-04"
    assert pts[1].value == pytest.approx(0.0)


def test_parse_ofr_fsi_csv_extracts_all_five_subfactors():
    csv_text = (
        "Date,OFR FSI,Credit,Equity valuation,Safe assets,Funding,Volatility,"
        "United States,Other advanced economies,Emerging markets\n"
        "2026-12-02,-1.783,-0.829,-0.402,-0.292,-0.062,-0.198,-0.892,-0.433,-0.458\n"
    )
    pts = MacroLiquidityProvider.parse_ofr_fsi_csv(csv_text)
    assert len(pts) == 1
    assert pts[0].value == pytest.approx(-1.783)
    assert pts[0].meta["credit"] == pytest.approx(-0.829)
    assert pts[0].meta["funding"] == pytest.approx(-0.062)
    assert pts[0].meta["volatility"] == pytest.approx(-0.198)


def test_parse_fed_svensson_csv_and_yahoo_move_and_nyfed_pd():
    sven_csv = (
        '"Note: Research product"\n'
        "\n"
        "Date,BETA0,SVENPY02,SVENPY05,SVENPY10,SVENPY20,SVENPY30\n"
        "2026-11-26,NA,NA,NA,NA,NA,NA\n"
        "2026-11-27,4.5,4.6805,4.7723,5.0047,5.3364,5.4001\n"
    )
    sven_pts = MacroLiquidityProvider.parse_fed_svensson_csv(sven_csv)
    assert len(sven_pts) == 1
    assert sven_pts[0].obs_date == "2026-11-27"
    assert sven_pts[0].meta["10"] == pytest.approx(5.0047)

    move_json = json.dumps({
        "chart": {
            "result": [{
                "timestamp": [1796342400],  # 2026-12-04 UTC
                "indicators": {
                    "quote": [{
                        "close": [90.43],
                        "high": [93.1],
                        "low": [89.2],
                    }]
                }
            }]
        }
    })
    move_pts = MacroLiquidityProvider.parse_yahoo_move_json(move_json)
    assert len(move_pts) == 1
    assert move_pts[0].value == pytest.approx(90.43)
    assert move_pts[0].meta["high"] == pytest.approx(93.1)

    pd_json = json.dumps({
        "pd": {
            "timeseries": [
                {"asofdate": "2026-11-25", "keyid": "PDFTD-USTET", "value": "73545"},
            ]
        }
    })
    pd_pts = MacroLiquidityProvider.parse_nyfed_pd_json(pd_json, "nyfed_pd_treasury_fails", "PDFTD-USTET")
    assert len(pd_pts) == 1
    assert pd_pts[0].value == pytest.approx(73.545)


# ------------------------------------------------------------------
# 2. Provider-Independent Analytics & Interpretation Tests
# ------------------------------------------------------------------
def _sample_raw_map() -> dict[str, list[LiquidityRawPoint]]:
    """Deterministic realistic fixture covering all 12 core + 10 extended series."""
    dates_daily = ["2026-11-02", "2026-12-01", "2026-12-02", "2026-12-03"]
    dates_weekly = ["2026-11-04", "2026-11-25", "2026-12-02"]

    def mk(sid: str, pairs: list[tuple[str, float]], src: str = "TEST", metas=None):
        out = []
        for idx, (d, v) in enumerate(pairs):
            m = metas[idx] if metas else {}
            out.append(LiquidityRawPoint(series_id=sid, obs_date=d, value=v, meta=m, source=src))
        return out

    return {
        "fred_sofr": mk("fred_sofr", list(zip(dates_daily, [3.88, 3.91, 3.99, 3.93])), "FRED:SOFR"),
        "fred_iorb": mk("fred_iorb", list(zip(dates_daily, [3.90, 3.90, 3.90, 3.90])), "FRED:IORB"),
        "fred_effr": mk("fred_effr", list(zip(dates_daily, [3.83, 3.85, 3.88, 3.89])), "FRED:EFFR"),
        "fred_hy_oas": mk("fred_hy_oas", list(zip(dates_daily, [3.20, 3.40, 3.45, 3.48])), "FRED:BAMLH0A0HYM2"),
        "fred_ig_oas": mk("fred_ig_oas", list(zip(dates_daily, [0.85, 0.90, 0.92, 0.93])), "FRED:BAMLC0A0CM"),
        "fred_dcpf3m": mk("fred_dcpf3m", list(zip(dates_daily, [4.30, 4.26, 4.44, 4.18])), "FRED:DCPF3M"),
        "fred_dtb3": mk("fred_dtb3", list(zip(dates_daily, [4.20, 4.22, 4.22, 4.22])), "FRED:DTB3"),
        "fred_wresbal": mk("fred_wresbal", list(zip(dates_weekly, [3100000.0, 2980000.0, 2905422.0])), "FRED:WRESBAL"),
        "fred_walcl": mk("fred_walcl", list(zip(dates_weekly, [6800000.0, 6760000.0, 6737773.0])), "FRED:WALCL"),
        "fred_wtregen": mk("fred_wtregen", list(zip(dates_weekly, [850000.0, 910000.0, 962700.0])), "FRED:WTREGEN"),
        "fred_rrpontsyd": mk("fred_rrpontsyd", list(zip(dates_daily, [15.0, 2.0, 1.0, 0.504])), "FRED:RRPONTSYD"),
        "nyfed_srf": mk(
            "nyfed_srf",
            list(zip(dates_daily, [0.0, 0.0, 2.6, 1.01])),
            "NYFED:SRF_API",
            metas=[
                {"operation_count": 2},
                {"operation_count": 2},
                {"operation_count": 2, "award_rate_pct": 4.0},
                {"operation_count": 2, "award_rate_pct": 4.0},
            ],
        ),
        "nyfed_rde": mk(
            "nyfed_rde",
            [("2026-10-20", -0.3843), ("2026-11-16", -0.3268)],
            "NYFED:RDE",
            metas=[
                {"p025": -0.768, "p16": -0.578, "p84": -0.172, "p975": 0.027},
                {"p025": -0.704, "p16": -0.536, "p84": -0.110, "p975": 0.106},
            ],
        ),
        "fed_svenpy": mk(
            "fed_svenpy",
            [("2026-11-27", 5.00)],
            "FED_BOARD:FEDS200628",
            metas=[{"02": 4.68, "05": 4.77, "10": 5.00, "20": 5.34, "30": 5.40}],
        ),
        "fred_dgs2": mk("fred_dgs2", [("2026-11-27", 4.69), ("2026-12-03", 4.65)]),
        "fred_dgs5": mk("fred_dgs5", [("2026-11-27", 4.74), ("2026-12-03", 4.72)]),
        "fred_dgs10": mk("fred_dgs10", [("2026-11-27", 4.94), ("2026-12-03", 4.87)]),
        "fred_dgs20": mk("fred_dgs20", [("2026-11-27", 5.36), ("2026-12-03", 5.29)]),
        "fred_dgs30": mk("fred_dgs30", [("2026-11-27", 5.33), ("2026-12-03", 5.26)]),
        "yahoo_move": mk("yahoo_move", list(zip(dates_daily, [88.0, 90.55, 89.43, 92.72])), "YAHOO:^MOVE"),
        "nyfed_pd_treasury_fails": mk("nyfed_pd_treasury_fails", list(zip(dates_weekly, [45.0, 73.5, 75.0])), "NYFED:PD"),
        "nyfed_pd_treasury_volume": mk("nyfed_pd_treasury_volume", list(zip(dates_weekly, [920.0, 1047.2, 1010.0])), "NYFED:PD"),
        "nyfed_pd_treasury_positions": mk("nyfed_pd_treasury_positions", list(zip(dates_weekly, [450.0, 520.0, 515.0])), "NYFED:PD"),
        "ofr_fsi": mk(
            "ofr_fsi",
            [("2026-12-01", -1.747), ("2026-12-02", -1.783)],
            "OFR:FSI",
            metas=[
                {"credit": -0.797, "equity_valuation": -0.400, "safe_assets": -0.289, "funding": -0.156, "volatility": -0.105},
                {"credit": -0.829, "equity_valuation": -0.402, "safe_assets": -0.292, "funding": -0.062, "volatility": -0.198, "united_states": -0.892},
            ],
        ),
        "fred_nfci": mk("fred_nfci", [("2026-11-20", -0.42), ("2026-11-27", -0.407)]),
        "fred_anfci": mk("fred_anfci", [("2026-11-20", -0.44), ("2026-11-27", -0.428)]),
        "fred_stlfsi4": mk("fred_stlfsi4", [("2026-11-27", -0.143)]),
        "fred_vixcls": mk("fred_vixcls", [("2026-12-03", 18.46)]),
        "fred_t10y2y": mk("fred_t10y2y", [("2026-12-03", 0.22)]),
        "nyfed_sofr_dist": mk(
            "nyfed_sofr_dist",
            list(zip(dates_daily, [8.0, 10.0, 14.0, 12.0])),
            "NYFED:SOFR_DIST",
            metas=[
                {"p1_pct": 3.85, "p99_pct": 3.93, "volume_b": 2100.0},
                {"p1_pct": 3.86, "p99_pct": 3.96, "volume_b": 2150.0},
                {"p1_pct": 3.88, "p99_pct": 4.02, "volume_b": 2200.0},
                {"p1_pct": 3.88, "p99_pct": 4.00, "volume_b": 2180.0},
            ],
        ),
        "fred_dfii10": mk("fred_dfii10", list(zip(dates_daily, [1.95, 2.02, 2.05, 2.04])), "FRED:DFII10"),
        "fred_t10yie": mk("fred_t10yie", list(zip(dates_daily, [2.25, 2.28, 2.29, 2.30])), "FRED:T10YIE"),
        "fred_dtwexbgs": mk("fred_dtwexbgs", list(zip(dates_daily, [124.2, 125.1, 125.5, 125.3])), "FRED:DTWEXBGS"),
    }


def test_derived_calculations_match_exact_macro_formulas():
    derived = compute_derived_series_map(_sample_raw_map())

    # SOFR-IORB: (3.93 - 3.90)*100 = +3.0 bps
    assert derived["sofr_iorb"][-1].value == pytest.approx(3.0)
    # EFFR-IORB: (3.89 - 3.90)*100 = -1.0 bps
    assert derived["effr_iorb"][-1].value == pytest.approx(-1.0)
    # HY OAS: 3.48% -> 348.0 bps
    assert derived["hy_oas"][-1].value == pytest.approx(348.0)
    # CP-T-Bill: (4.18 - 4.22)*100 = -4.0 bps
    assert derived["cp_tbill_spread"][-1].value == pytest.approx(-4.0)
    # Bank Reserves: 2,905,422 M -> 2.9054 T
    assert derived["bank_reserves"][-1].value == pytest.approx(2.9054, abs=1e-4)
    # Fed Net Liquidity on 2026-12-02: (6,737,773 - 962,700 - 1.0*1000) / 1e6 = 5.774073 T
    assert derived["fed_net_liquidity"][-1].value == pytest.approx(5.7741, abs=1e-4)
    # Treasury Curve Fitting Noise RMSE on 2026-11-27: diffs = [+1, -3, -6, +2, -7] bps
    expected_rmse = math.sqrt((1**2 + 3**2 + 6**2 + 2**2 + 7**2) / 5.0)
    assert derived["treasury_market_depth"][-1].value == pytest.approx(expected_rmse, abs=1e-2)


def test_empty_data_strictly_returns_na_never_zero():
    dash = build_liquidity_dashboard(raw_map={}, today=datetime.date(2026, 12, 7))
    assert dash.diagnosis.composite_stress_score is None
    assert dash.diagnosis.regime == "unavailable"
    assert dash.diagnosis.core_available_count == 0
    assert dash.diagnosis.core_total_count == 12
    assert len(dash.indicators) == len(INDICATOR_SPECS)
    for ind in dash.indicators:
        assert ind.latest_value is None
        assert ind.display_value == "N/A"
        assert ind.status == "unavailable"
        assert "N/A" in ind.reading_interpretation_zh or "暂无" in ind.reading_headline_zh
        assert ind.reading_headline_en
        assert "N/A" in ind.reading_interpretation_en or "not yet" in ind.reading_interpretation_en.lower()
        assert ind.what_it_measures_en
        assert ind.how_to_read_en
    assert dash.diagnosis.headline_en
    assert dash.diagnosis.narrative_en
    assert dash.status_message_en


def test_dashboard_includes_all_12_core_indicators_and_dynamic_explanations():
    dash = build_liquidity_dashboard(
        raw_map=_sample_raw_map(),
        lookback_days=365,
        today=datetime.date(2026, 12, 7),
    )
    assert dash.diagnosis.core_available_count == 12
    assert dash.diagnosis.total_available_count == len(INDICATOR_SPECS)
    assert dash.diagnosis.composite_stress_score is not None
    assert 0.0 <= dash.diagnosis.composite_stress_score <= 100.0
    assert len(dash.pillars) == 5

    core_ids = {ind.id for ind in dash.indicators if ind.is_core}
    expected_core_ids = {
        "sofr_iorb",
        "effr_iorb",
        "hy_oas",
        "cp_tbill_spread",
        "rde",
        "srf_usage",
        "bank_reserves",
        "treasury_market_depth",
        "move_index",
        "ofr_fsi",
        "fed_net_liquidity",
        "nfci",
    }
    assert core_ids == expected_core_ids

    by_id = {ind.id: ind for ind in dash.indicators}
    # Verify non-empty dynamic interpretations (both zh and en) and regime classifications
    assert by_id["sofr_iorb"].status == "caution"
    assert "SOFR" in by_id["sofr_iorb"].reading_interpretation_zh
    assert "SOFR" in by_id["sofr_iorb"].reading_interpretation_en
    assert by_id["rde"].status == "caution"
    assert "68% 置信区间" in by_id["rde"].reading_interpretation_zh
    assert "68% credible band" in by_id["rde"].reading_interpretation_en
    assert by_id["ofr_fsi"].status == "loose"
    assert "五大分项" in by_id["ofr_fsi"].reading_interpretation_zh
    assert "Top contributing pillar" in by_id["ofr_fsi"].reading_interpretation_en
    assert by_id["fed_net_liquidity"].components  # WALCL, TGA, ON RRP breakdown present
    assert by_id["treasury_market_depth"].components  # Per-tenor residuals + Primary Dealer linkage

    # Verify bilingual English fields populated across diagnosis, pillars, and all 22 indicators
    assert dash.diagnosis.regime_label_en
    assert dash.diagnosis.headline_en
    assert dash.diagnosis.narrative_en
    for p in dash.pillars:
        assert p.name_en
        assert p.status_label_en
        assert p.summary_en
    for ind in dash.indicators:
        assert ind.status_label_en
        assert ind.reading_headline_en
        assert ind.reading_interpretation_en
        assert ind.what_it_measures_en
        assert ind.how_to_read_en
        for band in ind.threshold_bands:
            assert band.label_en
            assert band.meaning_en


def test_classify_and_score_monotonicity():
    s_loose, score_loose, _ = classify_and_score("hy_oas", 300.0, "higher_is_worse")
    s_stress, score_stress, _ = classify_and_score("hy_oas", 700.0, "higher_is_worse")
    assert s_loose == "loose"
    assert s_stress == "stress"
    assert score_loose < score_stress

    # Lower-is-worse (RDE)
    r_loose, r_score_loose, _ = classify_and_score("rde", -0.02, "lower_is_worse")
    r_stress, r_score_stress, _ = classify_and_score("rde", -0.75, "lower_is_worse")
    assert r_loose == "loose"
    assert r_stress == "stress"
    assert r_score_loose < r_score_stress


# ------------------------------------------------------------------
# 3. Repository & FastAPI Integration Tests (In-Memory SQLite)
# ------------------------------------------------------------------
def test_repository_upsert_idempotency(db_session):
    pts = [
        LiquidityRawPoint(series_id="fred_sofr", obs_date="2026-12-03", value=3.93, source="FRED:SOFR"),
        LiquidityRawPoint(series_id="fred_sofr", obs_date="2026-12-03", value=3.94, source="FRED:SOFR"),
    ]
    saved = upsert_liquidity_points(db_session, pts)
    assert saved == 1
    counts = get_liquidity_series_counts(db_session)
    assert counts["fred_sofr"] == 1
    loaded = get_liquidity_series_map(db_session, ["fred_sofr"])
    assert loaded["fred_sofr"][0].value == pytest.approx(3.94)


def test_liquidity_api_endpoints_offline(api_client, db_session):
    # Empty DB first
    r0 = api_client.get("/api/liquidity/dashboard")
    assert r0.status_code == 200
    body0 = r0.json()
    assert body0["diagnosis"]["composite_stress_score"] is None
    assert body0["status_message"] is not None
    assert body0["status_message_en"] is not None

    # Seed isolated in-memory DB with realistic observations
    all_pts = [pt for pts in _sample_raw_map().values() for pt in pts]
    upsert_liquidity_points(db_session, all_pts)

    r1 = api_client.get("/api/liquidity/dashboard?lookback_days=365")
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["diagnosis"]["core_available_count"] == 12
    assert body1["diagnosis"]["narrative_en"]
    assert len(body1["indicators"]) == len(INDICATOR_SPECS)

    # Indicator history endpoint
    r2 = api_client.get("/api/liquidity/indicator/rde/history?lookback_days=730")
    assert r2.status_code == 200
    hist = r2.json()
    assert hist["indicator"]["id"] == "rde"
    assert len(hist["history"]) == 2
    assert hist["history"][-1]["meta"]["p16"] == pytest.approx(-0.536)

    # Unknown indicator -> 404
    r404 = api_client.get("/api/liquidity/indicator/nonexistent_series/history")
    assert r404.status_code == 404

    # CSV export endpoint
    r_csv = api_client.get("/api/liquidity/export")
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers["content-type"]
    assert "sofr_iorb" in r_csv.text
    assert "reading_interpretation_zh" in r_csv.text

    # Refresh status endpoint
    r_st = api_client.get("/api/liquidity/refresh/status")
    assert r_st.status_code == 200
    assert "status" in r_st.json()


@pytest.mark.parametrize("case", ["empty", "partial", "complete"])
def test_liquidity_golden_outputs(case):
    """Byte-for-byte snapshot of all derived points, stress history and dashboard fields."""
    from pathlib import Path
    from app.analytics.liquidity_metrics import compute_daily_liquidity_stress_history

    raw = _sample_raw_map()
    if case == "empty":
        raw = {}
    elif case == "partial":
        raw = {key: series[:2] for key, series in raw.items() if key in ("fred_sofr", "fred_iorb", "fred_effr")}
    output = {
        "derived": {k: [p.model_dump(mode="json") for p in v] for k, v in compute_derived_series_map(raw).items()},
        "history": compute_daily_liquidity_stress_history(raw),
        "dashboard": build_liquidity_dashboard(raw, today=datetime.date(2026, 12, 7)).model_dump(mode="json"),
    }
    actual = json.dumps(output, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=1) + "\n"
    expected = Path(__file__).with_name("golden") / f"liquidity-{case}.json"
    assert actual.encode() == expected.read_bytes()
