from __future__ import annotations
from typing import List, Optional
from ..analytics.quality import lag_day
from sqlalchemy.orm import Session

from ..analytics.volatility_metrics import calculate_realized_volatility, calculate_vrp
from ..db.repository import get_symbol_history
from ..models.dashboard import TickerHistoryResponse, HistoricalSkewPoint


def get_ticker_history_data(db: Session, symbol: str, limit: int = 365, as_of_date: Optional[str] = None) -> TickerHistoryResponse:
    # Fetch extra 35 rows so trailing 20D HV / VRP is populated even at the start of the visible window
    records = get_symbol_history(db, symbol, limit=limit + 35, exclude_mock=True, as_of_date=as_of_date)

    prices_so_far: List[float] = []
    all_points: List[HistoricalSkewPoint] = []
    previous = None
    for r in records:
        if previous != lag_day(r.valuation_date, 1):
            prices_so_far.clear()
        previous = r.valuation_date
        if r.underlying_price is not None and r.underlying_price > 0:
            prices_so_far.append(float(r.underlying_price))

        else:
            prices_so_far.clear()
        if r.status != "valid" or (r.raw_put_skew_vol_points is None and r.atm_iv is None):
            continue

        hv20 = calculate_realized_volatility(prices_so_far[-25:], window=20, min_returns=15)
        vrp_vol, _ = calculate_vrp(r.atm_iv, hv20)

        all_points.append(
            HistoricalSkewPoint(
                valuation_date=r.valuation_date,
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
                underlying_price=r.underlying_price,
                hv20=hv20,
                vrp_vol_points=vrp_vol,
                butterfly_25d_vol_points=r.butterfly_25d_vol_points,
                normalized_skew=r.normalized_skew,
                put_call_volume_ratio=r.put_call_volume_ratio,
                smile_points=r.smile_points,
                smile_source=r.smile_source,
            )
        )

    points = all_points[-limit:] if len(all_points) > limit else all_points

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
