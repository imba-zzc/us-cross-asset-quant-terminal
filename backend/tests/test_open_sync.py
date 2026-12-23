"""Opening the UI must never require a real account or network in tests."""
import datetime as dt
from contextlib import nullcontext
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest

from app.analytics.market_calendar import US_EASTERN
from app.config import settings
from app.db.models import (
    CalendarEventDB, CdsSpreadRecordDB, CtaPositioningRecordDB, IndexValuationSeriesDB, MacroLiquidityRecordDB,
    OptionSkewRecordDB as Option,
)
from app.db.repository import upsert_records
from app.models.dashboard import TickerSkewRecord
from app.models.market_data import ProviderMetadata
from app.providers.mock import MockMarketDataProvider
from app.providers.thetadata import ThetaDataMarketDataProvider
from app.services import calendar_service, open_sync
from app.services.refresh_service import RefreshService


# Friday following Thanksgiving. The last published session may be Wednesday.
NOW = dt.datetime(2026, 11, 27, 8, 0, tzinfo=US_EASTERN)
DAY = "2026-11-25"


@pytest.fixture
def jobs(monkeypatch):
    monkeypatch.setattr(settings, "AUTO_SYNC_ON_OPEN", True)
    monkeypatch.setattr(settings, "tickers", ["SPY", "QQQ"])
    monkeypatch.setattr(open_sync, "us_eastern_now", lambda: NOW)
    monkeypatch.setattr(open_sync, "get_market_data_provider", lambda: SimpleNamespace(is_configured=lambda: True))
    result = {}
    for name in ("options", "cds", "liquidity", "positioning", "valuation", "earnings"):
        service = Mock()
        progress = {"status": "idle"}
        service.get_status.return_value = service.get_refresh_status.return_value = progress
        service.trigger_refresh_async.return_value = True
        monkeypatch.setattr(open_sync, ("refresh" if name == "options" else name) + "_service", service)
        result[name] = service
    return result


def test_open_empty_terminal_and_rejoin_running_jobs(api_client, jobs):
    assert api_client.get("/api/dashboard").status_code == 200
    assert api_client.get("/api/health").json()["auto_sync"]["on_open"]
    assert not any(job.trigger_refresh_async.called for job in jobs.values())
    result = api_client.post("/api/refresh/on-open").json()
    assert set(result) == set(jobs)
    assert all(item["status"] == "started" for item in result.values())
    jobs["options"].trigger_refresh_async.assert_called_once_with(only_missing=True)
    jobs["cds"].trigger_refresh_async.assert_called_once_with(
        lookback_days=settings.CDS_DEFAULT_LOOKBACK_DAYS, force_recompute=False)
    assert not jobs["valuation"].trigger_refresh_async.call_args.kwargs["force_prices"]
    for job in jobs.values():
        job.get_status.return_value.update(status="running")
    second = api_client.post("/api/refresh/on-open").json()
    assert all(item["status"] == "already_running" and item["progress"]["status"] == "running"
               for item in second.values())
    assert all(job.trigger_refresh_async.call_count == 1 for job in jobs.values())


def test_open_fresh_data_and_expired_cache(db_session, jobs, monkeypatch):
    now_utc = NOW.astimezone(dt.timezone.utc).replace(tzinfo=None)
    db_session.add_all([
        Option(symbol="SPY", valuation_date=DAY),
        Option(symbol="QQQ", valuation_date=DAY, status="delta_too_far"),
        CdsSpreadRecordDB(symbol="A", entity_name="A", category="test", trade_date=DAY),
        CtaPositioningRecordDB(symbol="ES", asset_class="equities", obs_date=DAY, updated_at=now_utc),
        MacroLiquidityRecordDB(series_id="test", obs_date=DAY, updated_at=now_utc),
        IndexValuationSeriesDB(index_id="NDX", basis="all", obs_date=DAY, updated_at=now_utc),
        CalendarEventDB(event_type="earnings", event_date=DAY, symbol="SPY", title="Earnings",
                        source="nasdaq_public_calendar", updated_at=now_utc),
    ])
    db_session.commit()
    result = open_sync.sync_on_open(db_session)
    assert {name: item["status"] for name, item in result.items()} == dict.fromkeys(jobs, "fresh")
    assert not any(job.trigger_refresh_async.called for job in jobs.values())
    monkeypatch.setattr(open_sync, "us_eastern_now", lambda: NOW + dt.timedelta(hours=13))
    result = open_sync.sync_on_open(db_session)
    assert {name for name, info in result.items() if info["status"] == "started"} == {
        "liquidity", "positioning", "valuation"}


