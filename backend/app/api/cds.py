from __future__ import annotations
import csv
import io
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..models.cds import CdsDashboardResponse, CdsEntityHistoryResponse
from ..services.cds_service import cds_service

router = APIRouter(prefix="/cds", tags=["CDS Credit Monitor"])


class CdsRefreshRequest(BaseModel):
    lookback_days: int = Field(default=365, ge=7, le=730)
    force_recompute: bool = False


@router.get("/dashboard", response_model=CdsDashboardResponse)
def get_cds_dashboard(
    lookback_days: int = Query(365, ge=0, le=730, description="Lookback window in calendar days (0 = all cached)"),
    db: Session = Depends(get_db),
):
    return cds_service.get_dashboard(db, lookback_days=lookback_days)


@router.get("/export")
def export_cds_csv(
    lookback_days: int = Query(365, ge=0, le=730),
    db: Session = Depends(get_db),
):
    dash = cds_service.get_dashboard(db, lookback_days=lookback_days)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "symbol",
        "name",
        "category",
        "subsector",
        "red_code",
        "status",
        "latest_date",
        "is_stale",
        "stale_days",
        "par_spread_bps",
        "spread_vs_ig_bps",
        "spread_vs_hy_bps",
        "spread_1y_bps",
        "spread_3y_bps",
        "spread_10y_bps",
        "slope_1s5s_bps",
        "slope_5s10s_bps",
        "is_curve_inverted",
        "change_1d_bps",
        "change_5d_bps",
        "change_30d_bps",
        "implied_pd_5y_pct",
        "clean_upfront_pct",
        "standard_coupon_bps",
        "period_low_bps",
        "period_high_bps",
        "tenor_label",
        "maturity_date",
        "active_days_count",
        "total_trades_count",
        "pricing_method",
        "data_source",
    ])
    for ent in dash.entities:
        writer.writerow([
            ent.symbol,
            ent.name,
            ent.category,
            ent.subsector,
            ent.red_code or "",
            ent.status,
            ent.latest_date or "",
            ent.is_stale,
            ent.stale_days if ent.stale_days is not None else "",
            ent.par_spread_bps if ent.par_spread_bps is not None else "",
            ent.spread_vs_ig_bps if ent.spread_vs_ig_bps is not None else "",
            ent.spread_vs_hy_bps if ent.spread_vs_hy_bps is not None else "",
            ent.spread_1y_bps if ent.spread_1y_bps is not None else "",
            ent.spread_3y_bps if ent.spread_3y_bps is not None else "",
            ent.spread_10y_bps if ent.spread_10y_bps is not None else "",
            ent.slope_1s5s_bps if ent.slope_1s5s_bps is not None else "",
            ent.slope_5s10s_bps if ent.slope_5s10s_bps is not None else "",
            ent.is_curve_inverted,
            ent.change_1d_bps if ent.change_1d_bps is not None else "",
            ent.change_5d_bps if ent.change_5d_bps is not None else "",
            ent.change_30d_bps if ent.change_30d_bps is not None else "",
            ent.implied_pd_5y_pct if ent.implied_pd_5y_pct is not None else "",
            ent.upfront_pct if ent.upfront_pct is not None else "",
            ent.standard_coupon_bps,
            ent.period_low_bps if ent.period_low_bps is not None else "",
            ent.period_high_bps if ent.period_high_bps is not None else "",
            ent.tenor_label,
            ent.maturity_date or "",
            ent.active_days_count,
            ent.total_trades_count,
            ent.pricing_method,
            ent.data_source,
        ])

    filename = f"cds_5y_spreads_{dash.as_of_date or 'latest'}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/entity/{symbol}/history", response_model=CdsEntityHistoryResponse)
def get_cds_entity_history(
    symbol: str,
    lookback_days: int = Query(365, ge=0, le=730),
    db: Session = Depends(get_db),
):
    res = cds_service.get_entity_history(db, symbol=symbol, lookback_days=lookback_days)
    if res is None:
        raise HTTPException(status_code=404, detail=f"CDS entity '{symbol}' is not in the configured universe.")
    return res


@router.post("/refresh")
def trigger_cds_refresh(req: Optional[CdsRefreshRequest] = None):
    days = req.lookback_days if req else 365
    force = req.force_recompute if req else False
    started = cds_service.trigger_refresh_async(lookback_days=days, force_recompute=force)
    if not started:
        return {
            "status": "already_running",
            "message": "A DTCC CDS sync job is already in progress.",
            "progress": cds_service.get_refresh_status(),
        }
    return {
        "status": "started",
        "message": f"DTCC SBSDR CDS sync ({days}D) started in background.",
        "progress": cds_service.get_refresh_status(),
    }


@router.get("/refresh/status")
def get_cds_refresh_status():
    return cds_service.get_refresh_status()
