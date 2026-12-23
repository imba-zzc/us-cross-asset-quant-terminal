from __future__ import annotations
import datetime
import logging
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from ..analytics.index_valuation import (
    INDEX_ORDER,
    build_valuation_dashboard,
    compute_all_indices_from_bundle,
)
from ..analytics.market_calendar import us_eastern_today
from ..config import settings
from ..db.database import SessionLocal
from ..db.valuation_repository import (
    archive_bundle,
    get_index_constituent_snapshots,
    get_index_valuation_series_map,
    get_valuation_latest_updated_at,
    replace_index_constituent_snapshots,
    upsert_index_valuation_series,
)
from ..models.valuation import (
    ValuationConstituentsResponse,
    ValuationDashboardResponse,
)
from ..providers.index_valuation import IndexValuationProvider

logger = logging.getLogger(__name__)


def build_valuation_provider() -> IndexValuationProvider:
    return IndexValuationProvider(
        cache_dir=Path(settings.VALUATION_CACHE_DIR),
        sec_cache_ttl_hours=settings.VALUATION_SEC_CACHE_TTL_HOURS,
        price_cache_ttl_hours=settings.VALUATION_PRICE_CACHE_TTL_HOURS,
        holdings_cache_ttl_hours=settings.VALUATION_HOLDINGS_CACHE_TTL_HOURS,
        timeout_seconds=settings.VALUATION_HTTP_TIMEOUT_SECONDS,
        sec_user_agent=settings.VALUATION_SEC_USER_AGENT,
        sec_requests_per_second=settings.VALUATION_SEC_REQUESTS_PER_SECOND,
        max_workers=settings.VALUATION_FETCH_MAX_WORKERS,
    )


class ValuationRefreshProgress:
    def __init__(self) -> None:
        self.status: str = "idle"  # idle | running | completed | error
        self.phase: str = "idle"
        self.completed_items: int = 0
        self.total_items: int = 0
        self.series_points_saved: int = 0
        self.constituents_saved: int = 0
        self.warnings: List[str] = []
        self.status_message: str = "空闲"
        self.status_message_en: str = "Idle"
        self.started_at: Optional[str] = None
        self.finished_at: Optional[str] = None
        self.error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "phase": self.phase,
            "completed_items": self.completed_items,
            "total_items": self.total_items,
            "series_points_saved": self.series_points_saved,
            "constituents_saved": self.constituents_saved,
            "warnings": list(self.warnings),
            "status_message": self.status_message,
            "status_message_en": self.status_message_en,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error": self.error,
        }


