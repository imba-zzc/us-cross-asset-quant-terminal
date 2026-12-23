from __future__ import annotations
import datetime
from typing import Literal, List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..db.models import EventAnnotationDB
from ..services.analytics_service import (
    get_cross_asset_divergence,
    get_custom_signal_backtest,
    get_data_health_report,
    get_dispersion_and_correlation,
    get_market_breadth_and_sectors,
    get_matrix_trajectories,
    get_peer_comparison,
    get_regime_backtest,
    get_tri_pillar_overview,
)
from ..services.notification_service import (
    build_daily_eod_brief,
    build_quant_tearsheet_html,
    build_quant_tearsheet_markdown,
    dispatch_post_sync_notifications,
    generate_grounded_ai_brief,
    send_webhook_notification,
    send_desktop_notification,
)

router = APIRouter(tags=["Quantitative Analytics"])

DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"


@router.get("/analytics/cross-asset")
def cross_asset_divergence(
    lookback_days: int = Query(180, ge=0, le=730),
    symbol: Optional[str] = Query(None, max_length=16),
    as_of_date: Optional[datetime.date] = None,
    db: Session = Depends(get_db),
):
    return get_cross_asset_divergence(
        db, lookback_days=lookback_days, focus_symbol=symbol,
        as_of_date=as_of_date.isoformat() if as_of_date else None,
    )


@router.get("/analytics/trajectories")
def matrix_trajectories(
    as_of_date: Optional[str] = Query(None, pattern=DATE_PATTERN),
    days: int = Query(20, ge=2, le=60),
    symbols: Optional[str] = Query(None, description="Optional comma-separated ticker list"),
    db: Session = Depends(get_db),
):
    sym_list = [s.strip().upper() for s in symbols.split(",") if s.strip()] if symbols else None
    return get_matrix_trajectories(db, as_of_date=as_of_date, days=days, symbols=sym_list)


@router.get("/analytics/breadth")
def market_breadth(
    lookback_days: int = Query(365, ge=0, le=730),
    as_of_date: Optional[datetime.date] = None,
    db: Session = Depends(get_db),
):
    return get_market_breadth_and_sectors(db, lookback_days=lookback_days, as_of_date=as_of_date.isoformat() if as_of_date else None)


@router.get("/analytics/compare")
def peer_comparison(
    symbols: str = Query(..., description="Comma-separated ticker list (up to 8 symbols)"),
    lookback_days: int = Query(180, ge=0, le=730),
    db: Session = Depends(get_db),
):
    sym_list = [s.strip().upper() for s in symbols.split(",") if s.strip()]
    if not sym_list:
        raise HTTPException(status_code=400, detail="Provide at least one symbol.")
    return get_peer_comparison(db, symbols=sym_list, lookback_days=lookback_days)


@router.get("/analytics/backtest")
def regime_backtest(
    symbol: Optional[str] = Query(None, max_length=16, description="Specific ticker or ALL"),
    horizons: str = Query("5,10,20", description="Comma-separated trading-day horizons"),
    lookback_days: int = Query(0, ge=0, le=730),
    cooldown_days: int = Query(0, ge=0, le=60),
    transitions_only: bool = Query(False),
    as_of_date: Optional[datetime.date] = Query(None),
    liquidity_filter: str = Query("all", description="all | loose_normal | caution_stress"),
    db: Session = Depends(get_db),
):
    parsed_horizons: List[int] = []
    for part in horizons.split(","):
        p = part.strip()
        if p.isdigit():
            v = int(p)
            if 1 <= v <= 60:
                parsed_horizons.append(v)
    if not parsed_horizons:
        parsed_horizons = [5, 10, 20]
    return get_regime_backtest(
        db,
        symbol=symbol,
        horizons=parsed_horizons,
        lookback_days=lookback_days,
        cooldown_days=cooldown_days,
        transitions_only=transitions_only,
        liquidity_filter=liquidity_filter,
        as_of_date=as_of_date.isoformat() if as_of_date else None,
    )


@router.get("/analytics/backtest/custom")
def custom_signal_backtest(
    symbol: Optional[str] = Query(None, max_length=16),
    horizon: int = Query(10, ge=1, le=60),
    direction: Literal["long", "short"] = Query("long"),
    min_skew_score: Optional[float] = Query(None, ge=0, le=100),
    max_skew_score: Optional[float] = Query(None, ge=0, le=100),
    min_iv_rank: Optional[float] = Query(None, ge=0, le=100),
    max_iv_rank: Optional[float] = Query(None, ge=0, le=100),
    min_vrp: Optional[float] = Query(None, ge=-100, le=100),
    max_vrp: Optional[float] = Query(None, ge=-100, le=100),
    min_term_slope: Optional[float] = Query(None, ge=-100, le=100),
    max_term_slope: Optional[float] = Query(None, ge=-100, le=100),
    cooldown_days: int = Query(5, ge=0, le=60),
    liquidity_filter: str = Query("all"),
    as_of_date: Optional[datetime.date] = Query(None),
    lookback_days: int = Query(0, ge=0, le=730),
    db: Session = Depends(get_db),
):
    return get_custom_signal_backtest(
        db,
        symbol=symbol,
        horizon=horizon,
        direction=direction,
        min_skew_score=min_skew_score,
        max_skew_score=max_skew_score,
        min_iv_rank=min_iv_rank,
        max_iv_rank=max_iv_rank,
        min_vrp=min_vrp,
        max_vrp=max_vrp,
        min_term_slope=min_term_slope,
        max_term_slope=max_term_slope,
        cooldown_days=cooldown_days,
        liquidity_filter=liquidity_filter,
        as_of_date=as_of_date.isoformat() if as_of_date else None,
        lookback_days=lookback_days,
    )


