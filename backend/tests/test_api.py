from app.config import settings
from app.db.repository import upsert_records
from app.models.dashboard import TickerSkewRecord


def test_api_health(api_client):
    res = api_client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert "provider_name" in data
    assert "auto_sync" in data


def test_api_config_no_key_leak_and_dynamic_fields(api_client):
    res = api_client.get("/api/config")
    assert res.status_code == 200
    data = res.json()
    assert "target_dte" in data
    assert "score_thresholds" in data
    assert "iv_rank_thresholds" in data
    assert "skew_score_method" in data
    assert "ticker_metadata" in data
    assert "alerts" in data
    assert "tickers" in data
    assert "THETADATA_API_KEY" not in str(data)
    assert "api_key" not in data


def test_api_dashboard_mock_isolated_and_exports(api_client, db_session):
    # Fetch dashboard forcing mock -> stays strictly in-memory without writing to SQLite
    res = api_client.get("/api/dashboard?force_mock=true")
    assert res.status_code == 200
    data = res.json()
    assert data["status_message"] == "DEMO_MODE"
    assert len(data["items"]) > 0
    assert data["provider"]["name"].startswith("MockProvider")

    # Isolated DB must still have 0 persisted dates (mock never pollutes DB)
    dates_res = api_client.get("/api/dates")
    assert dates_res.status_code == 200
    assert dates_res.json()["count"] == 0

    # Mock ticker detail works with force_mock=true
    first_sym = data["items"][0]["symbol"]
    t_res = api_client.get(f"/api/ticker/{first_sym}?force_mock=true")
    assert t_res.status_code == 200
    assert t_res.json()["symbol"] == first_sym

    # CSV export works
    csv_res = api_client.get("/api/dashboard/export?force_mock=true")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "symbol,sector,valuation_date" in csv_res.text


def test_api_real_db_history_includes_iv_rank_and_date_validation(api_client, db_session, monkeypatch):
    # (.45625 - .30) / .25 = 62.5%, (.47 - .30) / .25 = 68%.
    monkeypatch.setattr(settings, "iv_ranges", {"NVDA": {"low": .30, "high": .55}})
    monkeypatch.setattr(settings, "MIN_HISTORY_FOR_ROLLING_52W", 3)
    upsert_records(
        db_session,
        [
            TickerSkewRecord(
                symbol="NVDA",
                valuation_date="2026-11-24",
                underlying_price=180.0,
                atm_iv=0.45625,
                iv_rank=9.0,  # stale diagnostics
                iv_classification="high",
                raw_put_skew=0.05,
                raw_put_skew_vol_points=5.0,
                skew_score=72.0,
                classification="balanced",
                provider="ThetaData",
                status="valid",
            ),
            TickerSkewRecord(
                symbol="NVDA",
                valuation_date="2026-11-25",
                underlying_price=182.0,
                atm_iv=0.47,
                iv_rank=9.0,
                iv_classification="high",
                term_dte=90,
                term_expiration="2027-02-23",
                iv_90d=0.43,
                term_slope_30_90=4.0,
                raw_put_skew=0.06,
                raw_put_skew_vol_points=6.0,
                skew_score=81.0,
                classification="high",
                provider="ThetaData",
                status="valid",
            ),
        ],
    )

    # /api/dates returns persisted dates descending
    dates_res = api_client.get("/api/dates")
    assert dates_res.status_code == 200
    assert dates_res.json()["dates"] == ["2026-11-25", "2026-11-24"]

    # /api/ticker/NVDA/history includes iv_rank and term structure
    h_res = api_client.get("/api/ticker/NVDA/history")
    assert h_res.status_code == 200
    hist = h_res.json()["history"]
    assert len(hist) == 2
    assert hist[0]["iv_rank"] == 62.5
    assert hist[1]["iv_rank"] == 68.0
    assert hist[1]["iv_90d"] == 0.43
    assert hist[1]["term_slope_30_90"] == 4.0

    # Invalid valuation_date format returns 422 instead of 500
    bad_dash = api_client.get("/api/dashboard?valuation_date=not-a-date")
    assert bad_dash.status_code == 422
    bad_ticker = api_client.get("/api/ticker/NVDA?valuation_date=2026/11/25")
    assert bad_ticker.status_code == 422


def test_api_refresh_status(api_client):
    res = api_client.get("/api/refresh/status")
    assert res.status_code == 200
    data = res.json()
    assert "status" in data
    assert "completed_count" in data
