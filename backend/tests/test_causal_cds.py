from datetime import date
from dataclasses import replace
import pytest
from app.providers.dtcc_cds import DtccCdsProvider, _RawCdsTrade
from app.services.cds_service import load_cds_entity_configs
from app.db.cds_repository import (
    upsert_cds_observations,
    get_historical_direct_spread_anchors,
    get_cds_observations,
)

D = date.fromisoformat
U = _RawCdsTrade(
    "ORCL",
    D("2025-04-01"),
    D("2030-06-20"),
    5.22,
    0.01,
    1e6,
    "1M",
    1e4,
    0.01,
    None,
    None,
    "u",
    None,
    None,
    None,
    "test",
)
A = replace(U, trade_date=D("2025-03-21"), ufro_abs_ratio=None, direct_spread_dec=0.011, dissemination_id="a")
B = replace(A, trade_date=D("2025-04-02"), direct_spread_dec=0.008, dissemination_id="b")


@pytest.fixture
def provider():
    p = DtccCdsProvider(load_cds_entity_configs())
    p._get_risk_free_rate = lambda d: (0.04, "fixture")
    return p


def test_orcl_future_invariance_and_incremental(provider, db_session):
    solve = provider.resolve_daily_observations
    old = solve([A, U])[-1]
    assert old.par_spread_bps == pytest.approx(122.94, abs=0.01)
    assert solve([B, U, A])[1] == old
    assert solve([B, U, A]) == solve([A, B, U])
    upsert_cds_observations(db_session, solve([A, B]))
    inc = solve([U], get_historical_direct_spread_anchors(db_session))
    assert inc == [old]
    upsert_cds_observations(db_session, inc)
    assert get_cds_observations(db_session)[1] == old
    assert old.anchor_age_days == 11
    assert old.directions[0]["negative_bps"] == pytest.approx(79.04, abs=0.01)


@pytest.mark.parametrize("past", [[], [replace(A, trade_date=D("2024-12-01"))]])
def test_no_usable_anchor(provider, past):
    point = provider.resolve_daily_observations(past + [B, U])[-2]
    assert point.par_spread_bps is None
    assert point.status == "unavailable"
    assert point.directions[0]["positive_bps"] > point.directions[0]["negative_bps"]
    assert point.anchor_date == ("2024-12-01" if past else None)


def test_sparse_exact_alignment(db_session, monkeypatch):
    from app.config import settings
    from app.db.repository import upsert_records
    from app.models.dashboard import TickerSkewRecord
    from app.models.cds import CdsDailyObservation
    from app.services.analytics_service import get_cross_asset_divergence

    monkeypatch.setattr(settings, "tickers", ["ORCL"])
    days = [f"2025-04-{i:02}" for i in (1, 2, 3, 4, 7, 8, 9, 10, 11, 14, 15, 16, 17, 21)]
    upsert_records(
        db_session,
        [
            TickerSkewRecord(
                symbol="ORCL",
                valuation_date=d,
                atm_iv=0.2 + i * i / 1000 if i != 5 else None,
                put_25d_iv=0.5 - i * i / 1000 if i != 3 else None,
            )
            for i, d in enumerate(days)
        ],
    )
    upsert_cds_observations(
        db_session,
        [
            CdsDailyObservation(
                symbol="ORCL",
                entity_name="Oracle",
                category="big_tech",
                trade_date=d,
                par_spread_bps=100 + i * i,
                confidence="low" if i == 4 else "high",
            )
            for i, d in enumerate(days)
            if i != 2
        ],
    )
    r = get_cross_asset_divergence(db_session, focus_symbol="ORCL")
    p = r["focus_pair"]
    assert p["aligned_points"] == p["atm_aligned_points"] == 11
    assert p["corr_cds_put_iv"] == -1 and p["corr_cds_atm_iv"] == 1
    assert r["series"][2]["cds_filled"] and r["series"][2]["cds_bps"] is None


def test_late_backfill_replays_saved_tape(provider, db_session):
    from app.services.cds_service import CdsService

    service = CdsService()
    provider.fetch_raw_trades_for_date = lambda day, ref: [t for t in (A, U, B) if t.trade_date == day]
    for day in [U.trade_date, B.trade_date, A.trade_date]:
        service.run_refresh_sync(db_session, lookback_days=0, end_date=day, provider=provider)
    assert get_cds_observations(db_session) == provider.resolve_daily_observations([A, U, B])


def test_as_of_correlation_uses_full_iv_precision_and_no_future_prints(db_session, monkeypatch, api_client):
    from app.config import settings
    from app.db.repository import upsert_records
    from app.models.dashboard import TickerSkewRecord
    from app.models.cds import CdsDailyObservation
    from app.analytics.market_calendar import add_us_business_days

    monkeypatch.setattr(settings, "tickers", ["ORCL"])
    days = [add_us_business_days(D("2025-04-01"), i).isoformat() for i in range(12)]
    def save(d, i):
        upsert_records(db_session, [TickerSkewRecord(
            symbol="ORCL", valuation_date=d, atm_iv=0.25+i/1e6, put_25d_iv=0.31-i/1e6
        )])
        upsert_cds_observations(db_session, [CdsDailyObservation(
            symbol="ORCL", entity_name="Oracle", category="big_tech", trade_date=d,
            par_spread_bps=100+i, confidence="high"
        )])
    for i, d in enumerate(days[:10]):
        save(d, i)
    def read():
        return api_client.get("/api/analytics/cross-asset", params={"symbol": "ORCL", "as_of_date": days[10]}).json()
    before = read()
    assert before["focus_pair"]["corr_cds_atm_iv"] == 1
    assert before["focus_pair"]["corr_cds_put_iv"] == -1
    save(days[11], 200)
    assert read() == before


def test_failed_rate_keeps_only_independent_spreads(monkeypatch, caplog):
    provider = DtccCdsProvider(load_cds_entity_configs())

    def fail(*args, **kwargs):
        raise RuntimeError("opaque data source detail")

    monkeypatch.setattr(provider.treasury_provider, "get_rate", fail)
    assert provider._get_risk_free_rate("2025-04-01") == (None, "treasury_5y_failed")
    direct, implied = provider.resolve_daily_observations([A, U])
    assert direct.par_spread_bps == 110 and direct.upfront_pct is None
    assert direct.risk_free_rate is implied.risk_free_rate is implied.par_spread_bps is None
    assert implied.status == "unavailable" and "missing_cds_rate" in implied.warnings
    assert "opaque data source detail" not in caplog.text
