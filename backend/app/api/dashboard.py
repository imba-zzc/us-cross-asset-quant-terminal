from __future__ import annotations
import csv
import io
from typing import Optional
from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from ..db.database import get_db
from ..db.repository import get_available_dates
from ..models.dashboard import DashboardResponse
from ..services.dashboard_service import get_dashboard_data

router = APIRouter(tags=["Dashboard"])

DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(
    x_uqt_research: str = Header(""),
    valuation_date: Optional[str] = Query(
        None,
        pattern=DATE_PATTERN,
        description="Valuation date in YYYY-MM-DD format",
    ),
    force_mock: bool = Query(False, description="Force in-memory mock data generation for demonstration"),
    db: Session = Depends(get_db),
):
    return get_dashboard_data(db, valuation_date=valuation_date, force_mock=force_mock,
                              research=x_uqt_research == "1")


@router.get("/dates")
def list_available_dates(db: Session = Depends(get_db)):
    dates = get_available_dates(db, exclude_mock=True, valid_only=True)
    return {
        "dates": dates,
        "count": len(dates),
        "latest": dates[0] if dates else None,
    }


@router.get("/dashboard/export")
def export_dashboard_csv(
    valuation_date: Optional[str] = Query(
        None,
        pattern=DATE_PATTERN,
        description="Valuation date in YYYY-MM-DD format",
    ),
    force_mock: bool = Query(False),
    db: Session = Depends(get_db),
):
    data = get_dashboard_data(db, valuation_date=valuation_date, force_mock=force_mock)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "symbol",
        "sector",
        "valuation_date",
        "status",
        "underlying_price",
        "expiration",
        "dte",
        "put_25d_iv_pct",
        "call_25d_iv_pct",
        "atm_iv_pct",
        "iv_90d_pct",
        "term_slope_30_90_vol",
        "hv20_pct",
        "vrp_vol",
        "iv_rv_ratio",
        "butterfly_25d_vol",
        "normalized_skew",
        "implied_move_pct",
        "put_call_volume_ratio",
        "raw_put_skew_vol",
        "skew_score",
        "skew_score_chg_1d",
        "skew_score_chg_5d",
        "classification",
        "skew_52w_low",
        "skew_52w_high",
        "iv_rank",
        "iv_rank_chg_1d",
        "iv_rank_chg_5d",
        "iv_classification",
        "regime_key",
        "regime_shifted",
        "cds_5y_bps",
        "iv_52w_low_pct",
        "iv_52w_high_pct",
        "range_source",
        "implied_forward",
        "implied_carry_pct",
        "risk_free_rate_pct",
        "rate_source",
        "provider",
        "warnings",
        "skew_score_method",
        "cross_sectional_percentile",
        "skew_rank_52w",
        "skew_range_source",
    ])
    for item in data.items:
        writer.writerow([
            item.symbol,
            item.sector or "",
            item.valuation_date,
            item.status,
            item.underlying_price if item.underlying_price is not None else "",
            item.expiration or "",
            item.dte if item.dte is not None else "",
            round(item.put_25d_iv * 100, 2) if item.put_25d_iv is not None else "",
            round(item.call_25d_iv * 100, 2) if item.call_25d_iv is not None else "",
            round(item.atm_iv * 100, 2) if item.atm_iv is not None else "",
            round(item.iv_90d * 100, 2) if item.iv_90d is not None else "",
            item.term_slope_30_90 if item.term_slope_30_90 is not None else "",
            round(item.hv20 * 100, 2) if item.hv20 is not None else "",
            item.vrp_vol_points if item.vrp_vol_points is not None else "",
            item.iv_rv_ratio if item.iv_rv_ratio is not None else "",
            item.butterfly_25d_vol_points if item.butterfly_25d_vol_points is not None else "",
            item.normalized_skew if item.normalized_skew is not None else "",
            item.implied_move_pct if item.implied_move_pct is not None else "",
            item.put_call_volume_ratio if item.put_call_volume_ratio is not None else "",
            item.raw_put_skew_vol_points if item.raw_put_skew_vol_points is not None else "",
            item.skew_score if item.skew_score is not None else "",
            item.skew_score_chg_1d if item.skew_score_chg_1d is not None else "",
            item.skew_score_chg_5d if item.skew_score_chg_5d is not None else "",
            item.classification,
            item.skew_52w_low if item.skew_52w_low is not None else "",
            item.skew_52w_high if item.skew_52w_high is not None else "",
            item.iv_rank if item.iv_rank is not None else "",
            item.iv_rank_chg_1d if item.iv_rank_chg_1d is not None else "",
            item.iv_rank_chg_5d if item.iv_rank_chg_5d is not None else "",
            item.iv_classification,
            item.regime_key or "",
            item.regime_shifted,
            item.cds_5y_bps if item.cds_5y_bps is not None else "",
            round(item.iv_52w_low * 100, 2) if item.iv_52w_low is not None else "",
            round(item.iv_52w_high * 100, 2) if item.iv_52w_high is not None else "",
            item.range_source or "",
            item.implied_forward if item.implied_forward is not None else "",
            round(item.implied_carry * 100, 2) if item.implied_carry is not None else "",
            round(item.risk_free_rate * 100, 3) if item.risk_free_rate is not None else "",
            item.rate_source or "",
            item.provider,
            "; ".join(item.warnings),
            item.skew_score_method or "",
            item.cross_sectional_percentile,
            item.skew_rank_52w,
            item.skew_range_source or "",
        ])

    filename = f"options_skew_{data.valuation_date or 'latest'}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