class ValuationService:
    def __init__(self) -> None:
        self.progress = ValuationRefreshProgress()
        self._lock = threading.Lock()

    def get_refresh_status(self) -> Dict[str, Any]:
        with self._lock:
            return self.progress.to_dict()

    def sync_now(
        self,
        db: Session,
        force_sec: bool = False,
        force_prices: bool = True,
        force_holdings: bool = False,
        years: int = 10,
        provider: Optional[IndexValuationProvider] = None,
    ) -> Dict[str, Any]:
        """Synchronously fetches SEC EDGAR XBRL, official ETF holdings & market prices, then computes and persists."""
        prov = provider or build_valuation_provider()

        def _on_progress(phase: str, done: int, total: int, msg_zh: str, msg_en: str) -> None:
            with self._lock:
                self.progress.phase = phase
                self.progress.completed_items = done
                self.progress.total_items = total
                self.progress.status_message = msg_zh
                self.progress.status_message_en = msg_en

        bundle = prov.fetch_full_universe_bundle(
            force_sec=force_sec,
            force_prices=force_prices,
            force_holdings=force_holdings,
            years=years,
            progress_cb=_on_progress,
        )

        _on_progress(
            "computing",
            1,
            1,
            "正在聚合计算三大指数 10 年历史 PE / PS / PB / PCF / FCF 估值序列...",
            "Computing 10-year NDX / SPX / DJI historical PE / PS / PB / PCF / FCF valuation series...",
        )

        return self.persist_bundle(db, bundle, years)

    @staticmethod
    def persist_bundle(db, bundle, years, archive=True):
        series_points, snapshots_by_index = compute_all_indices_from_bundle(
            bundle,
            max_years=min(max(1, int(years)), settings.VALUATION_MAX_YEARS),
        )

        revised, _ = compute_all_indices_from_bundle(bundle, max_years=min(max(1, int(years)), settings.VALUATION_MAX_YEARS), restated=True)
        series_points.extend(revised)
        if archive and series_points:
            archive_bundle(db,bundle,years)
        saved_points = upsert_index_valuation_series(db, series_points, commit=False)
        saved_constituents = 0
        for idx_id in INDEX_ORDER:
            snaps = snapshots_by_index.get(idx_id, [])
            if snaps:
                saved_constituents += replace_index_constituent_snapshots(db, idx_id, snaps, commit=False)
        db.commit()

        return {
            "series_points_saved": saved_points,
            "constituents_saved": saved_constituents,
            "warnings": list(bundle.get("warnings", [])),
        }

    def trigger_refresh_async(
        self,
        force_sec: bool = False,
        force_prices: bool = True,
        force_holdings: bool = False,
        years: int = 10,
    ) -> bool:
        clamped_years = max(1, min(int(years), settings.VALUATION_MAX_YEARS))
        with self._lock:
            if self.progress.status == "running":
                return False
            self.progress.status = "running"
            self.progress.phase = "starting"
            self.progress.started_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
            self.progress.finished_at = None
            self.progress.error = None
            self.progress.completed_items = 0
            self.progress.total_items = 0
            self.progress.series_points_saved = 0
            self.progress.constituents_saved = 0
            self.progress.warnings = []
            self.progress.status_message = "正在启动 SEC EDGAR 财报与三大指数成分股估值同步..."
            self.progress.status_message_en = "Starting SEC EDGAR XBRL & major index constituent valuation sync..."

        t = threading.Thread(
            target=self._run_refresh_job,
            args=(force_sec, force_prices, force_holdings, clamped_years),
            daemon=True,
            name="index-valuation-sync-worker",
        )
        t.start()
        return True

    def _run_refresh_job(
        self,
        force_sec: bool,
        force_prices: bool,
        force_holdings: bool,
        years: int,
    ) -> None:
        db = SessionLocal()
        try:
            res = self.sync_now(
                db,
                force_sec=force_sec,
                force_prices=force_prices,
                force_holdings=force_holdings,
                years=years,
            )
            pts = int(res["series_points_saved"])
            cons = int(res["constituents_saved"])
            warns = list(res["warnings"])
            with self._lock:
                self.progress.series_points_saved = pts
                self.progress.constituents_saved = cons
                self.progress.warnings = warns
                self.progress.phase = "completed" if pts > 0 else "error"
                self.progress.finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
                if pts == 0:
                    self.progress.status = "error"
                    self.progress.error = "; ".join(warns[:3]) or "No valuation points computed."
                    self.progress.status_message = "同步失败：未能计算出有效指数估值点位，请检查网络连接。"
                    self.progress.status_message_en = "Sync failed: no valid index valuation points computed. Check network."
                else:
                    self.progress.status = "completed"
                    self.progress.status_message = (
                        f"三大指数估值真实数据同步完成：写入 {pts:,} 条周度估值序列，覆盖 {cons:,} 条成分审计快照。"
                    )
                    self.progress.status_message_en = (
                        f"Live index valuation sync completed: {pts:,} weekly valuation records & {cons:,} constituent snapshots saved."
                    )
        except Exception as e:
            logger.warning("valuation_sync_failed: %s", type(e).__name__)
            with self._lock:
                self.progress.status = "error"
                self.progress.phase = "error"
                self.progress.warnings.append("valuation_sync_failed")
                self.progress.error = type(e).__name__
                self.progress.status_message = f"同步异常：{type(e).__name__}"
                self.progress.status_message_en = f"Sync error: {type(e).__name__}"
                self.progress.finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        finally:
            db.close()

    def get_dashboard(
        self,
        db: Session,
        years: int = 5,
        basis: str = "ex_financials",
        mode: str = "point_in_time",
    ) -> ValuationDashboardResponse:
        norm_basis = "all" if str(basis).lower() == "all" else "ex_financials"
        norm_years = max(0, min(int(years), settings.VALUATION_MAX_YEARS))

        # Fetch extra 400d buffer so 1Y change stats stay exact at window start
        start_date: Optional[str] = None
        if norm_years > 0:
            query_days = int(norm_years * 366) + 400
            start_date = (us_eastern_today() - datetime.timedelta(days=query_days)).isoformat()

        series_map = get_index_valuation_series_map(db, basis=("restated_" if mode == "restated" else "") + norm_basis, start_date=start_date)
        last_synced_at = get_valuation_latest_updated_at(db)

        response = build_valuation_dashboard(
            series_map=series_map,
            years=norm_years,
            basis=norm_basis,
            last_synced_at=last_synced_at,
            today=us_eastern_today(),
            stale_days=settings.VALUATION_STALE_DAYS,
        )

        response.metadata.mode = mode
        if mode == "restated":
            response.metadata.methodology_summary_zh = "事后重述，按期末使用最新财务版本，禁止用于回测。固定当前成分股存在幸存者偏差。"
            response.metadata.methodology_summary_en = "Restated by period end with latest revisions. Current constituents introduce survivorship bias. Exclude from backtests."
            response.metadata.warnings.append("RESTATED • latest known revisions by period end. Exclude from backtests.")
        return response

    def get_constituents(
        self,
        db: Session,
        index_id: str,
    ) -> Optional[ValuationConstituentsResponse]:
        idx = index_id.upper()
        if idx not in INDEX_ORDER:
            return None
        snaps = get_index_constituent_snapshots(db, idx)
        dates = [s.price_date for s in snaps if s.price_date]
        fin_cnt = sum(1 for s in snaps if s.is_financial)
        return ValuationConstituentsResponse(
            index_id=idx,
            as_of_date=max(dates) if dates else None,
            total_count=len(snaps),
            financial_count=fin_cnt,
            constituents=snaps,
        )


valuation_service = ValuationService()
