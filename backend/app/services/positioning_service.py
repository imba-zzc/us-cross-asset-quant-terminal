from __future__ import annotations
import bisect
import datetime
import logging
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
import numpy as np
from sqlalchemy.orm import Session

from ..analytics.quality import positive, finite_or_none
from ..analytics.positioning_engine import (
    build_asset_class_summaries,
    cftc_pct_oi,
    build_benchmark_etf_cards,
    build_cftc_contract_card,
    build_cta_contract_card,
    build_equity_aggregate_cftc_series,
    build_executive_diagnosis,
    compute_cta_positioning_series,
    compute_us_equity_composite_cta,
)
from ..config import settings
from ..db.database import SessionLocal
from ..db.positioning_repository import (
    get_cftc_series_map,
    get_cta_series_map,
    get_last_positioning_sync_time,
    get_latest_cftc_date,
    get_latest_cta_date,
    get_latest_cta_reference_snapshot,
    upsert_cftc_records,
    upsert_cta_records,
    upsert_cta_reference_snapshot,
)
from ..models.positioning import (
    BENCHMARK_CTA_ETFS,
    CONTRACT_BY_SYMBOL,
    CTA_CONTRACTS,
    CftcHistoryPoint,
    CftcHistoryResponse,
    CftcReportMode,
    CtaHistoryPoint,
    CtaHistoryResponse,
    POSITIONING_CONTRACTS,
    PositioningDashboardResponse,
    PositioningMetadata,
    SimplifyCtaBook,
)
from ..providers.positioning import PositioningDataProvider

logger = logging.getLogger(__name__)

DEFAULT_PRELOAD_CTA_SYMBOLS = ("US_EQ_COMP", "ES", "NQ", "RTY", "ZN", "GC", "CL", "DXY")
DEFAULT_PRELOAD_CFTC_SYMBOLS = ("ES", "NQ", "RTY", "VX", "ZN", "GC", "CL", "DXY")


def _lookup_prior_price(
    sorted_dates: List[str],
    prices_by_date: Dict[str, float],
    target_date: str,
    max_lag_days: int = 5,
) -> Optional[float]:
    """Match exact date or nearest prior trading day within max_lag_days (never look ahead)."""
    if not sorted_dates:
        return None
    if target_date in prices_by_date:
        return prices_by_date[target_date]
    idx = bisect.bisect_right(sorted_dates, target_date) - 1
    if idx < 0:
        return None
    cand_date = sorted_dates[idx]
    try:
        gap = (datetime.date.fromisoformat(target_date) - datetime.date.fromisoformat(cand_date)).days
        if 0 <= gap <= max_lag_days:
            return prices_by_date[cand_date]
    except (ValueError, TypeError, OverflowError) as e:
        logger.debug("lookup_prior_price_failed: %s", type(e).__name__)
        return None
    return None


class InvalidHistoryAnchor(ValueError):
    """The requested window cannot be determined from a corrupt snapshot date."""


