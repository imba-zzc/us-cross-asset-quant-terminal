from __future__ import annotations
import csv
import io
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..models.positioning import (
    CftcHistoryResponse,
    CftcReportMode,
    CtaHistoryResponse,
    PositioningDashboardResponse,
)
from ..services.positioning_service import InvalidHistoryAnchor, positioning_service

router = APIRouter(prefix="/positioning", tags=["CTA & CFTC Leveraged Funds Positioning"])


class PositioningRefreshRequest(BaseModel):
    years: int = Field(default=5, ge=1, le=10)
    force_refresh: bool = Field(default=True)
    cta_only: bool = Field(default=False, description="Refresh live Yahoo Futures CTA signals only (fast ~3s)")


@router.get("/dashboard", response_model=PositioningDashboardResponse)
def get_positioning_dashboard(
    lookback_days: int = Query(730, ge=0, le=3650, description="Chart history window in days (0 = all cached)"),
    report_mode: CftcReportMode = Query("futures_only", description="CFTC report scope: futures_only | combined"),
    db: Session = Depends(get_db),
):
    return positioning_service.get_dashboard(db, lookback_days=lookback_days, report_mode=report_mode)


@router.get("/cta/{symbol}/history", response_model=CtaHistoryResponse)
def get_cta_history(
    symbol: str,
    lookback_days: int = Query(730, ge=0, le=3650),
    report_mode: CftcReportMode = Query("futures_only"),
    db: Session = Depends(get_db),
):
    try:
        res = positioning_service.get_cta_history(db, symbol=symbol, lookback_days=lookback_days, report_mode=report_mode)
    except InvalidHistoryAnchor:
        raise HTTPException(status_code=422, detail="invalid_cta_anchor") from None
    if res is None:
        raise HTTPException(status_code=404, detail=f"CTA contract '{symbol}' is not configured.")
    return res


@router.get("/cftc/{symbol}/history", response_model=CftcHistoryResponse)
def get_cftc_history(
    symbol: str,
    lookback_days: int = Query(1095, ge=0, le=3650),
    report_mode: CftcReportMode = Query("futures_only"),
    db: Session = Depends(get_db),
):
    try:
        res = positioning_service.get_cftc_history(db, symbol=symbol, lookback_days=lookback_days, report_mode=report_mode)
    except InvalidHistoryAnchor:
        raise HTTPException(status_code=422, detail="invalid_cftc_anchor") from None
    if res is None:
        raise HTTPException(status_code=404, detail=f"CFTC contract '{symbol}' is not configured.")
    return res


@router.post("/refresh")
def trigger_positioning_refresh(req: Optional[PositioningRefreshRequest] = None):
    years = req.years if req else 5
    force = req.force_refresh if req else True
    cta_only = req.cta_only if req else False
    started = positioning_service.trigger_refresh_async(
        years=years,
        force_refresh=force,
        cta_only=cta_only,
    )
    if not started:
        return {
            "status": "already_running",
            "message": "A positioning sync is already running.",
            "progress": positioning_service.get_refresh_status(),
        }
    return {
        "status": "started",
        "message": "Live CTA & CFTC positioning sync started in background.",
        "progress": positioning_service.get_refresh_status(),
    }


@router.get("/refresh/status")
def get_positioning_refresh_status():
    return positioning_service.get_refresh_status()


