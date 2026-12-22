"""Critical prices and display-range P&L at the first expiration."""
from __future__ import annotations

import math
from functools import lru_cache

from scipy.optimize import brentq

from .pricing import bsm_delta, bsm_price


# Numerical tolerances, independent of quote eligibility or display rounding.
_PRICE_TOL = 1e-10
_ZERO_USD = 1e-8


def payoff_profile(spot, legs, front, elapsed, multiplier):
    @lru_cache(None)
    def pnl(s, days):
        return multiplier * math.fsum(
            leg["quantity"] * (bsm_price(s, leg["strike"], (leg["dte"] - days) / 365,
                                         leg["rate"], leg["carry"], leg["iv"], leg["option_type"])
                               - leg["entry_price"])
            for leg in legs
        )

    def expiry(s):
        value = pnl(s, front)
        return 0.0 if abs(value) <= _ZERO_USD else value

    grid = {max(.01, spot * (1 + (i - 40) * .70 / 80)) for i in range(81)}
    lo, hi = min(grid), max(grid)
    knots = {lo, hi, *(leg["strike"] for leg in legs if lo <= leg["strike"] <= hi)}
    grid.update(knots)
    grid.add(spot)
    live = [leg for leg in legs if leg["dte"] > front]
    roots, flats = set(), []

    def segment(a, b, linear):
        left, right = expiry(a), expiry(b)
        if left == right == 0 and linear:
            if flats and flats[-1][1] == a:
                flats[-1][1] = b
            else:
                flats.append([a, b])
        elif left * right < 0:
            if linear:
                # Anchor at the nearer endpoint to avoid cancellation, especially
                # when a half-cent premium is exactly at a display rounding tie.
                slope = (right - left) / (b - a)
                root = a - left / slope if abs(left) <= abs(right) else b - right / slope
            else:
                root = brentq(lambda x: pnl(x, front), a, b, xtol=_PRICE_TOL)
            roots.add(root)
        else:
            if left == 0:
                roots.add(a)
            if right == 0:
                roots.add(b)

    if not live:
        # The only changes of slope are intrinsic-value kinks.
        ordered = sorted(knots)
        for a, b in zip(ordered, ordered[1:]):
            segment(a, b, True)
    else:
        # Inside a strike interval the expired legs have constant slope.
        # Check a smooth survivor's delta sum for interior extrema and
        # bracket roots on either side, including same-sign endpoint pairs.
        def subdivide(a, b, delta, depth=0):
            mid = (a + b) / 2
            da, dm, db = delta(a), delta(mid), delta(b)
            error = abs(expiry(mid) - (expiry(a) + expiry(b)) / 2)
            turning = not min(da, db) <= dm <= max(da, db)
            if depth < 10 and (error > .01 or (turning and abs(da - dm) > 1e-8)):
                grid.add(mid)
                subdivide(a, mid, delta, depth + 1)
                subdivide(mid, b, delta, depth + 1)
                return
            if da == dm == db == 0 and expiry(a) == expiry(mid) == expiry(b) == 0:
                segment(a, b, True)
                return
            for x, y, dx, dy in ((a, mid, da, dm), (mid, b, dm, db)):
                if dx * dy < 0:
                    peak = brentq(delta, x, y, xtol=_PRICE_TOL)
                    grid.add(peak)
                    segment(x, peak, False)
                    segment(peak, y, False)
                else:
                    segment(x, y, False)

        ordered = sorted(grid)
        expired = [leg for leg in legs if leg["dte"] == front]
        for a, b in zip(ordered, ordered[1:]):
            slope = sum(leg["quantity"] * bsm_delta((a + b) / 2, leg["strike"], 0,
                                                     leg["rate"], leg["carry"], leg["iv"], leg["option_type"])
                        for leg in expired)

            def delta(s):
                return slope + math.fsum(
                    leg["quantity"] * bsm_delta(s, leg["strike"], (leg["dte"] - front) / 365,
                                                leg["rate"], leg["carry"], leg["iv"], leg["option_type"])
                    for leg in live
                )

            subdivide(a, b, delta)

    # A whole zero interval has two boundaries, never a root at every grid point.
    roots = {s for s in roots if not any(a <= s <= b for a, b in flats)}
    roots.update(s for pair in flats for s in pair)
    grid.update(roots)
    curve = [
        dict(spot=s, spot_pct=round((s / spot - 1) * 100, 4),
             pnl_expiry_usd=round(expiry(s), 2), pnl_t_usd=round(pnl(s, elapsed), 2))
        for s in sorted(grid)
    ]
    return curve, sorted(roots), flats
