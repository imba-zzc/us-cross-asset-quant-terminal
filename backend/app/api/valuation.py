from __future__ import annotations
import csv
import io
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..db.valuation_repository import get_index_valuation_series_map
from ..models.valuation import ValuationConstituentsResponse, ValuationDashboardResponse
from ..services.valuation_service import valuation_service

router = APIRouter(prefix="/valuation", tags=["US Major Index Valuations (NDX / SPX / DJI)"])


class ValuationRefreshRequest(BaseModel):
    force_sec: bool = Field(default=False, description="Force re-download SEC EDGAR XBRL CompanyFacts bypassing 7-day cache")
    force_prices: bool = Field(default=True, description="Refresh latest weekly/daily market prices & splits")
    force_holdings: bool = Field(default=False, description="Force re-download official SPY / DIA / XQQ constituent holdings")
    years: int = Field(default=10, ge=1, le=10)


@router.get("/dashboard", response_model=ValuationDashboardResponse)
def get_valuation_dashboard(
    years: int = Query(5, ge=0, le=10, description="Lookback window in years (0 = all cached up to 10Y)"),
    basis: str = Query("ex_financials", pattern="^(ex_financials|all)$", description="Cash-flow basis for PCF/FCF"),
    mode: str = Query("point_in_time", pattern="^(point_in_time|restated)$"),
    db: Session = Depends(get_db),
):
    return valuation_service.get_dashboard(db, years=years, basis=basis, mode=mode)


@router.get("/index/{index_id}/constituents", response_model=ValuationConstituentsResponse)
def get_index_constituents(
    index_id: str,
    db: Session = Depends(get_db),
):
    res = valuation_service.get_constituents(db, index_id=index_id)
    if res is None:
        raise HTTPException(status_code=404, detail=f"Index '{index_id}' is not supported. Use NDX, SPX, or DJI.")
    return res


@router.post("/refresh")
def trigger_valuation_refresh(req: Optional[ValuationRefreshRequest] = None):
    force_sec = req.force_sec if req else False
    force_prices = req.force_prices if req else True
    force_holdings = req.force_holdings if req else False
    years = req.years if req else 10
    started = valuation_service.trigger_refresh_async(
        force_sec=force_sec,
        force_prices=force_prices,
        force_holdings=force_holdings,
        years=years,
    )
    if not started:
        return {
            "status": "already_running",
            "message": "An index valuation SEC/price sync is already running.",
            "progress": valuation_service.get_refresh_status(),
        }
    return {
        "status": "started",
        "message": "Index valuation live sync started in background.",
        "progress": valuation_service.get_refresh_status(),
    }


@router.get("/refresh/status")
def get_valuation_refresh_status():
    return valuation_service.get_refresh_status()


@router.get("/export")
def export_valuation_csv(
    years: int = Query(5, ge=0, le=10),
    basis: str = Query("ex_financials", pattern="^(ex_financials|all)$"),
    mode: str = Query("point_in_time", pattern="^(point_in_time|restated)$"),
    index_id: str = Query("ALL", description="ALL | NDX | SPX | DJI"),
    db: Session = Depends(get_db),
):
    idx_norm = index_id.strip().upper()
    filter_ids = None if idx_norm == "ALL" else [idx_norm]
    if filter_ids and idx_norm not in ("NDX", "SPX", "DJI"):
        raise HTTPException(status_code=400, detail="index_id must be ALL, NDX, SPX, or DJI.")

    dash = valuation_service.get_dashboard(db, years=years, basis=basis, mode=mode)
    cutoff = None
    if years > 0 and dash.as_of_date:
        import datetime
        cutoff = (datetime.date.fromisoformat(dash.as_of_date) - datetime.timedelta(days=int(years * 365.25))).isoformat()

    series_map = get_index_valuation_series_map(db, basis=("restated_" if mode == "restated" else "")+basis, start_date=cutoff, index_ids=filter_ids)

    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow([
        "index_id",
        "basis",
        "obs_date",
        "index_price",
        "pe_ttm",
        "ps_ttm",
        "pb_mrq",
        "pcf_ttm",
        "p_fcf_ttm",
        "fcf_yield_pct",
        "total_market_cap_t",
        "ttm_revenue_b",
        "ttm_net_income_b",
        "book_equity_b",
        "ttm_ocf_b",
        "ttm_capex_b",
        "ttm_fcf_b",
        "constituent_count",
        "covered_pe",
        "covered_ps",
        "covered_pb",
        "covered_pcf",
        "covered_fcf",
        "weighting_method", "mode", "method_version", "survivorship_bias",
    ])
    for idx_key in ("NDX", "SPX", "DJI"):
        for pt in series_map.get(idx_key, []):
            writer.writerow([
                pt.index_id,
                pt.basis,
                pt.obs_date,
                pt.index_price if pt.index_price is not None else "",
                pt.pe if pt.pe is not None else "",
                pt.ps if pt.ps is not None else "",
                pt.pb if pt.pb is not None else "",
                pt.pcf if pt.pcf is not None else "",
                pt.p_fcf if pt.p_fcf is not None else "",
                pt.fcf_yield_pct if pt.fcf_yield_pct is not None else "",
                pt.total_market_cap_t if pt.total_market_cap_t is not None else "",
                pt.ttm_revenue_b if pt.ttm_revenue_b is not None else "",
                pt.ttm_net_income_b if pt.ttm_net_income_b is not None else "",
                pt.book_equity_b if pt.book_equity_b is not None else "",
                pt.ttm_ocf_b if pt.ttm_ocf_b is not None else "",
                pt.ttm_capex_b if pt.ttm_capex_b is not None else "",
                pt.ttm_fcf_b if pt.ttm_fcf_b is not None else "",
                pt.constituent_count,
                pt.covered_pe,
                pt.covered_ps,
                pt.covered_pb,
                pt.covered_pcf,
                pt.covered_fcf,
                pt.weighting_method, mode, dash.metadata.method_version, True,
            ])

    filename = f"us_index_valuation_{idx_norm.lower()}_{basis}_{mode}_{dash.as_of_date or 'latest'}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