@router.get("/analytics/tri-pillar")
def tri_pillar_overview(
    lookback_days: int = Query(365, ge=0, le=730),
    as_of_date: Optional[datetime.date] = None,
    db: Session = Depends(get_db),
):
    return get_tri_pillar_overview(db, lookback_days=lookback_days, as_of_date=as_of_date.isoformat() if as_of_date else None)


@router.get("/analytics/dispersion")
def dispersion_and_correlation(
    lookback_days: int = Query(180, ge=0, le=730),
    db: Session = Depends(get_db),
):
    return get_dispersion_and_correlation(db, lookback_days=lookback_days)


@router.get("/reports/tearsheet")
def export_quant_tearsheet(
    format: str = Query("markdown", description="markdown | html"),
    lang: str = Query("zh", description="zh | en"),
    db: Session = Depends(get_db),
):
    if format.lower() == "html":
        return HTMLResponse(content=build_quant_tearsheet_html(db, lang=lang))
    md = build_quant_tearsheet_markdown(db, lang=lang)
    return PlainTextResponse(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="daily_quant_tearsheet.md"'},
    )


@router.post("/reports/ai-summary")
def ai_grounded_summary(
    lang: str = Query("zh", description="zh | en"),
    db: Session = Depends(get_db),
):
    return generate_grounded_ai_brief(db, lang=lang)


@router.get("/analytics/data-health")
def data_health(db: Session = Depends(get_db), x_uqt_research: str = Header("")):
    return get_data_health_report(db, research=x_uqt_research == "1")


# --- Custom Chart Event Annotations CRUD ---

class AnnotationCreateRequest(BaseModel):
    event_date: str = Field(..., pattern=DATE_PATTERN)
    scope: str = Field(default="global", min_length=1, max_length=32)
    label: str = Field(..., min_length=1, max_length=120)
    category: str = Field(default="macro", max_length=32)
    color: str = Field(default="#f59e0b", max_length=16)
    notes: Optional[str] = Field(default=None, max_length=500)


def _serialize_annotation(row: EventAnnotationDB) -> dict:
    return {
        "id": row.id,
        "event_date": row.event_date,
        "scope": row.scope,
        "label": row.label,
        "category": row.category,
        "color": row.color,
        "notes": row.notes,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/annotations")
def list_annotations(
    scope: Optional[str] = Query(None, max_length=32),
    include_global: bool = Query(True),
    db: Session = Depends(get_db),
):
    q = db.query(EventAnnotationDB)
    if scope:
        norm_scope = scope.strip()
        upper_scope = norm_scope.upper()
        lower_scope = norm_scope.lower()
        target_scopes = {norm_scope, upper_scope, lower_scope}
        if include_global:
            target_scopes.add("global")
        q = q.filter(EventAnnotationDB.scope.in_(list(target_scopes)))
    rows = q.order_by(EventAnnotationDB.event_date.asc(), EventAnnotationDB.id.asc()).all()
    return {"items": [_serialize_annotation(r) for r in rows]}


@router.post("/annotations")
def create_annotation(req: AnnotationCreateRequest, db: Session = Depends(get_db)):
    try:
        datetime.date.fromisoformat(req.event_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid event_date.")

    clean_scope = req.scope.strip()
    if clean_scope.lower() in ("global", "options", "cds"):
        clean_scope = clean_scope.lower()
    else:
        clean_scope = clean_scope.upper()

    row = EventAnnotationDB(
        event_date=req.event_date,
        scope=clean_scope,
        label=req.label.strip(),
        category=req.category.strip().lower(),
        color=req.color.strip(),
        notes=req.notes.strip() if req.notes else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize_annotation(row)


@router.delete("/annotations/{annotation_id}")
def delete_annotation(annotation_id: int, db: Session = Depends(get_db)):
    row = db.query(EventAnnotationDB).filter(EventAnnotationDB.id == annotation_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Annotation not found.")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": annotation_id}


# --- Daily EOD Brief & Post-Sync Notifications ---

class TestNotificationRequest(BaseModel):
    channel: str = Field(default="all", description="webhook | desktop | all")
    webhook_url: Optional[str] = Field(default=None, max_length=500)
    webhook_format: Optional[str] = Field(default=None, max_length=24)


@router.get("/notifications/brief")
def get_daily_brief(db: Session = Depends(get_db)):
    return build_daily_eod_brief(db)


@router.post("/notifications/test")
def test_notification(req: Optional[TestNotificationRequest] = None, db: Session = Depends(get_db)):
    channel = (req.channel if req else "all").lower()
    brief = build_daily_eod_brief(db)
    deliveries = []
    if channel in ("all", "webhook"):
        deliveries.append(
            send_webhook_notification(
                brief,
                webhook_url=req.webhook_url if req else None,
                webhook_format=req.webhook_format if req else None,
            )
        )
    if channel in ("all", "desktop"):
        c = brief["counts"]
        deliveries.append(
            send_desktop_notification(
                "US Cross-Asset Quant Terminal — EOD Brief",
                f"Date {brief['valuation_date'] or 'N/A'}: {c['extreme_regimes']} Extreme, {c['regime_shifts']} Shifts, {c['cds_alerts']} CDS Alerts",
                interactive=True,
            )
        )
    if channel == "dispatch":
        return dispatch_post_sync_notifications(db, force=True)
    return {"brief": brief, "deliveries": deliveries}
