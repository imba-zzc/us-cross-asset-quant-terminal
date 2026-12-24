from __future__ import annotations
import datetime
import json
import math
import pytest

from app.analytics.advanced_vol import (
    build_strategy_template,
    calculate_earnings_implied_move,
    calculate_forward_volatility,
    calculate_implied_correlation_and_dispersion,
    estimate_risk_neutral_tail_probs,
    evaluate_option_strategy,
)
from app.analytics.market_calendar import add_us_business_days
from app.analytics.backtest import (
    BacktestObs,
    run_custom_signal_backtest,
    run_regime_forward_backtest,
)
from app.analytics.cds_pricing import (
    calculate_forward_hazard_curve,
    calibrate_merton_leverage,
    merton_fair_cds_bps,
)
from app.analytics.pricing import bsm_greeks
from app.db.cds_repository import upsert_cds_observations
from app.db.liquidity_repository import upsert_liquidity_points
from app.db.repository import upsert_records
from app.models.cds import CdsDailyObservation
from app.models.dashboard import SmilePoint, TickerSkewRecord
from app.models.liquidity import LiquidityRawPoint
from app.providers.macro_liquidity import MacroLiquidityProvider
from app.services.calendar_service import parse_nasdaq_earnings_json


# ------------------------------------------------------------------
# 1. Pure Math Unit Tests (100% Offline, Provider-Independent)
# ------------------------------------------------------------------
def test_bsm_greeks_put_call_parity_and_signs():
    c = bsm_greeks(S=100.0, K=100.0, T=30 / 365.0, r=0.04, q=0.01, sigma=0.30, option_type="call")
    p = bsm_greeks(S=100.0, K=100.0, T=30 / 365.0, r=0.04, q=0.01, sigma=0.30, option_type="put")
    assert c["method"] == "local_bsm"
    # Put-Call parity for Gamma, Vega, Vanna, Volga
    assert c["gamma"] == pytest.approx(p["gamma"], abs=1e-5)
    assert c["vega"] == pytest.approx(p["vega"], abs=1e-4)
    assert c["vanna"] == pytest.approx(p["vanna"], abs=1e-4)
    assert c["volga"] == pytest.approx(p["volga"], abs=1e-4)
    assert c["gamma"] > 0
    assert c["vega"] > 0
    assert c["theta"] < 0
    assert c["delta"] - p["delta"] == pytest.approx(math.exp(-0.01 * 30 / 365.0), abs=1e-3)


def test_forward_volatility_and_calendar_arbitrage_detection():
    # Normal contango: 30D=25%, 90D=30% -> forward vol > 30%
    res = calculate_forward_volatility(0.25, 30, 0.30, 90)
    assert res["is_calendar_arb"] is False
    expected = math.sqrt((0.30 ** 2 * 90 - 0.25 ** 2 * 30) / 60.0)
    assert res["forward_vol"] == pytest.approx(expected, abs=1e-4)

    # Extreme backwardation triggering negative forward variance (calendar arbitrage)
    arb = calculate_forward_volatility(0.80, 30, 0.35, 90)
    assert arb["is_calendar_arb"] is True
    assert arb["forward_vol"] is None

    # Earnings implied move extraction
    em = calculate_earnings_implied_move(atm_iv=0.45, dte=30, iv_90d=0.35, term_dte=90, days_to_earnings=10)
    assert em is not None and em > 0
    # Outside 30D window -> strictly None
    assert calculate_earnings_implied_move(atm_iv=0.45, dte=30, iv_90d=0.35, term_dte=90, days_to_earnings=40) is None


