import datetime
import json
import math
from app.analytics.market_calendar import add_us_business_days
from app.analytics.backtest import BacktestObs, run_regime_forward_backtest
from app.analytics.volatility_metrics import (
    calculate_butterfly_25d,
    calculate_chain_volume_metrics,
    calculate_implied_move,
    calculate_normalized_skew,
    calculate_realized_volatility,
    calculate_vrp,
    classify_joint_regime,
    extract_iv_smile_points,
)
from app.db.cds_repository import upsert_cds_observations
from app.config import settings
from app.db.repository import upsert_records
from app.models.cds import CdsDailyObservation, CdsEntityConfig
from app.models.dashboard import ContractDetail, TickerSkewRecord
from app.models.market_data import OptionEODObservation
from app.providers.dtcc_cds import DtccCdsProvider


def test_realized_vol_and_vrp():
    # Insufficient data must return None (never 0)
    assert calculate_realized_volatility([100.0, 101.0, 102.0], window=20) is None

    # Alternating +/- 1% daily log moves produce ~15.87% annualized vol (0.01 * sqrt(252))
    prices = [100.0]
    for i in range(25):
        step = math.exp(0.01 if i % 2 == 0 else -0.01)
        prices.append(prices[-1] * step)
    hv20 = calculate_realized_volatility(prices, window=20)
    assert hv20 is not None
    assert 0.14 < hv20 < 0.18

    vrp, ratio = calculate_vrp(0.26, hv20)
    assert vrp is not None and vrp > 0
    assert ratio is not None and ratio > 1.0
    assert calculate_vrp(None, hv20) == (None, None)


def test_butterfly_normalized_skew_implied_move_and_volume():
    # Butterfly = (0.5 * (0.45 + 0.35) - 0.38) * 100 = +2.0 vol
    assert calculate_butterfly_25d(0.45, 0.35, 0.38) == 2.0
    assert calculate_butterfly_25d(0.45, None, 0.38) is None

    # Normalized skew = 0.08 / 0.40 = 0.20
    assert calculate_normalized_skew(0.08, 0.40) == 0.2
    assert calculate_normalized_skew(0.08, 0.0) is None

    pct, usd = calculate_implied_move(200.0, 0.365, 30)
    assert pct is not None and usd is not None
    expected_frac = 0.365 * math.sqrt(30 / 365.0)
    assert abs(pct - expected_frac * 100.0) < 0.05
    assert abs(usd - 200.0 * expected_frac) < 0.05

    chain = [
        OptionEODObservation(
            underlying="NVDA", valuation_date="2026-05-01", expiration="2026-06-01",
            dte=31, strike=120.0, option_type="put", bid=2.0, ask=2.2, mid=2.1, volume=3000,
        ),
        OptionEODObservation(
            underlying="NVDA", valuation_date="2026-05-01", expiration="2026-06-01",
            dte=31, strike=140.0, option_type="call", bid=2.0, ask=2.2, mid=2.1, volume=2000,
        ),
    ]
    pv, cv, ratio = calculate_chain_volume_metrics(chain)
    assert (pv, cv, ratio) == (3000, 2000, 1.5)


def test_smile_extraction_and_regime_classification():
    contracts = [
        ContractDetail(strike=85.0, option_type="put", bid=1.0, ask=1.2, mid=1.1, iv=0.45, delta=-0.10),
        ContractDetail(strike=92.0, option_type="put", bid=2.0, ask=2.2, mid=2.1, iv=0.39, delta=-0.25),
        ContractDetail(strike=100.0, option_type="put", bid=4.0, ask=4.2, mid=4.1, iv=0.34, delta=-0.49),
        ContractDetail(strike=100.0, option_type="call", bid=4.1, ask=4.3, mid=4.2, iv=0.34, delta=0.51),
        ContractDetail(strike=108.0, option_type="call", bid=2.0, ask=2.2, mid=2.1, iv=0.31, delta=0.25),
        ContractDetail(strike=115.0, option_type="call", bid=0.9, ask=1.1, mid=1.0, iv=0.30, delta=0.10),
    ]
    smile = extract_iv_smile_points(contracts, forward_or_spot=100.0)
    assert len(smile) >= 5
    assert smile[0].strike < smile[-1].strike
    assert any(p.bucket == "atm" for p in smile)

    assert classify_joint_regime(85.0, 20.0) == "low_high"
    assert classify_joint_regime(90.0, 75.0) == "high_high"
    assert classify_joint_regime(15.0, 70.0) == "high_low"
    assert classify_joint_regime(None, 50.0) is None


