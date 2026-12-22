from __future__ import annotations
import math
from typing import Dict, List, Literal, Optional, Tuple
import numpy as np
from scipy.stats import rankdata

def calculate_cross_sectional_percentiles(
    skew_dict: Dict[str, Optional[float]]
) -> Dict[str, Optional[float]]:
    """
    Calculates deterministic cross-sectional percentile ranks (0 - 100)
    for valid tickers based on their raw_put_skew_vol_points.

    Uses average rank tie-breaking for duplicates to ensure deterministic output.
    Excluded/None tickers receive None.
    """
    # Filter valid items
    valid_items = [(sym, val) for sym, val in skew_dict.items() if val is not None and math.isfinite(val)]
    results: Dict[str, Optional[float]] = {sym: None for sym in skew_dict}

    if not valid_items:
        return results

    n = len(valid_items)
    if n == 1:
        results[valid_items[0][0]] = 50.0
        return results

    symbols = [item[0] for item in valid_items]
    values = [item[1] for item in valid_items]

    # Check if all values are identical
    if all(v == values[0] for v in values):
        for sym in symbols:
            results[sym] = 50.0
        return results

    # scipy rankdata with average rank for ties (1-based ranks)
    ranks = rankdata(values, method="average")
    for sym, rank in zip(symbols, ranks):
        # Scale to 0 - 100
        pct = float((rank - 1.0) / (n - 1.0) * 100.0)
        results[sym] = round(pct, 1)

    return results

def classify_skew_score(
    score: Optional[float],
    low_max: float = 25.0,
    high_min: float = 80.0
) -> Literal["high", "balanced", "low", "unavailable"]:
    """
    Classifies a percentile score according to configured thresholds:
    - score <= low_max: low
    - low_max < score < high_min: balanced
    - score >= high_min: high
    - None: unavailable
    """
    if score is None:
        return "unavailable"
    if score <= low_max:
        return "low"
    if score >= high_min:
        return "high"
    return "balanced"

def calculate_skew_rank(
    raw_put_skew: Optional[float],
    min_skew: Optional[float],
    max_skew: Optional[float]
) -> Optional[float]:
    """
    Computes standard 52-week Skew Rank (0 - 100) based on rolling 52-week or baseline range [min_skew, max_skew].
    Skew Rank = clamp(0, 100, (raw_put_skew - min_skew) / (max_skew - min_skew) * 100)
    """
    if raw_put_skew is None or min_skew is None or max_skew is None:
        return None
    if max_skew <= min_skew:
        return 50.0
    rank = (raw_put_skew - min_skew) / (max_skew - min_skew) * 100.0
    return float(round(max(0.0, min(100.0, rank)), 1))

def calculate_iv_rank(
    atm_iv: Optional[float],
    min_iv: Optional[float],
    max_iv: Optional[float]
) -> Optional[float]:
    """
    Computes standard IV Rank (0 - 100) based on rolling 52-week or baseline range [min_iv, max_iv].
    IV Rank = clamp(0, 100, (atm_iv - min_iv) / (max_iv - min_iv) * 100)
    """
    if atm_iv is None or atm_iv <= 0 or min_iv is None or max_iv is None:
        return None
    if max_iv <= min_iv:
        return 50.0
    rank = (atm_iv - min_iv) / (max_iv - min_iv) * 100.0
    return float(round(max(0.0, min(100.0, rank)), 1))

def classify_iv_rank(
    rank: Optional[float],
    low_max: float = 30.0,
    high_min: float = 60.0
) -> Literal["high", "neutral", "low", "unavailable"]:
    """
    Classifies IV Rank into volatility zones matching reference design:
    - rank >= high_min (>= 60): high (High Vol Zone)
    - low_max <= rank < high_min (30 <= rank < 60): neutral (Neutral Zone)
    - rank < low_max (< 30): low (Low Vol Zone)
    - None: unavailable
    """
    if rank is None:
        return "unavailable"
    if rank >= high_min:
        return "high"
    if rank >= low_max:
        return "neutral"
    return "low"