def test_breeden_litzenberger_risk_neutral_tail_probs():
    # Build realistic downward-sloping equity volatility smile across 9 strikes
    spot = 100.0
    smile = [
        SmilePoint(strike=75, moneyness_pct=-25, delta=-0.06, iv=0.44, option_type="put"),
        SmilePoint(strike=85, moneyness_pct=-15, delta=-0.16, iv=0.38, option_type="put"),
        SmilePoint(strike=90, moneyness_pct=-10, delta=-0.25, iv=0.35, option_type="put"),
        SmilePoint(strike=95, moneyness_pct=-5, delta=-0.38, iv=0.32, option_type="put"),
        SmilePoint(strike=100, moneyness_pct=0, delta=0.50, iv=0.30, option_type="call"),
        SmilePoint(strike=105, moneyness_pct=5, delta=0.36, iv=0.28, option_type="call"),
        SmilePoint(strike=110, moneyness_pct=10, delta=0.24, iv=0.27, option_type="call"),
        SmilePoint(strike=115, moneyness_pct=15, delta=0.14, iv=0.27, option_type="call"),
        SmilePoint(strike=125, moneyness_pct=25, delta=0.05, iv=0.28, option_type="call"),
    ]
    res = estimate_risk_neutral_tail_probs(spot=spot, forward=100.3, r=0.04, q=0.0, dte=30, smile_points=smile)
    assert res["valid"] is True
    assert res["prob_down_10pct"] > res["prob_down_20pct"] > 0
    # Put-skewed smile should price fatter left tail than right tail
    assert res["prob_down_10pct"] > res["prob_up_10pct"]
    assert len(res["pdf_points"]) > 10

    # Fewer than 5 smile points -> never fabricated
    sparse = estimate_risk_neutral_tail_probs(spot=spot, forward=100.3, r=0.04, q=0.0, dte=30, smile_points=smile[:3])
    assert sparse["valid"] is False
    assert sparse["prob_down_10pct"] is None


def test_implied_correlation_and_dispersion_exact_identity():
    # For N=4 equal-vol stocks sigma_i=0.40 with true correlation rho=0.50:
    # sigma_idx^2 = (1/16)*4*(0.16) + (0.50/16)*12*(0.16) = 0.04 + 0.06 = 0.10 => sigma_idx = sqrt(0.10)
    idx_iv = math.sqrt(0.10)
    res = calculate_implied_correlation_and_dispersion(
        index_iv=idx_iv,
        constituent_ivs=[0.40, 0.40, 0.40, 0.40],
        index_skew_vol=5.0,
        constituent_skews_vol=[7.0, 8.0, 9.0, 10.0],
    )
    assert res["implied_correlation"] == pytest.approx(0.50, abs=1e-3)
    assert res["dispersion_vol_points"] == pytest.approx((0.40 - idx_iv) * 100.0, abs=0.05)
    assert res["skew_dispersion_vol"] == pytest.approx(3.5, abs=1e-2)


def test_strategy_sandbox_templates_and_2d_matrix(quoted_terms):
    for tid in ("put_spread", "put_backspread", "risk_reversal", "short_strangle", "iron_condor", "calendar_spread"):
        legs = build_strategy_template(tid, quoted_terms())
        assert len(legs) >= 2
        ev = evaluate_option_strategy(spot=150.0, r=0.04, q=0.0, legs=legs, days_elapsed=7)
        assert ev["method"] == "local_bsm"
        assert len(ev["pnl_matrix"]) == 5
        assert len(ev["payoff_curve"]) > 10


def test_cds_forward_hazard_curve_and_merton_roundtrip():
    # Normal upward credit curve
    fh = calculate_forward_hazard_curve(spread_1y_bps=40.0, spread_3y_bps=70.0, spread_5y_bps=100.0, spread_10y_bps=130.0)
    assert fh["has_negative_forward_hazard"] is False
    assert len(fh["segments"]) == 4
    assert fh["segments"][0]["segment"] == "0Y-1Y"

    # Deeply inverted distressed credit curve (1Y * 1 > 5Y * 5 -> negative forward hazard)
    inv = calculate_forward_hazard_curve(spread_1y_bps=700.0, spread_5y_bps=120.0)
    assert inv["has_negative_forward_hazard"] is True

    # Merton calibration exact roundtrip
    lev = calibrate_merton_leverage(target_cds_bps=115.0, ref_equity_vol=0.38, risk_free_rate=0.041, recovery=0.40)
    assert lev is not None and 0.02 <= lev <= 0.96
    fair = merton_fair_cds_bps(equity_vol=0.38, leverage_ratio=lev, risk_free_rate=0.041, recovery=0.40)
    assert fair == pytest.approx(115.0, abs=0.5)


