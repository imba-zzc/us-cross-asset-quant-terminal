from __future__ import annotations
import datetime
import logging
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from ..analytics.liquidity_metrics import (
    INDICATOR_SPEC_MAP,
    build_indicator_card,
    build_liquidity_dashboard,
    compute_derived_series_map,
)
from ..analytics.market_calendar import us_eastern_today
from ..config import settings
from ..db.database import SessionLocal
from ..db.liquidity_repository import (
    get_liquidity_latest_updated_at,
    get_liquidity_series_map,
    upsert_liquidity_points,
)
from ..models.liquidity import (
    LiquidityDashboardResponse,
    LiquidityIndicatorHistoryResponse,
    LiquiditySparkPoint,
)
from ..providers.macro_liquidity import MacroLiquidityProvider

logger = logging.getLogger(__name__)


def build_liquidity_provider() -> MacroLiquidityProvider:
    return MacroLiquidityProvider(
        cache_dir=Path(settings.LIQUIDITY_CACHE_DIR),
        cache_ttl_hours=settings.LIQUIDITY_CACHE_TTL_HOURS,
        timeout_seconds=settings.LIQUIDITY_HTTP_TIMEOUT_SECONDS,
    )


class LiquidityRefreshProgress:
    def __init__(self) -> None:
        self.status: str = "idle"  # idle | running | completed | error
        self.completed_sources: int = 0
        self.total_sources: int = 0
        self.observations_saved: int = 0
        self.warnings: List[str] = []
        self.status_message: str = "Idle"
        self.status_message_en: str = "Idle"
        self.started_at: Optional[str] = None
        self.finished_at: Optional[str] = None
        self.error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "completed_sources": self.completed_sources,
            "total_sources": self.total_sources,
            "observations_saved": self.observations_saved,
            "warnings": list(self.warnings),
            "status_message": self.status_message,
            "status_message_en": self.status_message_en,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error": self.error,
        }


