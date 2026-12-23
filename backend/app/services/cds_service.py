from __future__ import annotations
import concurrent.futures
import datetime
import logging
import statistics
import threading
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from ..analytics.market_calendar import is_us_bond_business_day, previous_us_bond_business_day
from ..analytics.cds_pricing import (
    calculate_forward_hazard_curve,
    calibrate_merton_leverage,
    merton_fair_cds_bps,
)
from ..analytics.market_calendar import us_eastern_today
from ..config import settings
from ..db.cds_repository import (
    get_cds_observations,
    get_distinct_cds_dates,
    get_historical_direct_spread_anchors,
    get_latest_cds_date,
    upsert_cds_observations,
)
from ..db.repository import get_latest_valuation_date, get_records_for_date
from ..db.database import SessionLocal
from ..models.cds import (
    CdsDailyObservation,
    CdsDashboardResponse,
    CdsDashboardSummary,
    CdsEntityConfig,
    CdsEntityHistoryResponse,
    CdsEntityOverview,
    CdsMetadata,
    CdsSparkPoint,
)
from ..providers.dtcc_cds import DtccCdsProvider
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

# Canonical CDS -> Options symbol aliases (when equity ticker differs from CDS entity symbol)
CDS_TO_OPTIONS_ALIAS: Dict[str, str] = {
    "GOOGL": "GOOG",
    "CDX_IG": "SPY",
    "CDX_HY": "HYG",
}


def resolve_options_symbol_for_cds(cds_symbol: str) -> str:
    sym = cds_symbol.upper()
    return CDS_TO_OPTIONS_ALIAS.get(sym, sym)


def load_cds_entity_configs() -> List[CdsEntityConfig]:
    entities: List[CdsEntityConfig] = []
    for raw in settings.cds_entities:
        try:
            entities.append(CdsEntityConfig.model_validate(raw))
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            logger.warning("invalid_cds_entity: %s", type(e).__name__)
    return entities


def build_dtcc_provider(entities: Optional[List[CdsEntityConfig]] = None) -> DtccCdsProvider:
    ent_list = entities if entities is not None else load_cds_entity_configs()
    return DtccCdsProvider(
        entities=ent_list,
        cache_dir=Path(settings.CDS_CACHE_DIR),
        recovery_rate=settings.CDS_RECOVERY_RATE,
        tenor_min_years=settings.CDS_TARGET_TENOR_MIN_YEARS,
        tenor_max_years=settings.CDS_TARGET_TENOR_MAX_YEARS,
        fallback_rf_rate=settings.CDS_FALLBACK_RISK_FREE_RATE,
    )


class CdsRefreshProgress:
    def __init__(self) -> None:
        self.warnings: List[str] = []
        self.status: str = "idle"  # idle | running | completed | error
        self.completed_days: int = 0
        self.total_days: int = 0
        self.observations_saved: int = 0
        self.trade_prints_processed: int = 0
        self.status_message: str = "Idle"
        self.started_at: Optional[str] = None
        self.finished_at: Optional[str] = None
        self.error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "warnings": list(self.warnings),
            "status": self.status,
            "completed_days": self.completed_days,
            "total_days": self.total_days,
            "observations_saved": self.observations_saved,
            "trade_prints_processed": self.trade_prints_processed,
            "status_message": self.status_message,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error": self.error,
        }


