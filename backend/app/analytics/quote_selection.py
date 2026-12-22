"""Selection within a normalized snapshot. Entry and research mids retain their units."""
from __future__ import annotations

import math

from ..config import settings
from .quality import positive


def market_ok(quote, min_mid=None, max_spread=None):
    if min_mid is None:
        min_mid = settings.MIN_OPTION_MID
    if max_spread is None:
        max_spread = settings.MAX_RELATIVE_SPREAD
    bid, ask = quote.bid, quote.ask
    if (not positive(quote.strike) or quote.option_type not in ("call", "put")
            or not positive(ask) or bid is None or not math.isfinite(bid) or not 0 <= bid <= ask):
        return False
    mid = (bid + ask) / 2
    return positive(mid) and mid >= min_mid and (ask - bid) / mid <= max_spread


def quote_rank(quote, iv=None):
    """Also the tuple carried in verified_slices.exact for solved quotes."""
    mid = (quote.bid + quote.ask) / 2
    return ((quote.ask - quote.bid) / mid, mid, iv, quote.bid, quote.ask)


def observation_key(obs):
    return obs.underlying, obs.valuation_date, obs.expiration, obs.strike, obs.option_type


def raw_rank(obs):
    # Equal NBBO can have a different rounded research mid or volume.
    return (*quote_rank(obs), obs.mid, -(obs.volume if obs.volume is not None else -1),
            obs.provider, obs.feed)


def canonical_contracts(contracts):
    """One solved quote per strike/side in a single expiration."""
    best = {}
    for c in contracts:
        if (not market_ok(c) or not positive(c.iv) or not positive(c.mid)
                or c.delta is None or not math.isfinite(c.delta)):
            continue
        key = c.strike, c.option_type
        rank = (*quote_rank(c, c.iv), c.delta, c.mid)
        if key not in best or rank < best[key][0]:
            best[key] = rank, c
    return [best[key][1] for key in sorted(best)]
