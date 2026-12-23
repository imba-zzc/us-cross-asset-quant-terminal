from __future__ import annotations
from typing import Literal, Optional
from .pricing import bsm_delta
import logging

logger = logging.getLogger(__name__)

def calculate_delta(
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    sigma: float,
    option_type: Literal["call", "put"]
) -> Optional[float]:
    """
    Calculates the option delta given spot S, strike K, time T, risk-free rate r,
    implied carry q, and volatility sigma.
    """
    if S <= 0 or K <= 0 or sigma is None or sigma <= 0 or T < 0:
        return None
    try:
        return bsm_delta(S, K, T, r, q, sigma, option_type)
    except (ArithmeticError, ValueError, TypeError) as e:
        logger.debug("calculate_delta_failed: %s", type(e).__name__)
        return None
