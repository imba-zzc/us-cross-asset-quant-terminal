from __future__ import annotations
import datetime
import json
from typing import Any, Dict, List, Optional, Sequence
from sqlalchemy import func
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from .models import (
    CftcPositioningRecordDB,
    CtaPositioningRecordDB,
    CtaReferenceSnapshotDB,
)
import logging

logger = logging.getLogger(__name__)


def upsert_cftc_records(db: Session, rows: Sequence[Dict[str, Any]]) -> int:
    """Idempotently bulk-upsert CFTC weekly COT positioning observations."""
    if not rows:
        return 0
    now = datetime.datetime.now(datetime.timezone.utc)
    count = 0
    batch_size = 250
    for i in range(0, len(rows), batch_size):
        batch = []
        for r in rows[i : i + batch_size]:
            item = dict(r)
            item["updated_at"] = now
            batch.append(item)

        stmt = sqlite_insert(CftcPositioningRecordDB).values(batch)
        update_cols = {
            c.name: getattr(stmt.excluded, c.name)
            for c in CftcPositioningRecordDB.__table__.columns
            if c.name not in ("id", "symbol", "report_mode", "report_date")
        }
        stmt = stmt.on_conflict_do_update(
            index_elements=["symbol", "report_mode", "report_date"],
            set_=update_cols,
        )
        db.execute(stmt)
        count += len(batch)
    db.commit()
    return count


def upsert_cta_records(db: Session, rows: Sequence[Dict[str, Any]]) -> int:
    """Idempotently bulk-upsert daily & live systematic CTA positioning observations."""
    if not rows:
        return 0
    now = datetime.datetime.now(datetime.timezone.utc)
    count = 0
    batch_size = 300
    for i in range(0, len(rows), batch_size):
        batch = []
        for r in rows[i : i + batch_size]:
            item = dict(r)
            item["updated_at"] = now
            batch.append(item)

        stmt = sqlite_insert(CtaPositioningRecordDB).values(batch)
        update_cols = {
            c.name: getattr(stmt.excluded, c.name)
            for c in CtaPositioningRecordDB.__table__.columns
            if c.name not in ("id", "symbol", "obs_date")
        }
        stmt = stmt.on_conflict_do_update(
            index_elements=["symbol", "obs_date"],
            set_=update_cols,
        )
        db.execute(stmt)
        count += len(batch)
    db.commit()
    return count


def upsert_cta_reference_snapshot(
    db: Session,
    snapshot_type: str,
    as_of_date: str,
    payload: Any,
    source_url: Optional[str] = None,
) -> None:
    now = datetime.datetime.now(datetime.timezone.utc)
    payload_str = json.dumps(payload, ensure_ascii=False)
    stmt = sqlite_insert(CtaReferenceSnapshotDB).values(
        snapshot_type=snapshot_type,
        as_of_date=as_of_date,
        payload_json=payload_str,
        source_url=source_url,
        updated_at=now,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["snapshot_type", "as_of_date"],
        set_={
            "payload_json": stmt.excluded.payload_json,
            "source_url": stmt.excluded.source_url,
            "updated_at": stmt.excluded.updated_at,
        },
    )
    db.execute(stmt)
    db.commit()


def get_latest_cftc_date(db: Session, report_mode: str = "futures_only") -> Optional[str]:
    return (
        db.query(func.max(CftcPositioningRecordDB.report_date))
        .filter(CftcPositioningRecordDB.report_mode == report_mode)
        .scalar()
    )


def get_latest_cta_date(db: Session) -> Optional[str]:
    return db.query(func.max(CtaPositioningRecordDB.obs_date)).scalar()


def get_last_positioning_sync_time(db: Session) -> Optional[str]:
    dt_cta = db.query(func.max(CtaPositioningRecordDB.updated_at)).scalar()
    dt_cftc = db.query(func.max(CftcPositioningRecordDB.updated_at)).scalar()
    candidates = [d for d in (dt_cta, dt_cftc) if d is not None]
    if not candidates:
        return None
    latest = max(candidates)
    if latest.tzinfo is None:
        latest = latest.replace(tzinfo=datetime.timezone.utc)
    return latest.isoformat()


def get_cftc_series_map(
    db: Session,
    report_mode: str = "futures_only",
    start_date: Optional[str] = None,
    symbols: Optional[Sequence[str]] = None,
) -> Dict[str, List[CftcPositioningRecordDB]]:
    q = db.query(CftcPositioningRecordDB).filter(
        CftcPositioningRecordDB.report_mode == report_mode
    )
    if start_date:
        q = q.filter(CftcPositioningRecordDB.report_date >= start_date)
    if symbols:
        q = q.filter(CftcPositioningRecordDB.symbol.in_(list(symbols)))
    q = q.order_by(CftcPositioningRecordDB.symbol.asc(), CftcPositioningRecordDB.report_date.asc())
    out: Dict[str, List[CftcPositioningRecordDB]] = {}
    for row in q.all():
        out.setdefault(row.symbol, []).append(row)
    return out


def get_cta_series_map(
    db: Session,
    start_date: Optional[str] = None,
    symbols: Optional[Sequence[str]] = None,
) -> Dict[str, List[CtaPositioningRecordDB]]:
    q = db.query(CtaPositioningRecordDB)
    if start_date:
        q = q.filter(CtaPositioningRecordDB.obs_date >= start_date)
    if symbols:
        q = q.filter(CtaPositioningRecordDB.symbol.in_(list(symbols)))
    q = q.order_by(CtaPositioningRecordDB.symbol.asc(), CtaPositioningRecordDB.obs_date.asc())
    out: Dict[str, List[CtaPositioningRecordDB]] = {}
    for row in q.all():
        out.setdefault(row.symbol, []).append(row)
    return out


def get_latest_cta_reference_snapshot(
    db: Session,
    snapshot_type: str,
) -> Optional[Dict[str, Any]]:
    row = (
        db.query(CtaReferenceSnapshotDB)
        .filter(CtaReferenceSnapshotDB.snapshot_type == snapshot_type)
        .order_by(CtaReferenceSnapshotDB.as_of_date.desc(), CtaReferenceSnapshotDB.updated_at.desc())
        .first()
    )
    if not row:
        return None
    try:
        payload = json.loads(row.payload_json)
    except (ValueError, TypeError, KeyError, AttributeError) as e:
        logger.debug("get_latest_cta_reference_snapshot_failed: %s", type(e).__name__)
        payload = None
    return {
        "as_of_date": row.as_of_date,
        "payload": payload,
        "source_url": row.source_url,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