def test_regime_forward_backtest_deterministic():
    # 12 chronological observations where day 0 is low_high (Silent Tail Hedging)
    obs = []
    start = datetime.date(2026, 1, 2)
    for i in range(12):
        d = add_us_business_days(start, i).isoformat()
        obs.append(
            BacktestObs(
                symbol="NVDA",
                valuation_date=d,
                underlying_price=100.0 + i * 2.0,  # steady uptrend +2/day
                skew_score=85.0 if i == 0 else 50.0,
                iv_rank=20.0 if i == 0 else 45.0,
                atm_iv=0.30 if i <= 1 else 0.35,
                raw_put_skew_vol_points=6.0 if i == 0 else 4.0,
            )
        )
    res = run_regime_forward_backtest({"NVDA": obs}, horizons=(5, 10))
    low_high_5d = res["low_high"]["horizons"]["5d"]
    assert low_high_5d["samples"] == 1
    assert low_high_5d["avg_return_pct"] == 9.8  # T+1 EOD 102 -> T+6 EOD 112
    assert res["low_high"]["horizons"]["10d"]["avg_return_pct"] == 19.61
    assert low_high_5d["win_rate_pct"] == 100.0
    assert low_high_5d["avg_iv_change_vol"] == 5.0
    assert res["high_high"]["horizons"]["5d"]["samples"] == 0
    assert res["high_high"]["horizons"]["5d"]["avg_return_pct"] is None


def test_dtcc_multi_tenor_curve_and_inversion():
    ent = CdsEntityConfig(
        symbol="ORCL",
        name="Oracle Corporation",
        category="big_tech",
        subsector="Hyperscaler",
        red_code="6EC42L",
        standard_coupon_bps=100,
        default_regime="above_coupon",
        match_patterns=["oracle corporation"],
    )
    from unittest.mock import Mock
    treasury = Mock()
    treasury.get_rate.return_value = None
    provider = DtccCdsProvider(entities=[ent], cache_dir=None, treasury_provider=treasury, fallback_rf_rate=0.042)
    td = datetime.date(2026, 6, 15)
    rows = [
        {
            "Action type": "NEWT",
            "Event type": "TRAD",
            "UPI FISN": "CDS Corp SN Sr Oracle",
            "Notional currency-Leg 1": "USD",
            "Underlying Asset Name": "Oracle Corporation",
            "Expiration Date": "2027-06-20",  # ~1Y
            "Notional amount-Leg 1": "5000000",
            "Fixed rate-Leg 1": "0.01",
            "Spread-Leg 1": "0.0220",  # 220 bps (inverted above 5Y!)
            "Package indicator": "FALSE",
        },
        {
            "Action type": "NEWT",
            "Event type": "TRAD",
            "UPI FISN": "CDS Corp SN Sr Oracle",
            "Notional currency-Leg 1": "USD",
            "Underlying Asset Name": "Oracle Corporation",
            "Expiration Date": "2031-06-20",  # ~5Y
            "Notional amount-Leg 1": "5000000",
            "Fixed rate-Leg 1": "0.01",
            "Spread-Leg 1": "0.0180",  # 180 bps
            "Package indicator": "FALSE",
        },
        {
            "Action type": "NEWT",
            "Event type": "TRAD",
            "UPI FISN": "CDS Corp SN Sr Oracle",
            "Notional currency-Leg 1": "USD",
            "Underlying Asset Name": "Oracle Corporation",
            "Expiration Date": "2036-06-20",  # ~10Y
            "Notional amount-Leg 1": "5000000",
            "Fixed rate-Leg 1": "0.01",
            "Spread-Leg 1": "0.0210",  # 210 bps
            "Package indicator": "FALSE",
        },
    ]
    raw = provider.parse_sec_rows(rows, td)
    assert len(raw) == 3
    obs_list = provider.resolve_daily_observations(raw)
    assert len(obs_list) == 1
    obs = obs_list[0]
    assert obs.par_spread_bps == 180.0
    assert obs.spread_1y_bps == 220.0
    assert obs.spread_10y_bps == 210.0
    assert obs.slope_1s5s_bps == -40.0  # 180 - 220 (inverted!)
    assert obs.slope_5s10s_bps == 30.0  # 210 - 180


