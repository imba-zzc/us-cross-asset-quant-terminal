"""Decide which background jobs are needed when a terminal window opens."""
from __future__ import annotations

import datetime as dt
import logging
import threading
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..analytics.market_calendar import previous_us_bond_business_day, previous_us_trading_day, us_eastern_now
from ..config import settings
from ..db.cds_repository import get_latest_cds_date
from ..db.liquidity_repository import get_liquidity_latest_updated_at
from ..db.models import CalendarEventDB
from ..db.positioning_repository import get_last_positioning_sync_time
from ..db.repository import pending_eod_symbols
from ..db.valuation_repository import get_valuation_latest_updated_at
from ..providers.factory import get_market_data_provider
from .calendar_service import earnings_service
from .cds_service import cds_service
from .liquidity_service import liquidity_service
from .positioning_service import positioning_service
from .refresh_service import refresh_service
from .valuation_service import valuation_service

logger = logging.getLogger(__name__)
_open_lock = threading.Lock()


def _recent(timestamp: str | None, now: dt.datetime, ttl: dt.timedelta) -> bool:
    if not timestamp:
        return False
    updated = dt.datetime.fromisoformat(timestamp)
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=dt.timezone.utc)
    return dt.timedelta() <= now.astimezone(dt.timezone.utc) - updated < ttl


def _plan(db: Session, name: str, now: dt.datetime) -> dict[str, Any] | None:
    """Only local reads here. None means the stored observations are current."""
    if name == "options":
        expected = previous_us_trading_day(now.date()).isoformat()
        if not pending_eod_symbols(db, expected, settings.tickers):
            return None
        return {"only_missing": True}
    if name == "cds":
        latest = get_latest_cds_date(db)
        if latest and latest >= previous_us_bond_business_day(now.date()).isoformat():
            return None
        gap = (now.date() - dt.date.fromisoformat(latest)).days if latest else settings.CDS_DEFAULT_LOOKBACK_DAYS
        days = max(settings.AUTO_SYNC_CDS_LOOKBACK_DAYS, min(gap, settings.CDS_DEFAULT_LOOKBACK_DAYS))
        return {"lookback_days": days, "force_recompute": False}
    if name == "liquidity":
        ttl = dt.timedelta(hours=settings.LIQUIDITY_CACHE_TTL_HOURS)
        if _recent(get_liquidity_latest_updated_at(db), now, ttl):
            return None
        return {"force_refresh": False}
    if name == "positioning":
        ttl = dt.timedelta(minutes=settings.POSITIONING_CTA_CACHE_TTL_MINUTES)
        if _recent(get_last_positioning_sync_time(db), now, ttl):
            return None
        return {"years": settings.POSITIONING_HISTORY_YEARS, "force_refresh": False}
    if name == "valuation":
        ttl = dt.timedelta(hours=settings.VALUATION_PRICE_CACHE_TTL_HOURS)
        if _recent(get_valuation_latest_updated_at(db), now, ttl):
            return None
        return {"years": settings.VALUATION_MAX_YEARS, "force_prices": False}
    if name == "earnings":
        latest = db.query(func.max(CalendarEventDB.updated_at)).filter_by(source="nasdaq_public_calendar").scalar()
        ttl = dt.timedelta(hours=settings.AUTO_SYNC_EARNINGS_TTL_HOURS)
        if latest and _recent(latest.isoformat(), now, ttl):
            return None
        return {}
    raise ValueError("Unknown market data job")


def sync_on_open(db: Session) -> dict[str, dict[str, Any]]:
    jobs = {
        "options": (refresh_service.get_status, refresh_service.trigger_refresh_async),
        "cds": (cds_service.get_refresh_status, cds_service.trigger_refresh_async),
        "liquidity": (liquidity_service.get_refresh_status, liquidity_service.trigger_refresh_async),
        "positioning": (positioning_service.get_refresh_status, positioning_service.trigger_refresh_async),
        "valuation": (valuation_service.get_refresh_status, valuation_service.trigger_refresh_async),
        "earnings": (earnings_service.get_refresh_status, earnings_service.trigger_refresh_async),
    }
    result = {}
    # A second tab may open while the first is deciding. Each worker also has
    # its own lock shared with the manual buttons and the optional scheduler.
    with _open_lock:
        now = us_eastern_now()
        cooldown = dt.timedelta(minutes=settings.AUTO_SYNC_RETRY_MINUTES)
        for name, (get_status, start) in jobs.items():
            try:
                progress = get_status()
                if progress["status"] == "running":
                    result[name] = {"status": "already_running", "progress": progress}
                elif not settings.AUTO_SYNC_ON_OPEN or settings.DATA_PROVIDER.lower() == "mock":
                    result[name] = {"status": "disabled"}
                elif name == "options" and not get_market_data_provider().is_configured():
                    result[name] = {"status": "unconfigured"}
                elif _recent(progress.get("finished_at"), now, cooldown):
                    result[name] = {"status": "cooldown", "progress": progress}
                elif (params := _plan(db, name, now)) is None:
                    result[name] = {"status": "fresh"}
                else:
                    started = start(**params)
                    result[name] = {"status": "started" if started else "already_running", "progress": get_status()}
            except Exception as exc:
                db.rollback()
                logger.warning("Could not start %s on open (%s)", name, type(exc).__name__)
                result[name] = {"status": "error", "warnings": ["open_sync_failed"]}
    return result
