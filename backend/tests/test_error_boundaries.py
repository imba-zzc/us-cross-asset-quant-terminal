"""Malformed local inputs and offline service failure fixtures."""
from importlib import import_module
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock
from zipfile import ZipFile
from zoneinfo import ZoneInfoNotFoundError

import pytest

from app.analytics import market_calendar
from app.db.liquidity_repository import _row_to_point
from app.db.models import WatchlistGroupDB
from app.providers.positioning import parse_simplify_cta_xlsx
from app.scripts.maintain_db import _audit_warnings, _has_nbbo_mid_violation
from app.services.calendar_service import EarningsRefreshService
from app.services.workspace_service import list_watchlist_groups


def test_no_assumed_offset(monkeypatch, caplog):
    monkeypatch.setattr(market_calendar, "ZoneInfo", Mock(side_effect=ZoneInfoNotFoundError))
    assert market_calendar._eastern_zone() is None
    assert "eastern_zone_unavailable" in caplog.text


def test_corrupt_json_is_not_a_negative_audit_or_empty_watchlist(db_session):
    assert _has_nbbo_mid_violation("{") is None
    assert _audit_warnings("{") == ["unreadable_snapshot_warnings"]
    db_session.add(WatchlistGroupDB(group_id="fixture", name="fixture", symbols_json="{"))
    db_session.commit()
    group, = list_watchlist_groups(db_session)
    assert group["symbols"] is None and group["warnings"] == ["unreadable_watchlist"]
    point = _row_to_point(SimpleNamespace(meta_json="{", series_id="test", value=0,
                                          obs_date="2025-03-10", source="test"))
    assert point.value == 0 and point.meta == {"warnings": ["unreadable_liquidity_metadata"]}


@pytest.mark.parametrize("entry", ["xl/sharedStrings.xml", "xl/workbook.xml"])
def test_unreadable_workbook_does_not_guess_sheet(entry, caplog):
    data = BytesIO()
    with ZipFile(data, "w") as z:
        z.writestr(entry, "<")
    assert parse_simplify_cta_xlsx(data.getvalue()) is None
    assert "ParseError" in caplog.text


def test_earnings_failure_is_not_a_zero_count(db_session, monkeypatch, caplog):
    monkeypatch.setattr("app.services.calendar_service.sync_upcoming_earnings",
                        Mock(side_effect=RuntimeError("opaque data source detail")))
    service = EarningsRefreshService()
    result = service.refresh_manual(db_session, 3)
    assert result["days_scanned"] is result["synced_earnings_count"] is None
    assert "earnings_sync_failed" in result["warnings"]
    assert service.get_refresh_status()["status"] == "error"
    assert "opaque data source detail" not in caplog.text + str(result)


def test_invalid_dates_are_not_fresh_and_never_widen_history(monkeypatch, db_session):
    module = import_module("app.services.positioning_service")
    service = module.PositioningService()
    monkeypatch.setattr(module, "get_latest_cta_date", lambda *a: "invalid")
    monkeypatch.setattr(module, "get_latest_cftc_date", lambda *a, **k: "invalid")
    data = service.get_dashboard(db_session)
    assert data.metadata.is_cta_stale is data.metadata.is_cftc_stale is None
    assert {"invalid_cta_date", "invalid_cftc_date", "invalid_history_anchor"} <= set(data.metadata.warnings)
    assert not data.cta_default_history and not data.cftc_default_history
    rows = {"ES": [SimpleNamespace(obs_date="invalid", report_date="invalid")]}
    monkeypatch.setattr(module, "get_cta_series_map", lambda *a, **k: rows)
    monkeypatch.setattr(module, "get_cftc_series_map", lambda *a, **k: rows)
    for method in (service.get_cta_history, service.get_cftc_history):
        with pytest.raises(module.InvalidHistoryAnchor):
            method(db_session, "ES")


def test_missing_eod_chain_is_normalized_in_provider(monkeypatch):
    from app.providers.thetadata import NoEODData, ThetaDataMarketDataProvider

    provider = ThetaDataMarketDataProvider()
    monkeypatch.setattr(provider, "_execute_with_retry", Mock(side_effect=NoEODData))
    assert provider.get_option_chain_eod("TEST", "2025-05-01", "2025-04-01") == []