def _seed_rich_history(db_session):
    """Seeds 25 trading days of NVDA, ORCL, SPY Options + ORCL, CDX_IG CDS in isolated memory DB."""
    start = datetime.date(2026, 4, 1)
    opt_records = []
    cds_records = []
    for i in range(25):
        d = add_us_business_days(start, i).isoformat()
        for sym, base_px, base_iv, base_sk in [
            ("NVDA", 150.0, 0.45, 5.0),
            ("ORCL", 140.0, 0.34, 4.5),
            ("SPY", 560.0, 0.16, 4.2),
        ]:
            px = base_px + (i * 0.8 if i % 2 == 0 else -i * 0.3)
            iv = base_iv + (0.04 if i == 24 else 0.002 * (i % 5))
            sk_score = 88.0 if (sym == "ORCL" and i == 24) else (50.0 + (i % 10))
            ivr = 25.0 if (sym == "ORCL" and i == 24) else (45.0 + (i % 10))
            opt_records.append(
                TickerSkewRecord(
                    symbol=sym,
                    valuation_date=d,
                    underlying_price=round(px, 2),
                    underlying_price_source="nbbo_mid",
                    expiration="2026-06-19",
                    dte=30,
                    risk_free_rate=0.04,
                    rate_source="US_TREASURY_1M",
                    put_25d_iv=round(iv + base_sk / 200.0, 4),
                    put_25d_delta=-0.25,
                    call_25d_iv=round(iv - base_sk / 200.0, 4),
                    call_25d_delta=0.25,
                    atm_iv=round(iv, 4),
                    iv_90d=round(iv - 0.02, 4),
                    term_slope_30_90=2.0,
                    raw_put_skew=round(base_sk / 100.0, 4),
                    raw_put_skew_vol_points=base_sk,
                    skew_score=sk_score,
                    classification="high" if sk_score >= 80 else "balanced",
                    iv_rank=ivr,
                    iv_classification="low" if ivr < 30 else "neutral",
                    put_volume=4000,
                    call_volume=2500,
                    put_call_volume_ratio=1.6,
                    status="valid",
                    provider="ThetaData",
                )
            )
        cds_records.append(
            CdsDailyObservation(
                symbol="ORCL",
                entity_name="Oracle Corporation",
                category="big_tech",
                trade_date=d,
                par_spread_bps=120.0 + i * 2.5,
                spread_1y_bps=135.0 + i * 2.5 if i == 24 else None,
                slope_1s5s_bps=-15.0 if i == 24 else None,
                trade_count=6,
                pricing_method="direct_spread",
                status="valid",
            )
        )
        cds_records.append(
            CdsDailyObservation(
                symbol="CDX_IG",
                entity_name="CDX.NA.IG 5Y Index",
                category="benchmark",
                trade_date=d,
                par_spread_bps=55.0 + (i % 3),
                trade_count=20,
                pricing_method="direct_spread",
                data_source="DTCC_CFTC_SDR",
                status="valid",
            )
        )
    upsert_records(db_session, opt_records)
    upsert_cds_observations(db_session, cds_records)


