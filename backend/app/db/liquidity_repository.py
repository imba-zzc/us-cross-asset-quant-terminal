from __future__ import annotations
import datetime
import json
from typing import Dict, List, Optional, Sequence
from sqlalchemy import func
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from .models import MacroLiquidityRecordDB
from ..models.liquidity import LiquidityRawPoint
import logging

logger = logging.getLogger(__name__)


def upsert_liquidity_points(db: Session, points: Sequence[LiquidityRawPoint]) -> int:
    """
    Bulk-upserts normalized macro liquidity observations into `macro_liquidity_records`.
    Uses SQLite ON CONFLICT DO UPDATE when bound to SQLite for fast idempotent syncs.
    """
    if not points:
        return 0

    # Deduplicate in memory by (series_id, obs_date) keeping latest item
    dedup: Dict[tuple, LiquidityRawPoint] = {}
    for pt in points:
        if not pt.series_id or not pt.obs_date:
            continue
        dedup[(pt.series_id, pt.obs_date)] = pt

    if not dedup:
        return 0

    now = datetime.datetime.now(datetime.timezone.utc)
    rows = [
        {
            "series_id": pt.series_id,
            "obs_date": pt.obs_date,
            "value": float(pt.value) if pt.value is not None else None,
            "meta_json": json.dumps(pt.meta, ensure_ascii=False) if pt.meta else None,
            "source": pt.source,
            "updated_at": now,
        }
        for pt in dedup.values()
    ]

    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "sqlite":
        batch_size = 500
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            stmt = sqlite_insert(MacroLiquidityRecordDB).values(batch)
            stmt = stmt.on_conflict_do_update(
                index_elements=["series_id", "obs_date"],
                set_={
                    "value": stmt.excluded.value,
                    "meta_json": stmt.excluded.meta_json,
                    "source": stmt.excluded.source,
                    "updated_at": stmt.excluded.updated_at,
                },
            )
            db.execute(stmt)
        db.commit()
        return len(rows)

    # Generic SQLAlchemy fallback
    saved = 0
    for r in rows:
        existing = (
            db.query(MacroLiquidityRecordDB)
            .filter(
                MacroLiquidityRecordDB.series_id == r["series_id"],
                MacroLiquidityRecordDB.obs_date == r["obs_date"],
            )
            .first()
        )
        if existing:
            existing.value = r["value"]
            existing.meta_json = r["meta_json"]
            existing.source = r["source"]
            existing.updated_at = r["updated_at"]
        else:
            db.add(MacroLiquidityRecordDB(**r))
        saved += 1
    db.commit()
    return saved


def _row_to_point(row: MacroLiquidityRecordDB) -> LiquidityRawPoint:
    meta: Dict = {}
    if row.meta_json:
        try:
            parsed = json.loads(row.meta_json)
            if isinstance(parsed, dict):
                meta = parsed
            else:
                raise ValueError("invalid_metadata")
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            logger.warning("row_to_point_failed: %s", type(e).__name__)
            meta = {"warnings": ["unreadable_liquidity_metadata"]}
    return LiquidityRawPoint(
        series_id=row.series_id,
        obs_date=row.obs_date,
        value=row.value,
        meta=meta,
        source=row.source,
    )


def get_liquidity_series_map(
    db: Session,
    series_ids: Optional[Sequence[str]] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, List[LiquidityRawPoint]]:
    """Returns date-ascending lists of observations keyed by `series_id`."""
    q = db.query(MacroLiquidityRecordDB)
    if series_ids:
        q = q.filter(MacroLiquidityRecordDB.series_id.in_(list(series_ids)))
    if start_date:
        q = q.filter(MacroLiquidityRecordDB.obs_date >= start_date)
    if end_date:
        q = q.filter(MacroLiquidityRecordDB.obs_date <= end_date)
    q = q.order_by(MacroLiquidityRecordDB.series_id.asc(), MacroLiquidityRecordDB.obs_date.asc())

    grouped: Dict[str, List[LiquidityRawPoint]] = {}
    for row in q.all():
        grouped.setdefault(row.series_id, []).append(_row_to_point(row))
    return grouped


def get_liquidity_latest_updated_at(db: Session) -> Optional[str]:
    val = db.query(func.max(MacroLiquidityRecordDB.updated_at)).scalar()
    if val is None:
        return None
    if isinstance(val, datetime.datetime):
        if val.tzinfo is None:
            val = val.replace(tzinfo=datetime.timezone.utc)
        return val.isoformat()
    return str(val)


def get_liquidity_latest_obs_date(db: Session) -> Optional[str]:
    return db.query(func.max(MacroLiquidityRecordDB.obs_date)).scalar()


def get_liquidity_series_counts(db: Session) -> Dict[str, int]:
    rows = (
        db.query(MacroLiquidityRecordDB.series_id, func.count(MacroLiquidityRecordDB.id))
        .group_by(MacroLiquidityRecordDB.series_id)
        .all()
    )
    return {str(sid): int(cnt) for sid, cnt in rows}