def test_backtest_cooldown_transitions_and_custom_signal():
    base_d = datetime.date(2026, 1, 2)
    series = []
    px = 100.0
    for i in range(45):
        d = add_us_business_days(base_d, i).isoformat()
        # Alternate regime around day 10 and day 25
        sk = 85.0 if (10 <= i <= 18 or 25 <= i <= 32) else 50.0
        ivr = 20.0 if (10 <= i <= 18 or 25 <= i <= 32) else 45.0
        px = px * (1.006 if i >= 12 else 0.998)
        series.append(
            BacktestObs(
                symbol="TEST",
                valuation_date=d,
                underlying_price=round(px, 2),
                skew_score=sk,
                iv_rank=ivr,
                atm_iv=0.32,
                raw_put_skew_vol_points=6.0,
                vrp_vol_points=7.0 if sk >= 80 else 1.0,
            )
        )

    all_res = run_regime_forward_backtest({"TEST": series}, horizons=(5,), cooldown_days=0)
    cd_res = run_regime_forward_backtest({"TEST": series}, horizons=(5,), cooldown_days=10)
    tr_res = run_regime_forward_backtest({"TEST": series}, horizons=(5,), transitions_only=True)

    n_all = all_res["low_high"]["horizons"]["5d"]["samples"]
    n_cd = cd_res["low_high"]["horizons"]["5d"]["samples"]
    n_tr = tr_res["low_high"]["horizons"]["5d"]["samples"]
    assert n_all > n_cd > 0
    assert n_tr == 2  # Entered low_high on day 10 and day 25

    cust = run_custom_signal_backtest(
        {"TEST": series},
        horizon=5,
        direction="long",
        min_skew_score=80.0,
        min_vrp=5.0,
        cooldown_days=5,
    )
    assert cust["samples"] >= 2
    assert len(cust["equity_curve"]) >= 2


def test_nyfed_sofr_dist_parser_and_nasdaq_earnings_parser():
    sofr_json = json.dumps({
        "refRates": [
            {
                "effectiveDate": "2026-12-03",
                "percentRate": 3.93,
                "percentPercentile1": 3.85,
                "percentPercentile25": 3.90,
                "percentPercentile75": 3.96,
                "percentPercentile99": 4.08,
                "volumeInBillions": 2250,
            }
        ]
    })
    pts = MacroLiquidityProvider.parse_nyfed_sofr_dist_json(sofr_json)
    assert len(pts) == 1
    assert pts[0].value == pytest.approx(23.0, abs=1e-2)
    assert pts[0].meta["volume_b"] == 2250.0

    nasdaq_payload = {
        "data": {
            "rows": [
                {"symbol": "NVDA", "name": "NVIDIA Corp", "time": "time-after-hours"},
                {"symbol": "ZZZZ", "name": "Not In Universe", "time": "time-pre-market"},
            ]
        }
    }
    evs = parse_nasdaq_earnings_json(nasdaq_payload, "2026-12-18", {"NVDA", "SPY"})
    assert len(evs) == 1
    assert evs[0]["symbol"] == "NVDA"
    assert evs[0]["timing"] == "amc"