def test_advanced_analytics_endpoints(api_client, db_session, monkeypatch):
    # The ORCL raw IV rises from .346 to .380, crossing the high threshold.
    monkeypatch.setattr(settings, "MIN_HISTORY_FOR_ROLLING_52W", 60)
    monkeypatch.setattr(settings, "iv_ranges", {**settings.iv_ranges, "ORCL": {"low": .25, "high": .45}})
    _seed_rich_history(db_session)

    # 1. Enriched dashboard response (VRP, Butterfly, Movers, Regime Shift, CDS linkage)
    dash_res = api_client.get("/api/dashboard")
    assert dash_res.status_code == 200
    dash = dash_res.json()
    orcl = next(item for item in dash["items"] if item["symbol"] == "ORCL")
    assert orcl["hv20"] is not None
    assert orcl["vrp_vol_points"] is not None
    assert orcl["butterfly_25d_vol_points"] is not None
    assert orcl["normalized_skew"] is not None
    assert orcl["implied_move_pct"] is not None
    assert orcl["regime_shifted"] is True
    assert (orcl["iv_rank"], orcl["iv_rank_chg_1d"]) == (65, 17)
    assert orcl["cds_symbol"] == "ORCL"
    assert orcl["cds_5y_bps"] is not None

    # 2. Cross-Asset Divergence API
    ca_res = api_client.get("/api/analytics/cross-asset?symbol=ORCL")
    assert ca_res.status_code == 200
    ca = ca_res.json()
    assert ca["focus_pair"]["option_symbol"] == "ORCL"
    assert ca["focus_pair"]["iv_rank"] == ca["series"][-1]["iv_rank"] == 65
    assert len(ca["series"]) >= 20

    # 3. Matrix Trajectories API
    tr_res = api_client.get("/api/analytics/trajectories?days=10")
    assert tr_res.status_code == 200
    assert "ORCL" in tr_res.json()["trajectories"]

    # 4. Sector & Fear Breadth API
    br_res = api_client.get("/api/analytics/breadth")
    assert br_res.status_code == 200
    br = br_res.json()
    assert len(br["sectors"]) >= 1
    assert len(br["breadth_series"]) >= 20

    # 5. Peer Comparison API
    cmp_res = api_client.get("/api/analytics/compare?symbols=NVDA,ORCL,SPY")
    assert cmp_res.status_code == 200
    assert len(cmp_res.json()["latest"]) == 3

    # 6. 3x3 Regime Backtest API
    bt_res = api_client.get("/api/analytics/backtest?symbol=ALL&horizons=5,10")
    assert bt_res.status_code == 200
    assert len(bt_res.json()["regimes"]) == 9

    # 7. Data Health API
    dh_res = api_client.get("/api/analytics/data-health")
    assert dh_res.status_code == 200
    assert dh_res.json()["options"]["total_rows"] >= 75

    # 8. CDS Dashboard Basis & Curve Inversion
    cds_res = api_client.get("/api/cds/dashboard?lookback_days=90")
    assert cds_res.status_code == 200
    cds_data = cds_res.json()
    orcl_cds = next(e for e in cds_data["entities"] if e["symbol"] == "ORCL")
    assert orcl_cds["spread_vs_ig_bps"] is not None
    assert orcl_cds["is_curve_inverted"] is True
    assert orcl_cds["options_symbol"] == "ORCL"
    assert orcl_cds["options_iv_rank"] == 65
    assert len(cds_data["basis_series"]) >= 20

    # 9. Event Annotations CRUD
    post_ann = api_client.post(
        "/api/annotations",
        json={"event_date": "2026-04-15", "scope": "ORCL", "label": "AI CapEx Bond", "category": "debt"},
    )
    assert post_ann.status_code == 200
    ann_id = post_ann.json()["id"]
    list_ann = api_client.get("/api/annotations?scope=ORCL")
    assert list_ann.status_code == 200
    assert any(a["id"] == ann_id for a in list_ann.json()["items"])
    del_ann = api_client.delete(f"/api/annotations/{ann_id}")
    assert del_ann.status_code == 200

    # 10. Daily EOD Brief
    brief_res = api_client.get("/api/notifications/brief")
    assert brief_res.status_code == 200
    assert "THETADATA FREE EOD" in brief_res.json()["summary_text"]

    # 11. On-Demand Custom Ticker Analysis (Demo Mock mode — never touches disk/DB)
    adhoc_res = api_client.post(
        "/api/ticker/analyze",
        json={"symbol": "NVDA", "force_mock": True, "add_to_universe": False},
    )
    assert adhoc_res.status_code == 200
    assert adhoc_res.json()["record"]["symbol"] == "NVDA"
    assert adhoc_res.json()["record"]["butterfly_25d_vol_points"] is not None
    assert len(adhoc_res.json()["record"]["smile_points"]) >= 3


def test_runtime_config_update_isolated(api_client, tmp_path, monkeypatch):
    from app.api import config as config_api
    from app.config import settings

    # Redirect CONFIG_DIR to tmp_path so tests never mutate repo config/thresholds.json
    monkeypatch.setattr(config_api, "CONFIG_DIR", tmp_path)
    orig_high = settings.ALERT_SKEW_HIGH
    orig_fmt = settings.NOTIFICATION_WEBHOOK_FORMAT
    try:
        res = api_client.put(
            "/api/config/runtime",
            json={
                "alert_skew_high": 88,
                "notification_webhook_format": "feishu",
                "notification_desktop_enabled": False,
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["updated"] is True
        assert body["config"]["alerts"]["skew_high"] == 88.0
        assert body["config"]["notifications"]["webhook_format"] == "feishu"
        saved = json.loads((tmp_path / "thresholds.local.json").read_text(encoding="utf-8"))
        assert saved["alerts"]["skew_high"] == 88.0
    finally:
        settings.ALERT_SKEW_HIGH = orig_high
        settings.NOTIFICATION_WEBHOOK_FORMAT = orig_fmt