def test_off_switch_demo_unconfigured_and_failing_module(db_session, jobs, monkeypatch):
    monkeypatch.setattr(settings, "AUTO_SYNC_ON_OPEN", False)
    assert all(job["status"] == "disabled" for job in open_sync.sync_on_open(db_session).values())
    monkeypatch.setattr(settings, "AUTO_SYNC_ON_OPEN", True)
    monkeypatch.setattr(settings, "DATA_PROVIDER", "mock")
    assert all(job["status"] == "disabled" for job in open_sync.sync_on_open(db_session).values())
    assert not any(job.trigger_refresh_async.called for job in jobs.values())
    monkeypatch.setattr(settings, "DATA_PROVIDER", "thetadata")
    monkeypatch.setattr(open_sync, "get_market_data_provider", lambda: SimpleNamespace(is_configured=lambda: False))
    jobs["cds"].trigger_refresh_async.side_effect = RuntimeError("private provider details")
    jobs["liquidity"].get_refresh_status.return_value.update(
        status="error", finished_at=(NOW - dt.timedelta(minutes=1)).isoformat())
    result = open_sync.sync_on_open(db_session)
    assert result["options"]["status"] == "unconfigured"
    assert result["cds"] == {"status": "error", "warnings": ["open_sync_failed"]}
    assert result["liquidity"]["status"] == "cooldown"
    assert result["positioning"]["status"] == result["valuation"]["status"] == "started"
    jobs["liquidity"].trigger_refresh_async.assert_not_called()
    jobs["options"].trigger_refresh_async.assert_not_called()


def test_missing_only_rechecks_published_date_and_excludes_demo(db_session, jobs, monkeypatch):
    provider = Mock()
    provider.get_provider_metadata.return_value.name = "OfflineFixture"
    provider.get_confirmed_latest_date.return_value = DAY
    db_session.add_all([
        Option(symbol="SPY", valuation_date=DAY),
        Option(symbol="QQQ", valuation_date=DAY, provider="MockProvider"),
    ])
    db_session.commit()
    service = RefreshService()
    run = Mock()
    monkeypatch.setattr(service, "run_refresh_sync", run)
    service._refresh_missing(db_session, provider)
    assert run.call_args.kwargs["target_symbols"] == ["QQQ"]
    assert run.call_args.kwargs["valuation_date"] == DAY
    run.reset_mock()
    db_session.query(Option).filter_by(symbol="QQQ").update({"provider": "OfflineFixture"})
    db_session.commit()
    service._refresh_missing(db_session, provider)
    assert service.get_status()["status"] == "completed"
    assert service.get_status()["total_count"] == 0
    provider.get_confirmed_latest_date.return_value = "2026-11-24"
    service._refresh_missing(db_session, provider)
    run.assert_not_called()


def test_error_during_discovery_never_starts_universe_or_overwrites_cache(db_session, jobs, monkeypatch):
    provider = ThetaDataMarketDataProvider()
    monkeypatch.setattr(provider, "is_configured", lambda: True)
    monkeypatch.setattr(provider, "_execute_with_retry", Mock(side_effect=ConnectionError("offline")))
    worker = import_module("app.services.refresh_service")
    monkeypatch.setattr(worker, "get_market_data_provider", lambda **kw: provider)
    monkeypatch.setattr(worker, "SessionLocal", lambda: db_session)
    db_session.add(Option(symbol="SPY", valuation_date=DAY))
    db_session.commit()
    service = RefreshService()
    service._run_refresh(only_missing=True)
    assert service.get_status()["status"] == "error"
    assert "Cached data retained" in service.get_status()["error"]
    assert db_session.query(Option).one().valuation_date == DAY
    provider._execute_with_retry.assert_called_once()


