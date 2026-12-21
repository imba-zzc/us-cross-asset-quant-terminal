from __future__ import annotations
from typing import Optional, Tuple

def calculate_raw_put_skew(
    put_25d_iv: Optional[float],
    call_25d_iv: Optional[float]
) -> Tuple[Optional[float], Optional[float]]:
    """
    Computes Raw Put Skew:
        raw_put_skew_decimal = 25Δ Put IV - 25Δ Call IV
        raw_put_skew_vol_points = raw_put_skew_decimal * 100.0

    Returns:
        (raw_put_skew_decimal, raw_put_skew_vol_points)
    """
    if put_25d_iv is None or call_25d_iv is None:
        return None, None

    skew_dec = float(put_25d_iv - call_25d_iv)
    skew_vol = float(round(skew_dec * 100.0, 4))
    return skew_dec, skew_vol
