from __future__ import annotations
from typing import List, Optional
from ..analytics.quality import lag_day, finite_or_none
from sqlalchemy.orm import Session

from ..analytics.volatility_metrics import session_volatility, SessionVolatility
from ..db.repository import get_symbol_history
from ..models.dashboard import TickerHistoryResponse, HistoricalSkewPoint


def get_ticker_history_data(db: Session, symbol: str, limit: int = 365, as_of_date: Optional[str] = None) -> TickerHistoryResponse:
    # Warm up before selecting visible rows, allowing for non-session observations.
    records = get_symbol_history(db, symbol, limit=limit + 65, exclude_mock=True, as_of_date=as_of_date)
    vols = session_volatility(records, as_of=as_of_date)
    points: List[HistoricalSkewPoint] = []
    for r in records[-limit:]:
        if r.status != "valid" or (r.raw_put_skew_vol_points is None and r.atm_iv is None):
            continue

        vol = vols.get((r.symbol, r.valuation_date), SessionVolatility())
        points.append(
            HistoricalSkewPoint(
                valuation_date=r.valuation_date,
                term_method=r.term_method,
                expiration=r.expiration,
                dte=r.dte,
                raw_put_skew_vol_points=r.raw_put_skew_vol_points,
                skew_score=r.skew_score,
                skew_score_method=r.skew_score_method,
                cross_sectional_percentile=r.cross_sectional_percentile,
                skew_rank_52w=r.skew_rank_52w,
                skew_range_source=r.skew_range_source,
                iv_rank=r.iv_rank,
                atm_iv=r.atm_iv,
                put_25d_iv=r.put_25d_iv,
                call_25d_iv=r.call_25d_iv,
                iv_90d=r.iv_90d,
                term_slope_30_90=r.term_slope_30_90,
                underlying_price=finite_or_none(r.underlying_price),
                hv20=vol.hv20,
                vrp_vol_points=vol.vrp,
                butterfly_25d_vol_points=r.butterfly_25d_vol_points,
                normalized_skew=r.normalized_skew,
                put_call_volume_ratio=r.put_call_volume_ratio,
                smile_points=r.smile_points,
                smile_source=r.smile_source,
            )
        )

    msg = None
    if len(points) <= 1:
        msg = "Historical data will appear as EOD observations accumulate."

    anchor = as_of_date or (records[-1].valuation_date if records else None)
    return TickerHistoryResponse(
        comparison_dates={f"{n}d": lag_day(anchor, n) for n in (5, 21)} if anchor else {},
        symbol=symbol.upper(),
        history=points,
        message=msg,
    )