# ------------------------------------------------------------------
# 2. Full FastAPI Integration Tests (In-Memory SQLite, 100% Offline)
# ------------------------------------------------------------------
def _seed_three_pillars(db_session):
    dates = [(datetime.date(2026, 11, 1) + datetime.timedelta(days=i)).isoformat() for i in range(30)]
    opt_records = []
    for idx, d in enumerate(dates):
        for sym, px, iv, sk, ivr, sks in [
            ("SPY", 580.0 + idx * 0.5, 0.16, 4.5, 35.0, 55.0),
            ("QQQ", 500.0 + idx * 0.6, 0.21, 5.2, 42.0, 62.0),
            ("NVDA", 135.0 + idx * 0.8, 0.48, 8.5, 65.0, 84.0),
            ("ORCL", 175.0 - idx * 0.2, 0.36, 9.2, 72.0, 88.0),
            ("MSFT", 425.0 + idx * 0.3, 0.24, 5.8, 30.0, 58.0),
            ("META", 590.0 + idx * 0.4, 0.34, 6.2, 48.0, 66.0),
        ]:
            opt_records.append(
                TickerSkewRecord(
                    symbol=sym,
                    valuation_date=d,
                    underlying_price=px,
                    expiration=(datetime.date.fromisoformat(d) + datetime.timedelta(days=30)).isoformat(),
                    dte=30,
                    put_contract_details=dict(target_delta=-.25, source_contracts=[
                        dict(strike=px*.97, option_type="put", bid=3.8, ask=4.2, mid=4., iv=iv+.02, delta=-.25)
                    ]),
                    risk_free_rate=0.04,
                    implied_forward=px * math.exp(0.04 * 30 / 365),
                    implied_carry=0.0,
                    put_25d_iv=iv + sk / 200.0,
                    put_25d_delta=-0.25,
                    call_25d_iv=iv - sk / 200.0,
                    call_25d_delta=0.25,
                    atm_iv=iv,
                    raw_put_skew=sk / 100.0,
                    raw_put_skew_vol_points=sk,
                    skew_score=sks,
                    classification="high" if sks >= 80 else "balanced",
                    iv_rank=ivr,
                    iv_classification="high" if ivr >= 60 else "neutral",
                    iv_90d=iv * 0.94,
                    term_slope_30_90=round((iv - iv * 0.94) * 100.0, 2),
                    term_dte=90,
                    status="valid",
                    provider="thetadata",
                )
            )
    upsert_records(db_session, opt_records)

    cds_obs = []
    for idx, d in enumerate(dates):
        cds_obs.append(
            CdsDailyObservation(
                symbol="ORCL",
                entity_name="Oracle Corporation",
                category="big_tech",
                trade_date=d,
                par_spread_bps=120.0 + idx * 1.2,
                spread_1y_bps=70.0,
                spread_3y_bps=100.0,
                spread_10y_bps=145.0,
                implied_pd_5y_pct=10.5,
                trade_count=8,
                pricing_method="direct_spread",
                status="valid",
            )
        )
        cds_obs.append(
            CdsDailyObservation(
                symbol="CDX_IG",
                entity_name="CDX.NA.IG 5Y Index",
                category="benchmark",
                trade_date=d,
                par_spread_bps=55.0 + idx * 0.2,
                trade_count=20,
                pricing_method="direct_spread",
                status="valid",
            )
        )
    upsert_cds_observations(db_session, cds_obs)

    liq_pts = []
    for idx, d in enumerate(dates):
        liq_pts.extend([
            LiquidityRawPoint(series_id="fred_sofr", obs_date=d, value=3.95 + idx * 0.002, source="FRED:SOFR"),
            LiquidityRawPoint(series_id="fred_iorb", obs_date=d, value=3.90, source="FRED:IORB"),
            LiquidityRawPoint(series_id="fred_hy_oas", obs_date=d, value=3.80 + idx * 0.02, source="FRED:HY"),
            LiquidityRawPoint(series_id="yahoo_move", obs_date=d, value=95.0 + idx * 0.5, source="YAHOO:^MOVE"),
            LiquidityRawPoint(series_id="nyfed_srf", obs_date=d, value=2.5 if idx == len(dates) - 1 else 0.0, source="NYFED:SRF"),
            LiquidityRawPoint(series_id="fred_dgs2", obs_date=d, value=4.30, source="FRED:DGS2"),
            LiquidityRawPoint(series_id="fred_dgs5", obs_date=d, value=4.40, source="FRED:DGS5"),
            LiquidityRawPoint(series_id="fred_dgs10", obs_date=d, value=4.60, source="FRED:DGS10"),
            LiquidityRawPoint(series_id="fred_dtb3", obs_date=d, value=4.50, source="FRED:DTB3"),
        ])
    upsert_liquidity_points(db_session, liq_pts)