class PositioningService:
    """
    Orchestrates real-data ingestion, SQLite persistence, and analytical dashboard
    construction for CTA Systematic Positioning + CFTC Official Leveraged Funds Positioning.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state: Dict[str, Any] = {
            "status": "idle",
            "phase": "idle",
            "completed_steps": 0,
            "total_steps": 0,
            "cta_rows_saved": 0,
            "cftc_rows_saved": 0,
            "warnings": [],
            "started_at": None,
            "finished_at": None,
            "error": None,
            "status_message": "空闲",
            "status_message_en": "Idle",
        }

    def _build_provider(self) -> PositioningDataProvider:
        return PositioningDataProvider(
            cache_dir=Path(settings.POSITIONING_CACHE_DIR),
            cftc_cache_ttl_hours=settings.POSITIONING_CFTC_CACHE_TTL_HOURS,
            cta_cache_ttl_minutes=settings.POSITIONING_CTA_CACHE_TTL_MINUTES,
            simplify_cache_ttl_hours=settings.POSITIONING_SIMPLIFY_CACHE_TTL_HOURS,
            timeout_seconds=settings.POSITIONING_HTTP_TIMEOUT_SECONDS,
            max_workers=settings.POSITIONING_FETCH_MAX_WORKERS,
        )

    def get_refresh_status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._state)

    def trigger_refresh_async(
        self,
        years: Optional[int] = None,
        force_refresh: bool = True,
        cta_only: bool = False,
    ) -> bool:
        with self._lock:
            if self._state["status"] == "running":
                return False
            self._state = {
                "status": "running",
                "phase": "starting",
                "completed_steps": 0,
                "total_steps": 4 if not cta_only else 2,
                "cta_rows_saved": 0,
                "cftc_rows_saved": 0,
                "warnings": [],
                "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "finished_at": None,
                "error": None,
                "status_message": "正在启动 CTA 实时期货与 CFTC 官方仓位同步...",
                "status_message_en": "Starting live Futures CTA & official CFTC positioning sync...",
            }

        sync_years = years or settings.POSITIONING_HISTORY_YEARS

        def _runner() -> None:
            db = SessionLocal()
            try:
                self.sync_positioning_data(
                    db=db,
                    years=sync_years,
                    force_refresh=force_refresh,
                    cta_only=cta_only,
                    update_state=True,
                )
            except Exception as exc:
                logger.warning("Background positioning sync failed: %s", type(exc).__name__)
                with self._lock:
                    self._state["status"] = "error"
                    self._state["phase"] = "error"
                    self._state["warnings"] = ["positioning_sync_failed"]
                    self._state["error"] = type(exc).__name__
                    self._state["finished_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                    self._state["status_message"] = f"同步失败：{type(exc).__name__}"
                    self._state["status_message_en"] = f"Sync failed: {type(exc).__name__}"
            finally:
                db.close()

        threading.Thread(target=_runner, name="positioning-sync-worker", daemon=True).start()
        return True

    def sync_positioning_data(
        self,
        db: Session,
        years: int = 5,
        force_refresh: bool = False,
        cta_only: bool = False,
        update_state: bool = False,
        provider: Optional[PositioningDataProvider] = None,
    ) -> Dict[str, Any]:
        prov = provider or self._build_provider()
        warnings: List[str] = []
        total_steps = 2 if cta_only else 4

        def _set_progress(step: int, phase: str, zh: str, en: str) -> None:
            if not update_state:
                return
            with self._lock:
                self._state["completed_steps"] = step
                self._state["total_steps"] = total_steps
                self._state["phase"] = phase
                self._state["status_message"] = zh
                self._state["status_message_en"] = en

        # ---------------- Step 1: Fetch Live & 5Y Futures + Benchmark ETFs ----------------
        _set_progress(
            0,
            "fetching_futures",
            "正在拉取全球核心期货实时行情与 5 年历史数据 (Yahoo Finance)...",
            "Fetching live & 5Y historical futures OHLCV (Yahoo Finance)...",
        )
        market_histories, mkt_warnings = prov.fetch_all_market_histories(
            years=years,
            force_refresh=force_refresh,
        )
        warnings.extend(mkt_warnings)

        # Build date -> close price lookup per symbol (used for both CTA engine and CFTC notional valuation)
        price_lookup: Dict[str, Tuple[List[str], Dict[str, float]]] = {}
        for sym, hist in market_histories.items():
            pmap = {b.obs_date: b.close for b in hist.bars if b.close > 0}
            price_lookup[sym] = (sorted(pmap.keys()), pmap)

        # ---------------- Step 2: Compute & Persist Systematic CTA Positioning ----------------
        _set_progress(
            1,
            "computing_cta",
            "正在计算 18 个跨资产期货多周期 CTA 趋势仓位、触发位与实盘基准相关性...",
            "Computing multi-horizon CTA trend positioning, pivots & benchmark validation...",
        )
        per_sym_cta: Dict[str, List[Dict[str, Any]]] = {}
        cta_db_rows: List[Dict[str, Any]] = []

        for spec in CTA_CONTRACTS:
            hist = market_histories.get(spec.symbol)
            if not hist or not hist.bars:
                warnings.append(f"CTA model skipped for {spec.symbol}: no real futures history.")
                continue
            dates = [b.obs_date for b in hist.bars]
            closes = [b.close for b in hist.bars]
            series = compute_cta_positioning_series(dates, closes, target_vol_pct=spec.target_vol_pct)
            per_sym_cta[spec.symbol] = series
            last_idx = len(series) - 1
            for idx, item in enumerate(series):
                cta_db_rows.append(
                    {
                        "symbol": spec.symbol,
                        "asset_class": spec.asset_class,
                        "obs_date": item["obs_date"],
                        "close_price": item["close_price"],
                        "daily_return_pct": item["daily_return_pct"],
                        "short_signal": item["short_signal"],
                        "med_signal": item["med_signal"],
                        "long_signal": item["long_signal"],
                        "composite_signal": item["composite_signal"],
                        "realized_vol_pct": item["realized_vol_pct"],
                        "vol_scalar": item["vol_scalar"],
                        "cta_position_pct": item["cta_position_pct"],
                        "pivot_short": item["pivot_short"],
                        "pivot_med": item["pivot_med"],
                        "pivot_long": item["pivot_long"],
                        "is_live_quote": 1 if (idx == last_idx and hist.live_timestamp_utc) else 0,
                        "quote_timestamp": hist.live_timestamp_utc if idx == last_idx else None,
                        "source": "yahoo_futures_cta_model",
                    }
                )

        # US Equity Composite CTA (ES 50% + NQ 25% + RTY 15% + YM 10%)
        spx_pmap = price_lookup.get("SPX_SPOT", ([], {}))[1]
        comp_series = compute_us_equity_composite_cta(per_sym_cta, spx_price_by_date=spx_pmap)
        es_hist = market_histories.get("ES")
        comp_last = len(comp_series) - 1
        for idx, item in enumerate(comp_series):
            cta_db_rows.append(
                {
                    "symbol": "US_EQ_COMP",
                    "asset_class": "composite",
                    "obs_date": item["obs_date"],
                    "close_price": item["close_price"],
                    "daily_return_pct": item["daily_return_pct"],
                    "short_signal": item["short_signal"],
                    "med_signal": item["med_signal"],
                    "long_signal": item["long_signal"],
                    "composite_signal": item["composite_signal"],
                    "realized_vol_pct": item["realized_vol_pct"],
                    "vol_scalar": item["vol_scalar"],
                    "cta_position_pct": item["cta_position_pct"],
                    "pivot_short": item["pivot_short"],
                    "pivot_med": item["pivot_med"],
                    "pivot_long": item["pivot_long"],
                    "is_live_quote": 1 if (idx == comp_last and es_hist and es_hist.live_timestamp_utc) else 0,
                    "quote_timestamp": es_hist.live_timestamp_utc if (idx == comp_last and es_hist) else None,
                    "source": "yahoo_futures_cta_model",
                }
            )

        cta_saved = upsert_cta_records(db, cta_db_rows)

        # Persist CTA Benchmark ETFs daily series (DBMF / KMLM / CTA) for empirical correlation
        etf_payload: Dict[str, Any] = {}
        latest_etf_date: Optional[str] = None
        for etf_meta in BENCHMARK_CTA_ETFS:
            tk = etf_meta["ticker"]
            ehist = market_histories.get(tk)
            if ehist and ehist.bars:
                bars_compact = [{"obs_date": b.obs_date, "close": round(b.close, 4)} for b in ehist.bars[-320:]]
                etf_payload[tk] = {
                    "bars": bars_compact,
                    "live_price": ehist.live_price,
                    "live_timestamp_utc": ehist.live_timestamp_utc,
                }
                if bars_compact:
                    d_last = bars_compact[-1]["obs_date"]
                    if latest_etf_date is None or d_last > latest_etf_date:
                        latest_etf_date = d_last
        if etf_payload and latest_etf_date:
            upsert_cta_reference_snapshot(
                db,
                snapshot_type="cta_benchmark_etfs",
                as_of_date=latest_etf_date,
                payload=etf_payload,
                source_url="https://query1.finance.yahoo.com/v8/finance/chart/",
            )

        cftc_saved = 0
        simplify_count = 0

        if not cta_only:
            # ---------------- Step 3: Official U.S. CFTC TFF & Disaggregated COT ----------------
            _set_progress(
                2,
                "fetching_cftc",
                "正在同步 U.S. CFTC 官方 TFF (杠杆基金) 与 Disaggregated (管理基金) 5 年周频报告...",
                "Syncing official U.S. CFTC TFF (Leveraged Funds) & Disaggregated (Managed Money) 5Y COT...",
            )
            cftc_db_rows: List[Dict[str, Any]] = []
            for mode in ("futures_only", "combined"):
                obs_list, c_warns = prov.fetch_cftc_history(
                    report_mode=mode,  # type: ignore[arg-type]
                    years=years,
                    force_refresh=force_refresh,
                )
                warnings.extend(c_warns)
                for obs in obs_list:
                    spec = CONTRACT_BY_SYMBOL.get(obs.symbol)
                    s_dates, pmap = price_lookup.get(obs.symbol, ([], {}))
                    matched_px = _lookup_prior_price(s_dates, pmap, obs.report_date, max_lag_days=5)
                    notional_b: Optional[float] = None
                    if (
                        positive(matched_px)
                        and finite_or_none(obs.focus_net) is not None
                        and spec is not None
                        and positive(spec.notional_multiplier)
                    ):
                        notional_b = round((obs.focus_net * spec.notional_multiplier * matched_px) / 1e9, 4)

                    cftc_db_rows.append(
                        {
                            "symbol": obs.symbol,
                            "cftc_code": obs.cftc_code,
                            "report_type": obs.report_type,
                            "report_mode": obs.report_mode,
                            "report_date": obs.report_date,
                            "market_name": obs.market_name,
                            "asset_class": obs.asset_class,
                            "open_interest": obs.open_interest,
                            "focus_group": obs.focus_group,
                            "focus_long": obs.focus_long,
                            "focus_short": obs.focus_short,
                            "focus_spread": obs.focus_spread,
                            "focus_net": obs.focus_net,
                            "focus_pct_oi_long": obs.focus_pct_oi_long,
                            "focus_pct_oi_short": obs.focus_pct_oi_short,
                            "focus_pct_oi_net": obs.focus_pct_oi_net,
                            "focus_change_long": obs.focus_change_long,
                            "focus_change_short": obs.focus_change_short,
                            "focus_change_net": obs.focus_change_net,
                            "traders_focus_long": obs.traders_focus_long,
                            "traders_focus_short": obs.traders_focus_short,
                            "asset_mgr_long": obs.asset_mgr_long,
                            "asset_mgr_short": obs.asset_mgr_short,
                            "asset_mgr_net": obs.asset_mgr_net,
                            "dealer_long": obs.dealer_long,
                            "dealer_short": obs.dealer_short,
                            "dealer_net": obs.dealer_net,
                            "other_long": obs.other_long,
                            "other_short": obs.other_short,
                            "other_net": obs.other_net,
                            "underlying_price": round(matched_px, 5) if matched_px is not None else None,
                            "est_notional_b": notional_b,
                            "source_dataset": obs.source_dataset,
                        }
                    )

            cftc_saved = upsert_cftc_records(db, cftc_db_rows)

            # ---------------- Step 4: Official Simplify CTA ETF Daily Futures Book ----------------
            _set_progress(
                3,
                "fetching_simplify",
                "正在拉取 Simplify CTA 管理期货 ETF 官方每日实盘期货持仓簿...",
                "Fetching Simplify Managed Futures ETF (CTA) official daily futures book...",
            )
            simplify_book, simp_warns = prov.fetch_simplify_cta_book(force_refresh=force_refresh)
            warnings.extend(simp_warns)
            if simplify_book and simplify_book.holdings:
                simplify_count = len(simplify_book.holdings)
                upsert_cta_reference_snapshot(
                    db,
                    snapshot_type="simplify_cta_book",
                    as_of_date=simplify_book.as_of_date,
                    payload=simplify_book.model_dump(),
                    source_url=simplify_book.source_url,
                )

        summary_zh = (
            f"同步完成：写入 {cta_saved:,} 条 CTA 日频/实时仓位记录"
            + (f"、{cftc_saved:,} 条 CFTC 官方周频持仓记录" if not cta_only else "")
            + (f"、Simplify CTA 实盘 {simplify_count} 项期货头寸。" if simplify_count > 0 else "。")
        )
        summary_en = (
            f"Sync completed: saved {cta_saved:,} CTA daily/live points"
            + (f", {cftc_saved:,} official CFTC COT records" if not cta_only else "")
            + (f", and {simplify_count} Simplify CTA live futures holdings." if simplify_count > 0 else ".")
        )

        if update_state:
            with self._lock:
                self._state["status"] = "completed"
                self._state["phase"] = "completed"
                self._state["completed_steps"] = total_steps
                self._state["total_steps"] = total_steps
                self._state["cta_rows_saved"] = cta_saved
                self._state["cftc_rows_saved"] = cftc_saved
                self._state["warnings"] = warnings[:20]
                self._state["finished_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                self._state["status_message"] = summary_zh
                self._state["status_message_en"] = summary_en

        return {
            "cta_rows_saved": cta_saved,
            "cftc_rows_saved": cftc_saved,
            "simplify_holdings": simplify_count,
            "warnings": warnings,
            "summary_zh": summary_zh,
            "summary_en": summary_en,
        }

    # ------------------------------------------------------------------
    # Dashboard & Deep-Dive Queries
    # ------------------------------------------------------------------
    def _build_cta_history_points(
        self,
        cta_rows: List[Any],
        cftc_rows: List[Any],
        cutoff_date: Optional[str],
    ) -> List[CtaHistoryPoint]:
        # Build step-aligned weekly CFTC % OI lookup (each Tuesday report holds forward until next Tuesday)
        cftc_dates = [r.report_date for r in cftc_rows]
        cftc_vals = [cftc_pct_oi(r) for r in cftc_rows]

        pts: List[CtaHistoryPoint] = []
        for r in cta_rows:
            if cutoff_date and r.obs_date < cutoff_date:
                continue
            if r.cta_position_pct is None:
                continue
            cftc_overlay: Optional[float] = None
            if cftc_dates:
                idx = bisect.bisect_right(cftc_dates, r.obs_date) - 1
                if idx >= 0:
                    try:
                        gap = (datetime.date.fromisoformat(r.obs_date) - datetime.date.fromisoformat(cftc_dates[idx])).days
                        if 0 <= gap <= 14 and cftc_vals[idx] is not None:
                            cftc_overlay = round(cftc_vals[idx], 2)
                    except (ValueError, TypeError, OverflowError) as e:
                        logger.debug("build_cta_history_points_failed: %s", type(e).__name__)
            pts.append(
                CtaHistoryPoint(
                    obs_date=r.obs_date,
                    close_price=r.close_price,
                    cta_position_pct=r.cta_position_pct,
                    short_signal=r.short_signal,
                    med_signal=r.med_signal,
                    long_signal=r.long_signal,
                    composite_signal=r.composite_signal,
                    realized_vol_pct=r.realized_vol_pct,
                    vol_scalar=r.vol_scalar,
                    cftc_pct_oi_net=cftc_overlay,
                )
            )
        return pts

    def _build_cftc_history_points(
        self,
        cftc_rows: List[Any],
        cutoff_date: Optional[str],
    ) -> List[CftcHistoryPoint]:
        pts: List[CftcHistoryPoint] = []
        for r in cftc_rows:
            if cutoff_date and r.report_date < cutoff_date:
                continue
            pts.append(
                CftcHistoryPoint(
                    report_date=r.report_date,
                    open_interest=finite_or_none(r.open_interest),
                    focus_long=finite_or_none(r.focus_long),
                    focus_short=finite_or_none(r.focus_short),
                    focus_spread=finite_or_none(r.focus_spread),
                    focus_net=finite_or_none(r.focus_net),
                    focus_pct_oi_net=round(pct, 2) if (pct := cftc_pct_oi(r)) is not None else None,
                    focus_change_net=finite_or_none(r.focus_change_net),
                    asset_mgr_net=finite_or_none(r.asset_mgr_net),
                    dealer_net=finite_or_none(r.dealer_net),
                    other_net=finite_or_none(r.other_net),
                    underlying_price=finite_or_none(r.underlying_price),
                    est_notional_b=round(value, 3) if (value := finite_or_none(r.est_notional_b)) is not None else None,
                )
            )
        return pts

    def get_dashboard(
        self,
        db: Session,
        lookback_days: int = 730,
        report_mode: CftcReportMode = "futures_only",
    ) -> PositioningDashboardResponse:
        cta_as_of = get_latest_cta_date(db)
        cftc_as_of = get_latest_cftc_date(db, report_mode=report_mode)
        last_synced = get_last_positioning_sync_time(db)

        cta_map = get_cta_series_map(db)
        cftc_map = get_cftc_series_map(db, report_mode=report_mode)

        diagnostics = []
        anchor_date = cta_as_of or cftc_as_of
        cutoff_date: Optional[str] = None
        if lookback_days > 0 and anchor_date:
            try:
                cutoff_date = (datetime.date.fromisoformat(anchor_date) - datetime.timedelta(days=lookback_days)).isoformat()
            except (ValueError, TypeError, OverflowError) as e:
                logger.warning("invalid_history_anchor: %s", type(e).__name__)
                diagnostics.append("invalid_history_anchor")

        # Build CTA contract cards & composite card
        cta_comp_rows = cta_map.get("US_EQ_COMP", [])
        cta_comp_card = build_cta_contract_card("US_EQ_COMP", cta_comp_rows, cftc_rows=cftc_map.get("ES", []))

        cta_cards = [
            build_cta_contract_card(spec.symbol, cta_map.get(spec.symbol, []), cftc_rows=cftc_map.get(spec.symbol, []), spec=spec)
            for spec in CTA_CONTRACTS
        ]

        # Build CFTC contract cards & US Equity Aggregate ($B)
        cftc_cards = [
            build_cftc_contract_card(
                spec,
                cftc_map.get(spec.symbol, []),
                report_mode=report_mode,
                stale_days=settings.POSITIONING_CFTC_STALE_DAYS,
            )
            for spec in POSITIONING_CONTRACTS
        ]

        eq_agg_full = build_equity_aggregate_cftc_series(cftc_map, report_mode)
        eq_agg_sliced = [p for p in eq_agg_full if not cutoff_date or p.report_date >= cutoff_date]

        # Preload default chart histories for instant switching
        cta_default_history: Dict[str, List[CtaHistoryPoint]] = {}
        for sym in DEFAULT_PRELOAD_CTA_SYMBOLS:
            overlay_sym = "ES" if sym == "US_EQ_COMP" else sym
            cta_default_history[sym] = self._build_cta_history_points(
                cta_map.get(sym, []),
                cftc_map.get(overlay_sym, []),
                cutoff_date=cutoff_date,
            )

        cftc_default_history: Dict[str, List[CftcHistoryPoint]] = {}
        for sym in DEFAULT_PRELOAD_CFTC_SYMBOLS:
            cftc_default_history[sym] = self._build_cftc_history_points(
                cftc_map.get(sym, []),
                cutoff_date=cutoff_date,
            )

        if "invalid_history_anchor" in diagnostics:
            cta_default_history, cftc_default_history, eq_agg_sliced = {}, {}, []

        # Load Simplify CTA live book & Benchmark CTA ETFs
        simp_snap = get_latest_cta_reference_snapshot(db, "simplify_cta_book")
        simplify_book: Optional[SimplifyCtaBook] = None
        if simp_snap and simp_snap.get("payload"):
            try:
                simplify_book = SimplifyCtaBook(**simp_snap["payload"])
            except (ValueError, TypeError, KeyError, AttributeError) as e:
                diagnostics.append("invalid_cta_snapshot")
                logger.warning("Failed to deserialize Simplify CTA snapshot: %s", type(e).__name__)

        etf_snap = get_latest_cta_reference_snapshot(db, "cta_benchmark_etfs")
        benchmark_etfs = build_benchmark_etf_cards(
            etf_snap.get("payload") if etf_snap else None,
            cta_rows_by_symbol=cta_map,
        )

        # Empirical validation correlations
        dbmf_corr = next((e.corr_to_cta_model_1y for e in benchmark_etfs if e.ticker == "DBMF"), None)
        if dbmf_corr is None:
            valid_etf_corrs = [e.corr_to_cta_model_1y for e in benchmark_etfs if e.corr_to_cta_model_1y is not None]
            dbmf_corr = round(float(np.mean(valid_etf_corrs)), 3) if valid_etf_corrs else None

        # Average CTA vs CFTC Managed Money correlation across commodities (cleanest apples-to-apples CTA check!)
        comm_corrs = [
            c.corr_to_cftc_1y
            for c in cta_cards
            if c.asset_class == "commodities" and c.corr_to_cftc_1y is not None
        ]
        cftc_val_corr = round(float(np.mean(comm_corrs)), 3) if comm_corrs else None

        # Staleness checks
        today = datetime.date.today()
        is_cftc_stale = False
        if cftc_as_of:
            try:
                is_cftc_stale = (today - datetime.date.fromisoformat(cftc_as_of)).days > settings.POSITIONING_CFTC_STALE_DAYS
            except (ValueError, TypeError, OverflowError) as e:
                logger.warning("invalid_cftc_date: %s", type(e).__name__)
                is_cftc_stale = None
                diagnostics.append("invalid_cftc_date")
        is_cta_stale = False
        if cta_as_of:
            try:
                is_cta_stale = (today - datetime.date.fromisoformat(cta_as_of)).days > settings.POSITIONING_CTA_STALE_DAYS
            except (ValueError, TypeError, OverflowError) as e:
                logger.warning("invalid_cta_date: %s", type(e).__name__)
                is_cta_stale = None
                diagnostics.append("invalid_cta_date")

        diagnosis = build_executive_diagnosis(cta_comp_card, cta_cards, cftc_cards, eq_agg_full)
        asset_classes = build_asset_class_summaries(cta_cards, cftc_cards, eq_agg_full[-1] if eq_agg_full else None)

        empty_msg_zh: Optional[str] = None
        empty_msg_en: Optional[str] = None
        if not cta_as_of and not cftc_as_of:
            empty_msg_zh = "本地数据库尚未同步 CTA 实时仓位与 CFTC 杠杆基金持仓数据，请点击右上角「同步实时数据」一键拉取官方真实数据。"
            empty_msg_en = "Local database has no CTA or CFTC positioning records yet. Click 'Sync Live Data' to pull official CFTC reports and live futures data."

        metadata = PositioningMetadata(
            warnings=diagnostics,
            cta_as_of_date=cta_as_of,
            cta_live_timestamp=cta_comp_card.quote_timestamp,
            cftc_as_of_date=cftc_as_of,
            simplify_as_of_date=simplify_book.as_of_date if simplify_book else None,
            cftc_report_mode=report_mode,
            is_cftc_stale=is_cftc_stale,
            is_cta_stale=is_cta_stale,
            model_etf_validation_corr=dbmf_corr,
            model_cftc_validation_corr=cftc_val_corr,
        )

        return PositioningDashboardResponse(
            metadata=metadata,
            diagnosis=diagnosis,
            asset_classes=asset_classes,
            cta_composite_card=cta_comp_card,
            cta_contracts=cta_cards,
            cta_default_history=cta_default_history,
            cftc_contracts=cftc_cards,
            cftc_equity_aggregate=eq_agg_sliced,
            cftc_default_history=cftc_default_history,
            simplify_cta_book=simplify_book,
            benchmark_etfs=benchmark_etfs,
            last_synced_at=last_synced,
            status_message=empty_msg_zh,
            status_message_en=empty_msg_en,
        )

    def get_cta_history(
        self,
        db: Session,
        symbol: str,
        lookback_days: int = 730,
        report_mode: CftcReportMode = "futures_only",
    ) -> Optional[CtaHistoryResponse]:
        sym = symbol.strip().upper()
        if sym != "US_EQ_COMP" and (sym not in CONTRACT_BY_SYMBOL or not CONTRACT_BY_SYMBOL[sym].in_cta_model):
            return None
        cta_map = get_cta_series_map(db, symbols=[sym])
        cta_rows = cta_map.get(sym, [])
        overlay_sym = "ES" if sym == "US_EQ_COMP" else sym
        cftc_rows = get_cftc_series_map(db, report_mode=report_mode, symbols=[overlay_sym]).get(overlay_sym, [])

        cutoff: Optional[str] = None
        if lookback_days > 0 and cta_rows:
            try:
                cutoff = (datetime.date.fromisoformat(cta_rows[-1].obs_date) - datetime.timedelta(days=lookback_days)).isoformat()
            except (ValueError, TypeError, OverflowError) as e:
                logger.warning("invalid_cta_anchor: %s", type(e).__name__)
                raise InvalidHistoryAnchor from None

        card = build_cta_contract_card(sym, cta_rows, cftc_rows=cftc_rows)
        pts = self._build_cta_history_points(cta_rows, cftc_rows, cutoff_date=cutoff)
        return CtaHistoryResponse(symbol=sym, card=card, history=pts)

    def get_cftc_history(
        self,
        db: Session,
        symbol: str,
        lookback_days: int = 1095,
        report_mode: CftcReportMode = "futures_only",
    ) -> Optional[CftcHistoryResponse]:
        sym = symbol.strip().upper()
        spec = CONTRACT_BY_SYMBOL.get(sym)
        if spec is None:
            return None
        cftc_rows = get_cftc_series_map(db, report_mode=report_mode, symbols=[sym]).get(sym, [])
        cutoff: Optional[str] = None
        if lookback_days > 0 and cftc_rows:
            try:
                cutoff = (datetime.date.fromisoformat(cftc_rows[-1].report_date) - datetime.timedelta(days=lookback_days)).isoformat()
            except (ValueError, TypeError, OverflowError) as e:
                logger.warning("invalid_cftc_anchor: %s", type(e).__name__)
                raise InvalidHistoryAnchor from None
        card = build_cftc_contract_card(
            spec,
            cftc_rows,
            report_mode=report_mode,
            stale_days=settings.POSITIONING_CFTC_STALE_DAYS,
        )
        pts = self._build_cftc_history_points(cftc_rows, cutoff_date=cutoff)
        return CftcHistoryResponse(symbol=sym, report_mode=report_mode, card=card, history=pts)


positioning_service = PositioningService()