class CdsService:
    def __init__(self) -> None:
        self.progress = CdsRefreshProgress()
        self._lock = threading.Lock()

    def get_refresh_status(self) -> Dict[str, Any]:
        with self._lock:
            return self.progress.to_dict()

    def trigger_refresh_async(self, lookback_days: int = 365, force_recompute: bool = False) -> bool:
        clamped_days = max(7, min(int(lookback_days), 730))
        with self._lock:
            if self.progress.status == "running":
                return False
            self.progress.status = "running"
            self.progress.started_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
            self.progress.finished_at = None
            self.progress.warnings.clear()
            self.progress.error = None
            self.progress.completed_days = 0
            self.progress.total_days = 0
            self.progress.observations_saved = 0
            self.progress.trade_prints_processed = 0
            mode_label = "full recompute" if force_recompute else "incremental"
            self.progress.status_message = (
                f"Starting DTCC SBSDR sync ({clamped_days}D lookback, {mode_label})..."
            )

        thread = threading.Thread(
            target=self._run_refresh_thread,
            args=(clamped_days, force_recompute),
            daemon=True,
        )
        thread.start()
        return True

    def _run_refresh_thread(self, lookback_days: int, force_recompute: bool = False) -> None:
        db = SessionLocal()
        try:
            self.run_refresh_sync(db, lookback_days=lookback_days, force_recompute=force_recompute)
        except Exception as e:
            logger.warning("Error during CDS DTCC refresh: %s", type(e).__name__)
            with self._lock:
                self.progress.status = "error"
                self.progress.warnings.append("cds_refresh_failed")
                self.progress.error = type(e).__name__
                self.progress.status_message = f"DTCC CDS sync failed: {type(e).__name__}"
                self.progress.finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        finally:
            db.close()

    def run_refresh_sync(
        self,
        db: Session,
        lookback_days: int = 365,
        provider: Optional[DtccCdsProvider] = None,
        end_date: Optional[datetime.date] = None,
        force_recompute: bool = False,
    ) -> List[CdsDailyObservation]:
        entities = load_cds_entity_configs()
        prov = provider or build_dtcc_provider(entities)
        ref_end = end_date or us_eastern_today()
        start_d = ref_end - datetime.timedelta(days=lookback_days)

        # Build weekday list; in incremental mode skip historical dates (>5d old) already persisted in DB
        existing_dates = set() if force_recompute else set(get_distinct_cds_dates(db))
        weekdays: List[datetime.date] = []
        cur = start_d
        while cur <= ref_end:
            if cur.weekday() < 5:
                age_days = (ref_end - cur).days
                if force_recompute or age_days <= 5 or cur.isoformat() not in existing_dates:
                    weekdays.append(cur)
            cur += datetime.timedelta(days=1)

        with self._lock:
            self.progress.total_days = len(weekdays)
            self.progress.completed_days = 0
            self.progress.status_message = (
                f"Syncing {len(weekdays)} DTCC SEC & CFTC credit trade dates..."
            )

        if not weekdays:
            with self._lock:
                self.progress.status = "completed"
                self.progress.status_message = "All requested DTCC CDS dates are already up to date."
                self.progress.finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
            return []

        all_raw_trades = []
        max_workers = max(1, min(settings.CDS_FETCH_MAX_WORKERS, 8))

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {
                executor.submit(prov.fetch_raw_trades_for_date, d, ref_end): d
                for d in weekdays
            }
            for fut in concurrent.futures.as_completed(future_map):
                dt = future_map[fut]
                try:
                    day_trades = fut.result()
                    all_raw_trades.extend(day_trades)
                except Exception as e:
                    self.progress.warnings.append("dtcc_date_failed")
                    logger.warning("Failed processing DTCC date %s: %s", dt, type(e).__name__)
                finally:
                    with self._lock:
                        self.progress.completed_days += 1
                        self.progress.trade_prints_processed = len(all_raw_trades)
                        self.progress.status_message = (
                            f"Fetched {self.progress.completed_days}/{self.progress.total_days} "
                            f"DTCC trade tapes ({len(all_raw_trades)} matched CDS prints)..."
                        )

        # Load historical direct-spread anchors from SQLite so short incremental windows retain full sign accuracy
        historical_anchors = get_historical_direct_spread_anchors(db)

        with self._lock:
            self.progress.status_message = (
                f"Solving ISDA par CDS spreads across {len(all_raw_trades)} real trade prints..."
            )
        # Replay affected later tapes after a backfill, including dates previously unresolved.
        from ..db.models import CdsSpreadRecordDB
        saved_rates = {}
        tapes = prov.encode_tapes(all_raw_trades)
        if tapes:
            touched = {(t.symbol, t.trade_date) for t in all_raw_trades}
            last = max(d for _, d in touched) + datetime.timedelta(days=settings.CDS_ANCHOR_MAX_AGE_DAYS)
            cached = db.query(CdsSpreadRecordDB).filter(
                CdsSpreadRecordDB.trade_date.between(min(d for _, d in touched).isoformat(), last.isoformat()),
                CdsSpreadRecordDB.tape_json.isnot(None))
            for saved in cached:
                key = saved.symbol, saved.trade_date
                if key not in tapes and any(sym == saved.symbol and 0 < (datetime.date.fromisoformat(saved.trade_date) - d).days
                                            <= settings.CDS_ANCHOR_MAX_AGE_DAYS for sym, d in touched):
                    all_raw_trades.extend(prov.decode_tape(saved.tape_json))
                    tapes[key] = saved.tape_json
                    saved_rates[saved.trade_date] = saved.risk_free_rate, saved.rate_source
        observations = prov.resolve_daily_observations(
            all_raw_trades,
            historical_anchors=historical_anchors, saved_rates=saved_rates,
        )

        if observations:
            with self._lock:
                self.progress.status_message = f"Saving {len(observations)} daily CDS observations to database..."
            upsert_cds_observations(db, observations, tapes)

        with self._lock:
            self.progress.observations_saved = len(observations)
            self.progress.status = "completed"
            self.progress.status_message = (
                f"Synced {len(observations)} daily CDS observations from "
                f"{len(all_raw_trades)} DTCC trade prints ({len(weekdays)} dates checked)."
            )
            self.progress.finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        return observations

    @staticmethod
    def _find_delta(
        obs_list: List[CdsDailyObservation],
        min_calendar_days: int,
        max_calendar_days: int,
    ) -> Optional[float]:
        valid = [o for o in obs_list if o.par_spread_bps is not None]
        if len(valid) < 2:
            return None
        latest = valid[-1]
        if latest.par_spread_bps is None:
            return None
        latest_d = datetime.date.fromisoformat(latest.trade_date)

        if min_calendar_days <= 1:
            if not is_us_bond_business_day(latest_d):
                return None
            prior = previous_us_bond_business_day(latest_d)
            prev = next((o for o in reversed(valid[:-1]) if o.trade_date == prior.isoformat()), None)
            return round(latest.par_spread_bps - prev.par_spread_bps, 2) if prev else None

        target_d = latest_d - datetime.timedelta(days=min_calendar_days)
        oldest_allowed = latest_d - datetime.timedelta(days=max_calendar_days)
        candidates = [
            o
            for o in valid[:-1]
            if oldest_allowed <= datetime.date.fromisoformat(o.trade_date) <= target_d
        ]
        if not candidates:
            return None
        ref = candidates[-1]
        if ref.par_spread_bps is None:
            return None
        return round(latest.par_spread_bps - ref.par_spread_bps, 2)

    def _build_entity_overview(
        self,
        ent: CdsEntityConfig,
        obs_list: List[CdsDailyObservation],
        as_of_date: Optional[str] = None,
        cdx_ig_bps: Optional[float] = None,
        cdx_hy_bps: Optional[float] = None,
        options_map: Optional[Dict[str, Any]] = None,
    ) -> CdsEntityOverview:
        opt_sym_cand = resolve_options_symbol_for_cds(ent.symbol)
        opt_rec = options_map.get(opt_sym_cand) if options_map else None

        valid = [o for o in obs_list if o.status == "valid" and o.par_spread_bps is not None]
        if not valid:
            return CdsEntityOverview(
                symbol=ent.symbol,
                name=ent.name,
                category=ent.category,
                subsector=ent.subsector,
                red_code=ent.red_code,
                color=ent.color,
                standard_coupon_bps=ent.standard_coupon_bps,
                options_symbol=opt_rec.symbol if opt_rec else None,
                options_iv_rank=opt_rec.iv_rank if opt_rec else None,
                options_skew_score=opt_rec.skew_score if opt_rec else None,
                options_raw_skew_vol=opt_rec.raw_put_skew_vol_points if opt_rec else None,
                options_atm_iv=opt_rec.atm_iv if opt_rec else None,
                pricing_method="unavailable",
                data_source="DTCC_CFTC_SDR" if ent.category == "benchmark" else "DTCC_SEC_SBSDR",
                status="unavailable",
                is_stale=False,
                stale_days=None,
                coverage_note=ent.coverage_note
                or "No qualifying 5Y senior USD CDS prints found in DTCC trade tape for selected range.",
            )

        latest = valid[-1]
        spreads = [o.par_spread_bps for o in valid if o.par_spread_bps is not None]
        total_trades = sum(o.trade_count for o in valid)
        spark = [
            CdsSparkPoint(trade_date=o.trade_date, par_spread_bps=o.par_spread_bps)
            for o in valid[-30:]
            if o.par_spread_bps is not None
        ]

        stale_days: Optional[int] = None
        is_stale = False
        if as_of_date and latest.trade_date:
            try:
                stale_days = max(
                    0,
                    (datetime.date.fromisoformat(as_of_date) - datetime.date.fromisoformat(latest.trade_date)).days,
                )
                is_stale = stale_days > settings.CDS_STALE_THRESHOLD_DAYS
            except ValueError:
                pass

        # Pull latest available 1Y / 3Y / 10Y credit curve points within trailing 14 calendar days of latest print
        latest_d = datetime.date.fromisoformat(latest.trade_date)
        recent_curve_obs = [
            o for o in valid if (latest_d - datetime.date.fromisoformat(o.trade_date)).days <= 14
        ]
        sp_1y = next((o.spread_1y_bps for o in reversed(recent_curve_obs) if o.spread_1y_bps is not None), None)
        sp_3y = next((o.spread_3y_bps for o in reversed(recent_curve_obs) if o.spread_3y_bps is not None), None)
        sp_10y = next((o.spread_10y_bps for o in reversed(recent_curve_obs) if o.spread_10y_bps is not None), None)
        slope_1s5s = (
            round(latest.par_spread_bps - sp_1y, 2)
            if (latest.par_spread_bps is not None and sp_1y is not None)
            else latest.slope_1s5s_bps
        )
        slope_5s10s = (
            round(sp_10y - latest.par_spread_bps, 2)
            if (latest.par_spread_bps is not None and sp_10y is not None)
            else latest.slope_5s10s_bps
        )
        is_curve_inverted = bool(
            (slope_1s5s is not None and slope_1s5s < -2.0)
            or (
                sp_3y is not None
                and latest.par_spread_bps is not None
                and sp_3y > latest.par_spread_bps + 2.0
            )
        )

        # Excess credit spread vs CDX.NA.IG / CDX.NA.HY benchmark basis
        vs_ig = (
            round(latest.par_spread_bps - cdx_ig_bps, 2)
            if (latest.par_spread_bps is not None and cdx_ig_bps is not None and ent.symbol != "CDX_IG")
            else None
        )
        vs_hy = (
            round(latest.par_spread_bps - cdx_hy_bps, 2)
            if (latest.par_spread_bps is not None and cdx_hy_bps is not None and ent.symbol != "CDX_HY")
            else None
        )

        # Piecewise Forward Hazard Rate Curve (0-1Y / 1-3Y / 3-5Y / 5-10Y)
        fwd_hazard = calculate_forward_hazard_curve(
            spread_1y_bps=sp_1y,
            spread_3y_bps=sp_3y,
            spread_5y_bps=latest.par_spread_bps,
            spread_10y_bps=sp_10y,
            recovery=latest.recovery_rate or settings.CDS_RECOVERY_RATE,
        )

        # Structural Merton Fair-Value CDS Benchmark (calibrated on issuer's median spread & equity ATM IV)
        merton_fair: Optional[float] = None
        merton_resid: Optional[float] = None
        merton_lev: Optional[float] = None
        if opt_rec and opt_rec.atm_iv and opt_rec.atm_iv > 0 and spreads and latest.risk_free_rate is not None:
            med_cds = statistics.median(spreads)
            # Use 52W mid-range IV if available as reference vol anchor, else current ATM IV
            ref_iv = (
                0.5 * (opt_rec.iv_52w_low + opt_rec.iv_52w_high)
                if (opt_rec.iv_52w_low and opt_rec.iv_52w_high and opt_rec.iv_52w_low > 0)
                else opt_rec.atm_iv
            )
            rf_val = latest.risk_free_rate
            rec_rate = latest.recovery_rate or settings.CDS_RECOVERY_RATE
            merton_lev = calibrate_merton_leverage(med_cds, ref_iv, risk_free_rate=rf_val, recovery=rec_rate)
            if merton_lev is not None:
                merton_fair = merton_fair_cds_bps(opt_rec.atm_iv, merton_lev, risk_free_rate=rf_val, recovery=rec_rate)
                if merton_fair is not None and latest.par_spread_bps is not None:
                    merton_resid = round(latest.par_spread_bps - merton_fair, 2)

        return CdsEntityOverview(
            symbol=ent.symbol,
            name=ent.name,
            category=ent.category,
            subsector=ent.subsector,
            red_code=latest.red_code or ent.red_code,
            color=ent.color,
            standard_coupon_bps=latest.standard_coupon_bps or ent.standard_coupon_bps,
            latest_date=latest.trade_date,
            par_spread_bps=latest.par_spread_bps,
            upfront_pct=latest.upfront_pct,
            implied_pd_5y_pct=latest.implied_pd_5y_pct,
            tenor_label=latest.tenor_label,
            maturity_date=latest.maturity_date,
            change_1d_bps=self._find_delta(valid, min_calendar_days=1, max_calendar_days=5),
            change_5d_bps=self._find_delta(valid, min_calendar_days=5, max_calendar_days=16),
            change_30d_bps=self._find_delta(valid, min_calendar_days=28, max_calendar_days=45),
            period_low_bps=round(min(spreads), 2) if spreads else None,
            period_high_bps=round(max(spreads), 2) if spreads else None,
            spread_1y_bps=sp_1y,
            spread_3y_bps=sp_3y,
            spread_10y_bps=sp_10y,
            slope_1s5s_bps=slope_1s5s,
            slope_5s10s_bps=slope_5s10s,
            is_curve_inverted=is_curve_inverted,
            spread_vs_ig_bps=vs_ig,
            spread_vs_hy_bps=vs_hy,
            options_symbol=opt_rec.symbol if opt_rec else None,
            options_iv_rank=opt_rec.iv_rank if opt_rec else None,
            options_skew_score=opt_rec.skew_score if opt_rec else None,
            options_raw_skew_vol=opt_rec.raw_put_skew_vol_points if opt_rec else None,
            options_atm_iv=opt_rec.atm_iv if opt_rec else None,
            forward_hazard_curve=fwd_hazard if fwd_hazard.get("points") else None,
            merton_fair_cds_bps=merton_fair,
            merton_residual_bps=merton_resid,
            merton_implied_leverage=merton_lev,
            active_days_count=len(valid),
            total_trades_count=total_trades,
            latest_trade_count=latest.trade_count,
            pricing_method=latest.pricing_method,
            data_source=latest.data_source,
            status="active" if len(valid) >= 3 else "sparse",
            is_stale=is_stale,
            stale_days=stale_days,
            coverage_note=ent.coverage_note,
            sparkline=spark,
        )

    def get_dashboard(self, db: Session, lookback_days: int = 365) -> CdsDashboardResponse:
        entities = load_cds_entity_configs()
        latest_db_date = get_latest_cds_date(db)

        start_date: Optional[str] = None
        if latest_db_date and lookback_days > 0:
            end_d = datetime.date.fromisoformat(latest_db_date)
            start_date = (end_d - datetime.timedelta(days=lookback_days)).isoformat()

        # Defer sample_trades_json on dashboard overview for fast response times
        observations = get_cds_observations(db, start_date=start_date, include_sample_trades=False)

        by_symbol: Dict[str, List[CdsDailyObservation]] = defaultdict(list)
        by_date: Dict[str, Dict[str, Any]] = {}
        total_prints = 0

        for obs in observations:
            by_symbol[obs.symbol].append(obs)
            if obs.status == "valid" and obs.par_spread_bps is not None:
                total_prints += obs.trade_count
                row = by_date.setdefault(obs.trade_date, {"date": obs.trade_date})
                row[obs.symbol] = obs.par_spread_bps

        sorted_dates = sorted(by_date.keys())
        as_of_date = sorted_dates[-1] if sorted_dates else latest_db_date

        # Resolve latest CDX.IG & CDX.HY spreads first so every issuer can compute excess basis
        cdx_ig_valid = [o for o in by_symbol.get("CDX_IG", []) if o.status == "valid" and o.par_spread_bps is not None]
        cdx_hy_valid = [o for o in by_symbol.get("CDX_HY", []) if o.status == "valid" and o.par_spread_bps is not None]
        latest_cdx_ig = cdx_ig_valid[-1].par_spread_bps if cdx_ig_valid else None
        latest_cdx_hy = cdx_hy_valid[-1].par_spread_bps if cdx_hy_valid else None

        # Load latest Options snapshot for lightweight cross-asset linkage (zero extra API calls)
        options_map: Dict[str, Any] = {}
        try:
            latest_opt_date = get_latest_valuation_date(db, exclude_mock=True)
            if latest_opt_date:
                for rec in get_records_for_date(db, latest_opt_date, exclude_mock=True):
                    if rec.status == "valid":
                        options_map[rec.symbol.upper()] = rec
        except SQLAlchemyError as e:
            logger.debug("Cross-asset options lookup skipped on CDS dashboard: %s", type(e).__name__)

        overviews = [
            self._build_entity_overview(
                ent,
                by_symbol.get(ent.symbol, []),
                as_of_date=as_of_date,
                cdx_ig_bps=latest_cdx_ig,
                cdx_hy_bps=latest_cdx_hy,
                options_map=options_map,
            )
            for ent in entities
        ]

        # Build historical excess basis series (issuer spread minus CDX.NA.IG on each date)
        basis_series: List[Dict[str, Any]] = []
        last_ig: Optional[float] = None
        for d in sorted_dates:
            row = by_date[d]
            if isinstance(row.get("CDX_IG"), (int, float)):
                last_ig = float(row["CDX_IG"])
            if last_ig is None:
                continue
            b_row: Dict[str, Any] = {"date": d}
            has_val = False
            for sym_k, val in row.items():
                if sym_k in ("date", "CDX_IG") or not isinstance(val, (int, float)):
                    continue
                b_row[sym_k] = round(float(val) - last_ig, 2)
                has_val = True
            if has_val:
                basis_series.append(b_row)

        # Summary calculations (prefer non-stale Big Tech spreads for current cross-sectional median)
        big_tech_items = [e for e in overviews if e.category == "big_tech"]
        big_tech_fresh = [
            e.par_spread_bps for e in big_tech_items if e.par_spread_bps is not None and not e.is_stale
        ]
        big_tech_all = [e.par_spread_bps for e in big_tech_items if e.par_spread_bps is not None]
        big_tech_spreads_for_median = big_tech_fresh

        neocloud_items = [e for e in overviews if e.category == "neocloud"]
        neocloud_active = [e for e in neocloud_items if e.par_spread_bps is not None]
        neocloud_leader = (
            max(neocloud_active, key=lambda x: x.par_spread_bps or -1.0)
            if neocloud_active
            else None
        )

        non_bench_movers = [
            e
            for e in overviews
            if e.category != "benchmark" and e.change_30d_bps is not None
        ]
        widest_mover = (
            max(non_bench_movers, key=lambda x: x.change_30d_bps or -99999.0)
            if non_bench_movers
            else None
        )

        cdx_ig = next((e.par_spread_bps for e in overviews if e.symbol == "CDX_IG"), None)
        cdx_hy = next((e.par_spread_bps for e in overviews if e.symbol == "CDX_HY"), None)

        summary = CdsDashboardSummary(
            big_tech_median_bps=round(statistics.median(big_tech_spreads_for_median), 1)
            if big_tech_spreads_for_median
            else None,
            big_tech_active_count=len(big_tech_all),
            big_tech_total_count=len(big_tech_items),
            neocloud_leader_symbol=neocloud_leader.symbol if neocloud_leader else None,
            neocloud_leader_bps=neocloud_leader.par_spread_bps if neocloud_leader else None,
            neocloud_active_count=len(neocloud_active),
            neocloud_total_count=len(neocloud_items),
            widest_mover_symbol=widest_mover.symbol if widest_mover else None,
            widest_mover_30d_bps=widest_mover.change_30d_bps if widest_mover else None,
            cdx_ig_bps=cdx_ig,
            cdx_hy_bps=cdx_hy,
            total_trade_prints=total_prints,
        )

        series = [by_date[d] for d in sorted_dates]

        status_msg: Optional[str] = None
        if not observations:
            status_msg = (
                "No DTCC CDS trade data cached yet. Click 'SYNC DTCC TAPE' to fetch official "
                "SEC SBSDR & CFTC daily credit trade reports."
            )

        return CdsDashboardResponse(
            metadata=CdsMetadata(recovery_rate=settings.CDS_RECOVERY_RATE,anchor_max_age_days=settings.CDS_ANCHOR_MAX_AGE_DAYS),
            as_of_date=as_of_date,
            date_range_start=sorted_dates[0] if sorted_dates else None,
            date_range_end=as_of_date,
            lookback_days=lookback_days,
            summary=summary,
            entities=overviews,
            series=series,
            basis_series=basis_series,
            status_message=status_msg,
        )

    def get_entity_history(
        self, db: Session, symbol: str, lookback_days: int = 365
    ) -> Optional[CdsEntityHistoryResponse]:
        sym_upper = symbol.upper()
        entities = load_cds_entity_configs()
        ent = next((e for e in entities if e.symbol == sym_upper), None)
        if not ent:
            return None

        latest_db_date = get_latest_cds_date(db)
        start_date: Optional[str] = None
        if latest_db_date and lookback_days > 0:
            end_d = datetime.date.fromisoformat(latest_db_date)
            start_date = (end_d - datetime.timedelta(days=lookback_days)).isoformat()

        history = get_cds_observations(db, start_date=start_date, symbol=sym_upper, include_sample_trades=True)
        ig_hist = get_cds_observations(db, start_date=start_date, symbol="CDX_IG", include_sample_trades=False)
        hy_hist = get_cds_observations(db, start_date=start_date, symbol="CDX_HY", include_sample_trades=False)
        latest_ig = next((o.par_spread_bps for o in reversed(ig_hist) if o.par_spread_bps is not None), None)
        latest_hy = next((o.par_spread_bps for o in reversed(hy_hist) if o.par_spread_bps is not None), None)

        options_map: Dict[str, Any] = {}
        try:
            latest_opt_date = get_latest_valuation_date(db, exclude_mock=True)
            if latest_opt_date:
                opt_sym = resolve_options_symbol_for_cds(sym_upper)
                for rec in get_records_for_date(db, latest_opt_date, exclude_mock=True):
                    if rec.symbol.upper() == opt_sym and rec.status == "valid":
                        options_map[opt_sym] = rec
                        break
        except SQLAlchemyError as e:
            logger.debug("get_entity_history_failed: %s", type(e).__name__)

        overview = self._build_entity_overview(
            ent,
            history,
            as_of_date=latest_db_date,
            cdx_ig_bps=latest_ig,
            cdx_hy_bps=latest_hy,
            options_map=options_map,
        )

        msg: Optional[str] = None
        if not history:
            msg = ent.coverage_note or (
                f"No qualifying DTCC 5Y CDS trade prints recorded for {ent.name} ({ent.symbol})."
            )

        return CdsEntityHistoryResponse(
            entity=overview,
            history=history,
            message=msg,
        )


cds_service = CdsService()