def test_workspace_tri_pillar_dispersion_portfolio_and_reports_api(api_client, db_session, monkeypatch, quoted_terms):
    from app.config import settings
    monkeypatch.setattr(settings, "SKEW_SCORE_METHOD", "cross_sectional_percentile")
    _seed_three_pillars(db_session)

    # 1. Watchlist SQLite CRUD
    r_wl = api_client.put("/api/watchlists", json={"groups": [{"id": "default", "name": "Core", "symbols": ["NVDA", "ORCL"]}]})
    assert r_wl.status_code == 200
    assert r_wl.json()["groups"][0]["symbols"] == ["NVDA", "ORCL"]

    # 2. Custom Alert Rules + Evaluation + History
    r_rule = api_client.post(
        "/api/alerts/rules",
        json={
            "name": "Watchlist High Skew",
            "scope": "watchlist",
            "metric": "skew_score",
            "operator": ">=",
            "threshold": 80,
            "severity": "warning",
        },
    )
    assert r_rule.status_code == 200
    r_eval = api_client.post("/api/alerts/evaluate?persist=true")
    assert r_eval.status_code == 200
    assert r_eval.json()["count"] >= 2
    r_hist = api_client.get("/api/alerts/history")
    assert r_hist.status_code == 200
    assert len(r_hist.json()["items"]) >= 2

    # 3. Portfolio CRUD & Cross-Asset Risk Overlay + Tail Hedge
    r_pos = api_client.post("/api/portfolio/positions", json={"symbol": "NVDA", "asset_type": "stock", "quantity": 100, "avg_cost": 120.0})
    assert r_pos.status_code == 200
    r_risk = api_client.get("/api/portfolio/risk?hedge_benchmark=SPY")
    assert r_risk.status_code == 200
    risk_body = r_risk.json()
    assert risk_body["position_count"] == 1
    assert risk_body["totals"]["gross_exposure_usd"] > 10000
    assert risk_body["tail_hedge"]["benchmark"] == "SPY"

    # 4. Macro & Earnings Calendar CRUD
    r_cal_add = api_client.post(
        "/api/calendar/events",
        json={"event_date": "2026-12-10", "event_type": "earnings", "symbol": "ORCL", "title": "ORCL Q2 Earnings"},
    )
    assert r_cal_add.status_code == 200
    r_cal = api_client.get("/api/calendar?days_ahead=365&days_back=90")
    assert r_cal.status_code == 200
    assert r_cal.json()["macro_count"] >= 1

    # 5. Three-Pillar Synthesis, Dispersion, Custom Backtest, Strategy Sandbox & Tearsheets
    r_tri = api_client.get("/api/analytics/tri-pillar?lookback_days=180")
    assert r_tri.status_code == 200
    assert r_tri.json()["regime_clock"]["regime"] != "unavailable"
    assert len(r_tri.json()["series"]) >= 10

    r_disp = api_client.get("/api/analytics/dispersion?lookback_days=180")
    assert r_disp.status_code == 200
    assert len(r_disp.json()["baskets"]) == 4

    r_cbt = api_client.get("/api/analytics/backtest/custom?symbol=ALL&horizon=5&min_skew_score=80&cooldown_days=3")
    assert r_cbt.status_code == 200
    assert r_cbt.json()["samples"] >= 1

    # The original single put cannot establish a spread. Keep it as a rejection check.
    request = {"template_id": "put_spread", "days_elapsed": 5}
    sparse = api_client.post("/api/ticker/NVDA/strategy/evaluate", json=request)
    assert sparse.status_code == 422
    assert sparse.json()["detail"]["code"] in {"delta_too_far", "invalid_strike_order"}
    from app.db.repository import get_record_for_symbol_date, get_latest_valuation_date
    snapshot = get_record_for_symbol_date(db_session, "NVDA", get_latest_valuation_date(db_session))
    snapshot.chains = quoted_terms(snapshot.underlying_price, snapshot.valuation_date, snapshot.symbol).chains
    upsert_records(db_session, [snapshot])
    r_strat = api_client.post("/api/ticker/NVDA/strategy/evaluate", json={"template_id": "put_spread", "days_elapsed": 5})
    assert r_strat.status_code == 200
    assert len(r_strat.json()["pnl_matrix"]) == 5

    r_md = api_client.get("/api/reports/tearsheet?format=markdown&lang=zh")
    assert r_md.status_code == 200
    assert r_md.text.startswith("# 美股跨资产每日数据简报\n")
    assert "THETADATA FREE EOD · 1-DAY DELAYED · 本地 BSM 估算" in r_md.text
    assert 'filename="daily_quant_tearsheet.md"' in r_md.headers["content-disposition"]

    r_html = api_client.get("/api/reports/tearsheet?format=html&lang=en")
    assert r_html.status_code == 200
    assert "<html" in r_html.text
    assert "<title>US Cross-Asset Market Monitor — Daily Brief" in r_html.text
    assert "THETADATA FREE EOD · 1-DAY DELAYED · LOCAL BSM IV / Δ ESTIMATES" in r_html.text

    r_ai = api_client.post("/api/reports/ai-summary?lang=zh")
    assert r_ai.status_code == 200
    assert r_ai.json()["content"]

    r_health = api_client.get("/api/analytics/data-health")
    assert r_health.status_code == 200
    assert "liquidity" in r_health.json()
    assert r_health.json()["liquidity"]["available_indicators"] >= 4
