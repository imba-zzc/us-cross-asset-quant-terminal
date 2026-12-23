from __future__ import annotations
import datetime
import json
import logging
from collections import defaultdict
from typing import List, Optional, Dict, Tuple
from sqlalchemy.orm import Session, defer
from sqlalchemy import desc
from .models import CdsSpreadRecordDB
from ..models.cds import CdsDailyObservation, CdsSampleTrade

logger = logging.getLogger(__name__)


def cds_obs_to_db(obs: CdsDailyObservation) -> CdsSpreadRecordDB:
    return CdsSpreadRecordDB(
        direct_anchor_bps=obs.direct_anchor_bps,
        resolution_json=obs.model_dump_json(include={"anchor_date", "anchor_age_days", "anchor_bps", "confidence", "directions"}),
        symbol=obs.symbol,
        entity_name=obs.entity_name,
        category=obs.category,
        trade_date=obs.trade_date,
        par_spread_bps=obs.par_spread_bps,
        spread_min_bps=obs.spread_min_bps,
        spread_max_bps=obs.spread_max_bps,
        upfront_pct=obs.upfront_pct,
        standard_coupon_bps=obs.standard_coupon_bps,
        implied_pd_5y_pct=obs.implied_pd_5y_pct,
        tenor_label=obs.tenor_label,
        maturity_date=obs.maturity_date,
        tenor_years=obs.tenor_years,
        spread_1y_bps=obs.spread_1y_bps,
        spread_3y_bps=obs.spread_3y_bps,
        spread_10y_bps=obs.spread_10y_bps,
        slope_1s5s_bps=obs.slope_1s5s_bps,
        slope_5s10s_bps=obs.slope_5s10s_bps,
        trade_count=obs.trade_count,
        direct_spread_count=obs.direct_spread_count,
        upfront_implied_count=obs.upfront_implied_count,
        pricing_method=obs.pricing_method,
        risk_free_rate=obs.risk_free_rate,
        rate_source=obs.rate_source,
        recovery_rate=obs.recovery_rate,
        red_code=obs.red_code,
        data_source=obs.data_source,
        status=obs.status,
        warnings=json.dumps(obs.warnings),
        sample_trades_json=json.dumps([t.model_dump() for t in obs.sample_trades]),
    )


def db_to_cds_obs(row: CdsSpreadRecordDB, include_sample_trades: bool = True) -> CdsDailyObservation:
    warnings: List[str] = []
    if row.warnings:
        try:
            warnings = json.loads(row.warnings)
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            warnings = ["unreadable_cds_warnings"]
            logger.debug("Could not parse CDS warnings for %s %s: %s", row.symbol, row.trade_date, type(e).__name__)

    samples: List[CdsSampleTrade] = []
    if include_sample_trades and row.sample_trades_json:
        try:
            raw_list = json.loads(row.sample_trades_json)
            samples = [CdsSampleTrade.model_validate(item) for item in raw_list]
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            warnings.append("unreadable_cds_trades")
            logger.debug("Could not parse CDS sample_trades for %s %s: %s", row.symbol, row.trade_date, type(e).__name__)

    return CdsDailyObservation(
        **json.loads(row.resolution_json or "{}"),
        direct_anchor_bps=row.direct_anchor_bps,
        symbol=row.symbol,
        entity_name=row.entity_name,
        category=row.category,  # type: ignore[arg-type]
        trade_date=row.trade_date,
        par_spread_bps=row.par_spread_bps,
        spread_min_bps=row.spread_min_bps,
        spread_max_bps=row.spread_max_bps,
        upfront_pct=row.upfront_pct,
        standard_coupon_bps=row.standard_coupon_bps,
        implied_pd_5y_pct=row.implied_pd_5y_pct,
        tenor_label=row.tenor_label or "5Y",
        maturity_date=row.maturity_date,
        tenor_years=row.tenor_years,
        spread_1y_bps=getattr(row, "spread_1y_bps", None),
        spread_3y_bps=getattr(row, "spread_3y_bps", None),
        spread_10y_bps=getattr(row, "spread_10y_bps", None),
        slope_1s5s_bps=getattr(row, "slope_1s5s_bps", None),
        slope_5s10s_bps=getattr(row, "slope_5s10s_bps", None),
        trade_count=row.trade_count or 0,
        direct_spread_count=row.direct_spread_count or 0,
        upfront_implied_count=row.upfront_implied_count or 0,
        pricing_method=row.pricing_method or "unavailable",
        risk_free_rate=row.risk_free_rate,
        rate_source=row.rate_source,
        recovery_rate=row.recovery_rate if row.recovery_rate is not None else 0.40,
        red_code=row.red_code,
        data_source=row.data_source or "DTCC_SEC_SBSDR",
        status=row.status or "valid",
        warnings=warnings,
        sample_trades=samples,
    )


