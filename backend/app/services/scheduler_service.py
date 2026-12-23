from __future__ import annotations
import datetime
import logging
import threading
from typing import Any, Dict, Optional

from ..analytics.market_calendar import is_us_equity_trading_day, us_eastern_now
from ..config import settings
from ..providers.factory import get_market_data_provider

logger = logging.getLogger(__name__)


class AutoSyncScheduler:
    """
    Lightweight daemon scheduler that triggers daily EOD Options refresh and incremental
    14-day DTCC CDS sync after US market T+1 EOD dissemination (US Eastern Time).
    Controlled via AUTO_SYNC_ENABLED / AUTO_SYNC_HOUR_ET / AUTO_SYNC_MINUTE_ET.
    """

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_run_date: Optional[str] = None
        self._last_run_at: Optional[str] = None
        self._warnings: set[str] = set()
        self._lock = threading.Lock()

    def start(self) -> None:
        if not settings.AUTO_SYNC_ENABLED:
            logger.info("Daily Auto-Sync Scheduler is disabled (AUTO_SYNC_ENABLED=false).")
            return
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._loop, name="auto-sync-scheduler", daemon=True)
            self._thread.start()
            logger.info(
                "Daily Auto-Sync Scheduler started (target %02d:%02d ET on US trading days).",
                settings.AUTO_SYNC_HOUR_ET,
                settings.AUTO_SYNC_MINUTE_ET,
            )

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _loop(self) -> None:
        while not self._stop_event.wait(timeout=60.0):
            try:
                now_et = us_eastern_now()
                today_et = now_et.date()
                today_str = today_et.isoformat()

                if not is_us_equity_trading_day(today_et):
                    continue
                if self._last_run_date == today_str:
                    continue

                scheduled_today = now_et.replace(
                    hour=settings.AUTO_SYNC_HOUR_ET,
                    minute=settings.AUTO_SYNC_MINUTE_ET,
                    second=0,
                    microsecond=0,
                )
                if now_et < scheduled_today:
                    continue

                self._run_daily_jobs(today_str)
            except Exception as e:
                with self._lock:
                    self._warnings.add("scheduler_tick_failed")
                logger.warning("Auto-sync scheduler tick error: %s", type(e).__name__)

    def _run_daily_jobs(self, today_str: str) -> None:
        from .refresh_service import refresh_service
        from .cds_service import cds_service
        from .liquidity_service import liquidity_service
        from .positioning_service import positioning_service

        logger.info("Auto-Sync Scheduler triggering daily cross-asset EOD jobs for %s (ET)...", today_str)
        provider = get_market_data_provider(force_mock=False)
        if provider.is_configured() and settings.DATA_PROVIDER.lower() != "mock":
            refresh_service.trigger_refresh_async(valuation_date=None, force_mock=False)

        cds_service.trigger_refresh_async(lookback_days=settings.AUTO_SYNC_CDS_LOOKBACK_DAYS, force_recompute=False)
        liquidity_service.trigger_refresh_async(lookback_days=1825, force_refresh=True)
        positioning_service.trigger_refresh_async(years=settings.POSITIONING_HISTORY_YEARS, force_refresh=True)
        with self._lock:
            self._last_run_date = today_str
            self._last_run_at = datetime.datetime.now(datetime.timezone.utc).isoformat()

        # Dispatch post-sync Daily EOD Brief & evaluate custom alert rules once all three pillars settle
        if settings.NOTIFICATION_ON_AUTO_SYNC and (
            settings.NOTIFICATION_WEBHOOK_URL or settings.NOTIFICATION_DESKTOP_ENABLED
        ):
            def _wait_and_notify():
                import time
                from ..db.database import SessionLocal
                from .notification_service import dispatch_post_sync_notifications

                deadline = time.monotonic() + 20 * 60
                while time.monotonic() < deadline and not self._stop_event.is_set():
                    opt_st = refresh_service.get_status().get("status")
                    cds_st = cds_service.get_refresh_status().get("status")
                    liq_st = liquidity_service.get_refresh_status().get("status")
                    if opt_st != "running" and cds_st != "running" and liq_st != "running":
                        break
                    self._stop_event.wait(timeout=15.0)
                if self._stop_event.is_set():
                    return
                db = SessionLocal()
                try:
                    res = dispatch_post_sync_notifications(db, force=False)
                    logger.info("Post-sync notifications dispatched: %s", res.get("deliveries"))
                except Exception as exc:
                    with self._lock:
                        self._warnings.add("notification_failed")
                    logger.warning("Post-sync notification error: %s", type(exc).__name__)
                finally:
                    db.close()

            threading.Thread(target=_wait_and_notify, name="auto-sync-notifier", daemon=True).start()

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "warnings": sorted(self._warnings),
                "enabled": settings.AUTO_SYNC_ENABLED,
                "on_open": settings.AUTO_SYNC_ON_OPEN,
                "schedule_et": f"{settings.AUTO_SYNC_HOUR_ET:02d}:{settings.AUTO_SYNC_MINUTE_ET:02d} ET",
                "last_run_date": self._last_run_date,
                "last_run_at": self._last_run_at,
            }


scheduler_service = AutoSyncScheduler()
