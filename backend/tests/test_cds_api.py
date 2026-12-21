import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.cds_repository import upsert_cds_observations
from app.db.database import Base, get_db
from app.main import app
from app.models.cds import CdsDailyObservation, CdsSampleTrade


@pytest.fixture()
def cds_client():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    sample_obs = [
        CdsDailyObservation(
            symbol="ORCL",
            entity_name="Oracle Corporation",
            category="big_tech",
            trade_date="2026-11-20",
            par_spread_bps=350.0,
            spread_min_bps=345.0,
            spread_max_bps=355.0,
            upfront_pct=9.8,
            standard_coupon_bps=100.0,
            implied_pd_5y_pct=25.3,
            tenor_label="5Y",
            maturity_date="2031-12-20",
            tenor_years=5.08,
            trade_count=12,
            direct_spread_count=3,
            upfront_implied_count=9,
            pricing_method="direct_and_isda_implied",
            risk_free_rate=0.041,
            rate_source="US_TREASURY_5Y",
            red_code="6EC42L",
            sample_trades=[
                CdsSampleTrade(
                    dissemination_id="6600001",
                    maturity_date="2031-12-20",
                    notional_display="5,000,000+",
                    coupon_bps=100.0,
                    derived_par_spread_bps=350.0,
                    method="direct_spread",
                )
            ],
        ),
        CdsDailyObservation(
            symbol="ORCL",
            entity_name="Oracle Corporation",
            category="big_tech",
            trade_date="2026-11-25",
            par_spread_bps=365.0,
            spread_min_bps=360.0,
            spread_max_bps=370.0,
            upfront_pct=10.4,
            standard_coupon_bps=100.0,
            implied_pd_5y_pct=26.2,
            tenor_label="5Y",
            maturity_date="2031-12-20",
            tenor_years=5.07,
            trade_count=15,
            direct_spread_count=4,
            upfront_implied_count=11,
            pricing_method="direct_and_isda_implied",
            risk_free_rate=0.041,
            rate_source="US_TREASURY_5Y",
            red_code="6EC42L",
        ),
        CdsDailyObservation(
            symbol="CRWV",
            entity_name="CoreWeave, Inc.",
            category="neocloud",
            trade_date="2026-11-25",
            par_spread_bps=1380.0,
            spread_min_bps=1320.0,
            spread_max_bps=1420.0,
            upfront_pct=24.1,
            standard_coupon_bps=500.0,
            implied_pd_5y_pct=68.3,
            tenor_label="5Y",
            maturity_date="2031-12-20",
            tenor_years=5.07,
            trade_count=8,
            direct_spread_count=0,
            upfront_implied_count=8,
            pricing_method="isda_upfront_implied",
            risk_free_rate=0.041,
            rate_source="US_TREASURY_5Y",
            red_code="239FAV",
        ),
    ]
    upsert_cds_observations(db, sample_obs)
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_cds_dashboard_endpoint(cds_client):
    res = cds_client.get("/api/cds/dashboard?lookback_days=90")
    assert res.status_code == 200
    data = res.json()

    assert data["as_of_date"] == "2026-11-25"
    assert data["summary"]["big_tech_median_bps"] == 365.0
    assert data["summary"]["neocloud_leader_symbol"] == "CRWV"
    assert data["summary"]["neocloud_leader_bps"] == 1380.0
    assert data["summary"]["total_trade_prints"] == 35

    entities = {e["symbol"]: e for e in data["entities"]}
    assert entities["ORCL"]["par_spread_bps"] == 365.0
    assert entities["ORCL"]["change_5d_bps"] == 15.0
    # N/A must NEVER be coerced to 0
    assert entities["NBIS"]["par_spread_bps"] is None
    assert entities["NBIS"]["status"] == "unavailable"

    assert len(data["series"]) == 2
    assert data["series"][-1]["date"] == "2026-11-25"
    assert data["series"][-1]["ORCL"] == 365.0
    assert data["series"][-1]["CRWV"] == 1380.0


def test_cds_entity_history_and_404(cds_client):
    res = cds_client.get("/api/cds/entity/ORCL/history")
    assert res.status_code == 200
    body = res.json()
    assert body["entity"]["symbol"] == "ORCL"
    assert len(body["history"]) == 2
    assert body["history"][0]["sample_trades"][0]["dissemination_id"] == "6600001"

    # Unavailable configured entity returns 200 with empty history + explanatory message
    nbis = cds_client.get("/api/cds/entity/NBIS/history")
    assert nbis.status_code == 200
    assert nbis.json()["history"] == []
    assert nbis.json()["entity"]["par_spread_bps"] is None

    # Unknown symbol returns 404
    missing = cds_client.get("/api/cds/entity/NOTREAL/history")
    assert missing.status_code == 404


def test_cds_refresh_status_endpoint(cds_client):
    res = cds_client.get("/api/cds/refresh/status")
    assert res.status_code == 200
    assert "status" in res.json()
