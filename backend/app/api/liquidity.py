from __future__ import annotations
import csv
import io
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..models.liquidity import LiquidityDashboardResponse, LiquidityIndicatorHistoryResponse
from ..services.liquidity_service import liquidity_service

router = APIRouter(prefix="/liquidity", tags=["Market Liquidity Monitor"])


class LiquidityRefreshRequest(BaseModel):
    lookback_days: int = Field(default=1825, ge=365, le=3650)
    force_refresh: bool = True


@router.get("/dashboard", response_model=LiquidityDashboardResponse)
def get_liquidity_dashboard(
    lookback_days: int = Query(365, ge=0, le=3650, description="Chart lookback window in calendar days (0 = all cached)"),
    db: Session = Depends(get_db),
):
    return liquidity_service.get_dashboard(db, lookback_days=lookback_days)


@router.get("/indicator/{indicator_id}/history", response_model=LiquidityIndicatorHistoryResponse)
def get_liquidity_indicator_history(
    indicator_id: str,
    lookback_days: int = Query(730, ge=0, le=3650),
    db: Session = Depends(get_db),
):
    res = liquidity_service.get_indicator_history(db, indicator_id=indicator_id, lookback_days=lookback_days)
    if res is None:
        raise HTTPException(status_code=404, detail=f"Liquidity indicator '{indicator_id}' is not recognized.")
    return res


@router.post("/refresh")
def trigger_liquidity_refresh(req: Optional[LiquidityRefreshRequest] = None):
    days = req.lookback_days if req else 1825
    force = req.force_refresh if req else True
    started = liquidity_service.trigger_refresh_async(lookback_days=days, force_refresh=force)
    if not started:
        return {
            "status": "already_running",
            "message": "A market liquidity live data sync is already in progress.",
            "progress": liquidity_service.get_refresh_status(),
        }
    return {
        "status": "started",
        "message": "Market liquidity live sync started in background.",
        "progress": liquidity_service.get_refresh_status(),
    }


@router.get("/refresh/status")
def get_liquidity_refresh_status():
    return liquidity_service.get_refresh_status()


@router.get("/export")
def export_liquidity_csv(
    lookback_days: int = Query(365, ge=0, le=3650),
    db: Session = Depends(get_db),
):
    dash = liquidity_service.get_dashboard(db, lookback_days=lookback_days)
    buf = io.StringIO()
    # UTF-8 BOM so Excel opens Chinese interpretations cleanly
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow([
        "indicator_id",
        "name_zh",
        "name_en",
        "is_core",
        "pillar",
        "frequency",
        "status",
        "status_label_zh",
        "latest_date",
        "latest_value",
        "display_value",
        "unit",
        "change_1p",
        "change_1m",
        "percentile_1y",
        "stress_score",
        "source_name",
        "source_series",
        "reading_interpretation_zh",
    ])
    for ind in dash.indicators:
        writer.writerow([
            ind.id,
            ind.name_zh,
            ind.name_en,
            ind.is_core,
            ind.pillar_zh,
            ind.frequency,
            ind.status,
            ind.status_label_zh,
            ind.latest_date or "",
            ind.latest_value if ind.latest_value is not None else "",
            ind.display_value,
            ind.unit,
            ind.change_1p if ind.change_1p is not None else "",
            ind.change_1m if ind.change_1m is not None else "",
            ind.percentile_1y if ind.percentile_1y is not None else "",
            ind.stress_score if ind.stress_score is not None else "",
            ind.source_name,
            ind.source_series,
            ind.reading_interpretation_zh,
        ])

    filename = f"us_market_liquidity_{dash.as_of_date or 'latest'}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