def test_open_partial_snapshot_fills_gap_then_skips_next_open(db_session, jobs):
    class OfflineFixture(MockMarketDataProvider):
        def get_provider_metadata(self):
            return ProviderMetadata(name="OfflineFixture")

        def get_confirmed_latest_date(self):
            return DAY

    db_session.add(Option(symbol="SPY", valuation_date=DAY, status="invalid_quote"))
    db_session.commit()
    worker = RefreshService()
    assert open_sync._plan(db_session, "options", NOW) == {"only_missing": True}
    worker._refresh_missing(db_session, OfflineFixture())
    assert worker.get_status()["status"] == "completed"
    assert worker.get_status()["total_count"] == 1
    assert db_session.query(Option).filter_by(symbol="QQQ").one().status == "valid"
    assert db_session.query(Option).filter_by(symbol="SPY").one().status == "invalid_quote"
    assert open_sync._plan(db_session, "options", NOW) is None


def test_delayed_publication_and_retry_write_guard(db_session, monkeypatch):
    provider = ThetaDataMarketDataProvider()
    monkeypatch.setattr(provider, "is_configured", lambda: True)
    monkeypatch.setattr("app.providers.thetadata.us_eastern_today", lambda: NOW.date())
    monkeypatch.setattr(provider, "_execute_with_retry", lambda *args: pd.DataFrame(
        {"date": [DAY, NOW.date().isoformat()]}))
    assert provider.get_confirmed_latest_date() == DAY
    db_session.add_all([
        Option(symbol="SPY", valuation_date=DAY, status="valid"),
        Option(symbol="QQQ", valuation_date=DAY, status="no_option_data", underlying_price=100),
    ])
    db_session.commit()
    upsert_records(db_session, [
        TickerSkewRecord(symbol=s, valuation_date=DAY, status="missing_underlying", provider="OfflineFixture")
        for s in ["SPY", "QQQ"]
    ], only_missing=True)
    assert db_session.query(Option).filter_by(symbol="SPY").one().status == "valid"
    assert db_session.query(Option).filter_by(symbol="QQQ").one().underlying_price == 100


def test_earnings_preserve_manual_entries_and_serialize_requests(db_session, monkeypatch):
    db_session.add(CalendarEventDB(event_type="earnings", event_date=DAY, symbol="SPY", title="Manual",
                                   source="user_manual"))
    db_session.commit()
    monkeypatch.setattr(calendar_service, "us_eastern_today", lambda: dt.date.fromisoformat(DAY))
    monkeypatch.setattr(settings, "tickers", ["SPY", "QQQ"])
    service = calendar_service.EarningsRefreshService()

    def get(url):
        assert service.trigger_refresh_async() is False
        rows = [{"symbol": "SPY"}, {"symbol": "QQQ"}] if url.endswith(DAY) else []
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"data": {"rows": rows}})

    client = Mock(get=get)
    monkeypatch.setattr(calendar_service.httpx, "Client", lambda **kw: nullcontext(client))
    result = service.refresh_manual(db_session, 7)
    assert result["synced_earnings_count"] == 1
    assert service.get_refresh_status()["status"] == "completed"
    assert db_session.query(CalendarEventDB).filter_by(symbol="SPY").one().title == "Manual"
    assert db_session.query(CalendarEventDB).filter_by(symbol="QQQ").one().source == "nasdaq_public_calendar"
    client.get = Mock(side_effect=ConnectionError("offline"))
    service.refresh_manual(db_session, 7)
    assert service.get_refresh_status()["status"] == "error"
    assert db_session.query(CalendarEventDB).filter_by(event_type="earnings").count() == 2
