from __future__ import annotations
import math
from typing import Literal, Optional
from scipy.optimize import brentq
from .pricing import bsm_price, bsm_price_bounds

class IVSolverError(Exception):
    """Raised when IV root finding fails."""
    pass

def solve_implied_vol(
    price: float,
    S: float,
    K: float,
    T: float,
    r: float,
    q: float,
    option_type: Literal["call", "put"],
    iv_min: float = 0.0001,
    iv_max: float = 10.0,
    tolerance: float = 1e-6
) -> Optional[float]:
    """
    Solves for implied volatility sigma such that BSM_price(sigma) == price
    using Brent's method (scipy.optimize.brentq).

    Returns None if price violates no-arbitrage bounds or root does not exist
    in [iv_min, iv_max].
    """
    if price <= 0 or S <= 0 or K <= 0 or T <= 0:
        return None

    # Check bounds
    lower_bound, upper_bound = bsm_price_bounds(S, K, T, r, q, option_type)

    # Must have strictly positive time value above discounted intrinsic and strictly below upper bound
    if price <= lower_bound + 1e-8 or price >= upper_bound - 1e-8:
        return None

    def objective(sigma: float) -> float:
        return bsm_price(S, K, T, r, q, sigma, option_type) - price

    try:
        f_min = objective(iv_min)
        f_max = objective(iv_max)

        # BSM price is strictly increasing in sigma; require a strict interior root bracket (f_min < 0 < f_max)
        if f_min >= 0.0 or f_max <= 0.0:
            return None

        # Solve root
        root = brentq(
            objective,
            iv_min,
            iv_max,
            xtol=tolerance,
            rtol=tolerance,
            maxiter=100
        )
        return float(root)
    except (ValueError, RuntimeError, OverflowError):
        return None