class LiquidityService:
    def __init__(self) -> None:
        self.progress = LiquidityRefreshProgress()
        self._lock = threading.Lock()

    def get_refresh_status(self) -> Dict[str, Any]:
        with self._lock:
            return self.progress.to_dict()

    def sync_now(
        self,
        db: Session,
        lookback_days: int = 1825,
        force_refresh: bool = False,
        provider: Optional[MacroLiquidityProvider] = None,
    ) -> Dict[str, Any]:
        """Synchronously fetches all real public macro liquidity feeds and upserts to SQLite."""
        prov = provider or build_liquidity_provider()

        def _on_progress(done: int, total: int, msg: str) -> None:
            with self._lock:
                self.progress.completed_sources = done
                self.progress.total_sources = total
                self.progress.status_message = msg
                self.progress.status_message_en = msg

        points, warnings_map = prov.fetch_all_raw_series(
            lookback_days=lookback_days,
            force_refresh=force_refresh,
            progress_cb=_on_progress,
        )
        saved = upsert_liquidity_points(db, points)
        warning_list = [f"{k}: {v}" for k, v in warnings_map.items()]
        return {
            "observations_saved": saved,
            "warnings": warning_list,
        }

    def trigger_refresh_async(
        self,
        lookback_days: int = 1825,
        force_refresh: bool = True,
    ) -> bool:
        clamped_days = max(365, min(int(lookback_days), 3650))
        with self._lock:
            if self.progress.status == "running":
                return False
            self.progress.status = "running"
            self.progress.started_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
            self.progress.finished_at = None
            self.progress.error = None
            self.progress.completed_sources = 0
            self.progress.total_sources = 0
            self.progress.observations_saved = 0
            self.progress.warnings = []
            self.progress.status_message = "正在从 FRED、纽约联储、OFR、美联储与 ICE/Yahoo 同步真实流动性数据..."
            self.progress.status_message_en = "Syncing live official liquidity feeds from FRED, NY Fed, OFR, Fed Board, and ICE/Yahoo..."

        t = threading.Thread(
            target=self._run_refresh_job,
            args=(clamped_days, force_refresh),
            daemon=True,
            name="liquidity-sync-worker",
        )
        t.start()
        return True

    def _run_refresh_job(self, lookback_days: int, force_refresh: bool) -> None:
        db = SessionLocal()
        try:
            result = self.sync_now(db, lookback_days=lookback_days, force_refresh=force_refresh)
            saved = int(result["observations_saved"])
            warn_list = list(result["warnings"])
            with self._lock:
                self.progress.observations_saved = saved
                self.progress.warnings = warn_list
                self.progress.finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
                if saved == 0 and warn_list:
                    self.progress.status = "error"
                    self.progress.error = "; ".join(warn_list[:3])
                    self.progress.status_message = "同步失败：未能拉取到有效真实数据，请检查网络连接。"
                    self.progress.status_message_en = "Sync failed: unable to retrieve valid official data. Please check network connectivity."
                else:
                    self.progress.status = "completed"
                    warn_suffix = f"（{len(warn_list)} 个数据源降级/警告）" if warn_list else ""
                    warn_suffix_en = f" ({len(warn_list)} source warning(s))" if warn_list else ""
                    self.progress.status_message = f"真实宏观流动性数据同步完成，共写入 {saved:,} 条观测记录{warn_suffix}。"
                    self.progress.status_message_en = f"Live macro liquidity sync completed: {saved:,} observations saved{warn_suffix_en}."
        except Exception as e:
            logger.warning("liquidity_sync_failed: %s", type(e).__name__)
            with self._lock:
                self.progress.status = "error"
                self.progress.warnings.append("liquidity_sync_failed")
                self.progress.error = type(e).__name__
                self.progress.status_message = f"同步异常：{type(e).__name__}"
                self.progress.status_message_en = f"Sync error: {type(e).__name__}"
                self.progress.finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        finally:
            db.close()

    def get_dashboard(
        self,
        db: Session,
        lookback_days: int = 365,
    ) -> LiquidityDashboardResponse:
        # Always pull at least 460 calendar days of raw data so 1Y rolling percentiles & 3M deltas stay exact
        query_days = max(int(lookback_days) + 120, 480) if lookback_days > 0 else 0
        start_date: Optional[str] = None
        if query_days > 0:
            start_date = (us_eastern_today() - datetime.timedelta(days=query_days)).isoformat()

        raw_map = get_liquidity_series_map(db, start_date=start_date, end_date=us_eastern_today().isoformat())
        last_synced_at = get_liquidity_latest_updated_at(db)

        return build_liquidity_dashboard(
            raw_map=raw_map,
            lookback_days=lookback_days,
            thresholds_override=settings.liquidity_thresholds,
            last_synced_at=last_synced_at,
            today=us_eastern_today(),
            stale_daily=settings.LIQUIDITY_STALE_DAILY_DAYS,
            stale_weekly=settings.LIQUIDITY_STALE_WEEKLY_DAYS,
            stale_monthly=settings.LIQUIDITY_STALE_MONTHLY_DAYS,
        )

    def get_indicator_history(
        self,
        db: Session,
        indicator_id: str,
        lookback_days: int = 730,
    ) -> Optional[LiquidityIndicatorHistoryResponse]:
        spec = INDICATOR_SPEC_MAP.get(indicator_id)
        if spec is None:
            return None

        query_days = max(int(lookback_days) + 120, 480) if lookback_days > 0 else 0
        start_date: Optional[str] = None
        if query_days > 0:
            start_date = (us_eastern_today() - datetime.timedelta(days=query_days)).isoformat()

        raw_map = get_liquidity_series_map(db, start_date=start_date, end_date=us_eastern_today().isoformat())
        derived_map = compute_derived_series_map(raw_map)
        all_pts = derived_map.get(indicator_id, [])

        card = build_indicator_card(
            spec=spec,
            all_points=all_pts,
            derived_map=derived_map,
            lookback_days=lookback_days,
            thresholds_override=settings.liquidity_thresholds,
            today=us_eastern_today(),
            stale_daily=settings.LIQUIDITY_STALE_DAILY_DAYS,
            stale_weekly=settings.LIQUIDITY_STALE_WEEKLY_DAYS,
            stale_monthly=settings.LIQUIDITY_STALE_MONTHLY_DAYS,
        )

        valid_pts = [p for p in all_pts if p.value is not None]
        if lookback_days > 0 and valid_pts:
            try:
                cutoff = (datetime.date.fromisoformat(valid_pts[-1].obs_date) - datetime.timedelta(days=lookback_days)).isoformat()
                sliced = [p for p in valid_pts if p.obs_date >= cutoff]
                if sliced:
                    valid_pts = sliced
            except ValueError:
                pass

        history = [
            LiquiditySparkPoint(
                date=p.obs_date,
                value=float(p.value),
                meta=dict(p.meta) if p.meta else None,
            )
            for p in valid_pts
            if p.value is not None
        ]

        return LiquidityIndicatorHistoryResponse(
            indicator=card,
            history=history,
            lookback_days=lookback_days,
        )


liquidity_service = LiquidityService()