@router.get("/export")
def export_positioning_csv(
    scope: str = Query("all", pattern="^(all|cta|cftc)$"),
    report_mode: CftcReportMode = Query("futures_only"),
    lookback_days: int = Query(730, ge=0, le=3650),
    db: Session = Depends(get_db),
):
    dash = positioning_service.get_dashboard(db, lookback_days=lookback_days, report_mode=report_mode)

    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)

    if scope in ("all", "cta"):
        writer.writerow(["=== SYSTEMATIC CTA POSITIONING (MODEL-DERIVED FROM REAL LIVE FUTURES) ==="])
        writer.writerow([
            "symbol",
            "yahoo_symbol",
            "name",
            "asset_class",
            "as_of_date",
            "price",
            "change_1d_pct",
            "cta_position_pct",
            "change_1d_pos",
            "change_5d_pos",
            "change_20d_pos",
            "percentile_3y",
            "short_signal",
            "med_signal",
            "long_signal",
            "realized_vol_pct",
            "vol_scalar",
            "pivot_short",
            "pivot_med",
            "pivot_long",
            "nearest_pivot_dist_pct",
            "regime",
        ])
        rows_cta = ([dash.cta_composite_card] if dash.cta_composite_card else []) + dash.cta_contracts
        for c in rows_cta:
            writer.writerow([
                c.symbol,
                c.yahoo_symbol,
                c.name_en,
                c.asset_class,
                c.as_of_date or "",
                c.price if c.price is not None else "",
                c.change_1d_pct if c.change_1d_pct is not None else "",
                c.cta_position_pct if c.cta_position_pct is not None else "",
                c.change_1d_pos if c.change_1d_pos is not None else "",
                c.change_5d_pos if c.change_5d_pos is not None else "",
                c.change_20d_pos if c.change_20d_pos is not None else "",
                c.percentile_3y if c.percentile_3y is not None else "",
                c.short_signal if c.short_signal is not None else "",
                c.med_signal if c.med_signal is not None else "",
                c.long_signal if c.long_signal is not None else "",
                c.realized_vol_pct if c.realized_vol_pct is not None else "",
                c.vol_scalar if c.vol_scalar is not None else "",
                c.pivot_short if c.pivot_short is not None else "",
                c.pivot_med if c.pivot_med is not None else "",
                c.pivot_long if c.pivot_long is not None else "",
                c.nearest_pivot_dist_pct if c.nearest_pivot_dist_pct is not None else "",
                c.regime,
            ])
        writer.writerow([])

    if scope in ("all", "cftc"):
        writer.writerow([f"=== U.S. CFTC OFFICIAL COT POSITIONING ({report_mode.upper()}) ==="])
        writer.writerow([
            "symbol",
            "cftc_code",
            "name",
            "asset_class",
            "report_type",
            "focus_group",
            "report_date",
            "open_interest",
            "focus_long",
            "focus_short",
            "focus_spread",
            "focus_net",
            "wow_change_net",
            "change_4w_net",
            "focus_pct_oi_net",
            "underlying_price",
            "est_notional_b",
            "stat_unit", "samples_1y", "samples_3y",
            "zscore_3y",
            "percentile_3y",
            "percentile_1y",
            "asset_mgr_net",
            "dealer_net",
            "regime",
            "source_dataset",
        ])
        for c in dash.cftc_contracts:
            writer.writerow([
                c.symbol,
                c.cftc_code,
                c.name_en,
                c.asset_class,
                c.report_type,
                c.focus_group,
                c.report_date or "",
                c.open_interest if c.open_interest is not None else "",
                c.focus_long if c.focus_long is not None else "",
                c.focus_short if c.focus_short is not None else "",
                c.focus_spread if c.focus_spread is not None else "",
                c.focus_net if c.focus_net is not None else "",
                c.wow_change_net if c.wow_change_net is not None else "",
                c.change_4w_net if c.change_4w_net is not None else "",
                c.focus_pct_oi_net if c.focus_pct_oi_net is not None else "",
                c.underlying_price if c.underlying_price is not None else "",
                c.est_notional_b if c.est_notional_b is not None else "",
                c.stat_unit, c.samples_1y, c.samples_3y,
                c.zscore_3y if c.zscore_3y is not None else "",
                c.percentile_3y if c.percentile_3y is not None else "",
                c.percentile_1y if c.percentile_1y is not None else "",
                c.asset_mgr_net if c.asset_mgr_net is not None else "",
                c.dealer_net if c.dealer_net is not None else "",
                c.regime,
                c.source_dataset,
            ])

        writer.writerow([])
        writer.writerow(["report_mode", "report_date", "lev_funds_net_notional_b", "lev_missing",
                         "asset_mgr_net_notional_b", "asset_mgr_missing", "dealer_net_notional_b", "dealer_missing"])
        for p in dash.cftc_equity_aggregate:
            writer.writerow([p.report_mode, p.report_date, p.lev_funds_net_notional_b, " ".join(p.lev_missing),
                             p.asset_mgr_net_notional_b, " ".join(p.asset_mgr_missing),
                             p.dealer_net_notional_b, " ".join(p.dealer_missing)])

    as_of = dash.metadata.cta_as_of_date or dash.metadata.cftc_as_of_date or "latest"
    filename = f"cta_cftc_positioning_{scope}_{report_mode}_{as_of}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