def upsert_cds_observations(db: Session, observations: List[CdsDailyObservation], tapes=None) -> None:
    if not observations:
        return
    for obs in observations:
        existing = (
            db.query(CdsSpreadRecordDB)
            .filter_by(symbol=obs.symbol, trade_date=obs.trade_date)
            .first()
        )
        db_item = cds_obs_to_db(obs)
        if tapes:
            (existing or db_item).tape_json = tapes.get((obs.symbol, obs.trade_date))
        if existing:
            existing.direct_anchor_bps = db_item.direct_anchor_bps
            existing.resolution_json = db_item.resolution_json
            existing.entity_name = db_item.entity_name
            existing.category = db_item.category
            existing.par_spread_bps = db_item.par_spread_bps
            existing.spread_min_bps = db_item.spread_min_bps
            existing.spread_max_bps = db_item.spread_max_bps
            existing.upfront_pct = db_item.upfront_pct
            existing.standard_coupon_bps = db_item.standard_coupon_bps
            existing.implied_pd_5y_pct = db_item.implied_pd_5y_pct
            existing.tenor_label = db_item.tenor_label
            existing.maturity_date = db_item.maturity_date
            existing.tenor_years = db_item.tenor_years
            existing.spread_1y_bps = db_item.spread_1y_bps
            existing.spread_3y_bps = db_item.spread_3y_bps
            existing.spread_10y_bps = db_item.spread_10y_bps
            existing.slope_1s5s_bps = db_item.slope_1s5s_bps
            existing.slope_5s10s_bps = db_item.slope_5s10s_bps
            existing.trade_count = db_item.trade_count
            existing.direct_spread_count = db_item.direct_spread_count
            existing.upfront_implied_count = db_item.upfront_implied_count
            existing.pricing_method = db_item.pricing_method
            existing.risk_free_rate = db_item.risk_free_rate
            existing.rate_source = db_item.rate_source
            existing.recovery_rate = db_item.recovery_rate
            existing.red_code = db_item.red_code
            existing.data_source = db_item.data_source
            existing.status = db_item.status
            existing.warnings = db_item.warnings
            existing.sample_trades_json = db_item.sample_trades_json
        else:
            db.add(db_item)
    db.commit()


def get_cds_observations(
    db: Session,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    symbol: Optional[str] = None,
    include_sample_trades: bool = True,
) -> List[CdsDailyObservation]:
    q = db.query(CdsSpreadRecordDB)
    if not include_sample_trades:
        q = q.options(defer(CdsSpreadRecordDB.sample_trades_json))
    if symbol:
        q = q.filter(CdsSpreadRecordDB.symbol == symbol.upper())
    if start_date:
        q = q.filter(CdsSpreadRecordDB.trade_date >= start_date)
    if end_date:
        q = q.filter(CdsSpreadRecordDB.trade_date <= end_date)
    rows = q.order_by(CdsSpreadRecordDB.trade_date.asc(), CdsSpreadRecordDB.symbol.asc()).all()
    return [db_to_cds_obs(r, include_sample_trades=include_sample_trades) for r in rows]


def get_latest_cds_date(db: Session) -> Optional[str]:
    row = (
        db.query(CdsSpreadRecordDB.trade_date)
        .filter(CdsSpreadRecordDB.status == "valid")
        .order_by(desc(CdsSpreadRecordDB.trade_date))
        .first()
    )
    return row[0] if row else None


def get_distinct_cds_dates(db: Session) -> List[str]:
    rows = (
        db.query(CdsSpreadRecordDB.trade_date)
        .distinct()
        .order_by(CdsSpreadRecordDB.trade_date.asc())
        .all()
    )
    return [r[0] for r in rows]


def get_historical_direct_spread_anchors(
    db: Session,
) -> Dict[str, List[Tuple[datetime.date, float]]]:
    """
    Returns historical direct-spread observations from SQLite for cross-window UFRO
    sign disambiguation during incremental DTCC refreshes.
    """
    rows = (
        db.query(
            CdsSpreadRecordDB.symbol,
            CdsSpreadRecordDB.trade_date,
            CdsSpreadRecordDB.direct_anchor_bps,
        )
        .filter(
            CdsSpreadRecordDB.status == "valid",
            CdsSpreadRecordDB.direct_anchor_bps.isnot(None),
        )
        .order_by(CdsSpreadRecordDB.trade_date.asc())
        .all()
    )
    anchors: Dict[str, List[Tuple[datetime.date, float]]] = defaultdict(list)
    for sym, td_str, bps in rows:
        try:
            anchors[sym].append((datetime.date.fromisoformat(td_str), float(bps)))
        except ValueError:
            continue
    return dict(anchors)
