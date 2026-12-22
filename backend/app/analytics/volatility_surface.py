"""Quote-first valuation on normalized EOD slices. Never extend a wing or maturity."""

from bisect import bisect_left
from math import exp, isfinite, log, sqrt, isclose

from ..config import settings
from ..models.dashboard import Chain
from .pricing import bsm_price, bsm_price_bounds, year_fraction
from .implied_vol import solve_implied_vol
from .quality import positive, rate_available, carry_available


def quote_iv(quote, spot, t, rate, carry):
    k, bid, ask = quote.strike, quote.bid, quote.ask
    if (
        not positive(k)
        or any(x is None or not isfinite(x) for x in (bid, ask))
        or not 0 <= bid <= ask
        or ask <= 0
    ):
        return None
    mid = (bid + ask) / 2
    if mid < settings.MIN_OPTION_MID or (ask - bid) / mid > settings.MAX_RELATIVE_SPREAD:
        return None
    lo, hi = bsm_price_bounds(spot, k, t, rate, carry, quote.option_type)
    if not lo < mid < hi:
        return None
    iv = quote.iv
    if (
        not positive(iv)
        or not settings.IV_MIN < iv < settings.IV_MAX
        or abs(bsm_price(spot, k, t, rate, carry, iv, quote.option_type) - mid)
        > settings.SURFACE_REPRICE_TOLERANCE
    ):
        iv = solve_implied_vol(
            mid, spot, k, t, rate, carry, quote.option_type, settings.IV_MIN, settings.IV_MAX
        )
    return (iv, mid) if positive(iv) else None


def _smile(nodes, target, spot, t, chain):
    if len(nodes) < settings.SURFACE_MIN_STRIKES:
        return None
    ks = sorted(nodes)
    for endpoint in (ks[0], ks[-1]):
        if isclose(target, endpoint, rel_tol=1e-12):
            target = endpoint
    i = bisect_left(ks, target)
    if i == len(ks) or (i == 0 and ks[0] != target):
        return None
    if ks[i] == target:
        value = nodes[target]
    else:
        a, b = ks[i - 1 : i + 1]
        # Differences of log-forward moneyness cancel the common forward.
        weight = log(target / a) / log(b / a)
        value = nodes[a] + weight * (nodes[b] - nodes[a])
    # Check call verticals and butterflies around the bracket including the candidate.
    local = {k: nodes[k] for k in ks[max(0, i - 2) : i + 2]}
    local[target] = value
    grid = sorted(local)
    prices = [bsm_price(spot, k, t, chain.rate, chain.carry, local[k], "call") for k in grid]
    slopes = [(y - x) / (b - a) for a, b, x, y in zip(grid, grid[1:], prices, prices[1:])]
    tol = settings.SURFACE_SLOPE_TOLERANCE
    if any(s > tol or s < -exp(-chain.rate * t) - tol for s in slopes):
        return None
    if any(a > b + tol for a, b in zip(slopes, slopes[1:])):
        return None
    return value


def _legacy_slice(record):
    if not (record.expiration and positive(record.implied_forward) and carry_available(record)):
        return []
    quotes = [
        q
        for wing in (record.put_contract_details, record.call_contract_details)
        if wing
        for q in wing.source_contracts
    ]
    # Legacy display-only smile points can be reconstructed anchors. Require real two-sided quotes.
    from ..models.dashboard import ContractDetail

    quotes.extend(
        ContractDetail(**p.model_dump(), mid=(p.bid + p.ask) / 2)
        for p in record.smile_points or []
        if p.bid is not None and p.ask is not None and record.smile_source != "3pt_anchor"
    )
    return (
        [
            Chain(
                expiration=record.expiration,
                forward=record.implied_forward,
                rate=record.risk_free_rate,
                carry=record.implied_carry,
                quotes=quotes,
                quality="legacy_verified_quotes",
            )
        ]
        if quotes
        else []
    )


def resolve(record, strike, expiry, kind, as_of):
    if not record or not rate_available(record) or record.valuation_date != as_of.isoformat():
        return None
    spot, t = record.underlying_price, year_fraction(as_of, expiry)
    if not positive(spot) or not positive(strike) or t <= 0:
        return None
    slices = {}
    chains = list(record.chains)
    if not any(c.expiration == record.expiration for c in chains):
        chains.extend(_legacy_slice(record))
    for chain in chains:
        try:
            tau = year_fraction(as_of, chain.expiration)
        except (ValueError, TypeError):
            continue
        if tau <= 0 or not positive(chain.forward) or not isfinite(chain.carry) or not isfinite(chain.rate):
            continue
        if not isclose(chain.rate, record.risk_free_rate, abs_tol=settings.CARRY_RATE_TOLERANCE):
            continue
        if abs(log(chain.forward / spot) / tau + chain.carry - chain.rate) > settings.CARRY_RATE_TOLERANCE:
            continue
        nodes, exact = {}, []
        for q in chain.quotes:
            solved = quote_iv(q, spot, tau, chain.rate, chain.carry)
            if not solved:
                continue
            iv, mid = solved
            spread = (q.ask - q.bid) / mid
            if tau == t and q.strike == strike and q.option_type == kind:
                exact.append((spread, mid, iv, q.bid, q.ask))
            otm = "call" if q.strike >= chain.forward else "put"
            rank = (q.option_type != otm, spread, iv)
            if q.strike not in nodes or rank < nodes[q.strike]:
                nodes[q.strike] = rank
        if exact:
            _, mid, iv, bid, ask = min(exact)
            return dict(
                mark_method="market_quote",
                confidence="high",
                iv_used=iv,
                mark_price=mid,
                rate_used=chain.rate,
                carry_used=chain.carry,
                forward_used=chain.forward,
                quote_bid=bid,
                quote_ask=ask,
                source_expirations=[chain.expiration],
                quote_quality=chain.quality,
            )
        slices[tau] = chain, {k: r[-1] for k, r in nodes.items()}

    if t in slices:
        c, nodes = slices[t]
        iv = _smile(nodes, strike, spot, t, c)
        if iv:
            return dict(
                mark_method="smile_interpolation",
                confidence="medium",
                iv_used=iv,
                rate_used=c.rate,
                carry_used=c.carry,
                forward_used=c.forward,
                source_expirations=[c.expiration],
                quote_quality=c.quality,
            )
    a = max((u for u in slices if u < t), default=None)
    b = min((u for u in slices if u > t), default=None)
    if a is None or b is None:
        return None
    left, lnodes = slices[a]
    right, rnodes = slices[b]
    weight = (t - a) / (b - a)
    f = exp((1 - weight) * log(left.forward) + weight * log(right.forward))
    k = log(strike / f)
    v1 = _smile(lnodes, exp(k) * left.forward, spot, a, left)
    v2 = _smile(rnodes, exp(k) * right.forward, spot, b, right)
    if not v1 or not v2 or v2 * v2 * b < v1 * v1 * a:
        return None
    variance = (1 - weight) * a * v1 * v1 + weight * b * v2 * v2
    return dict(
        mark_method="surface_interpolation",
        confidence="medium",
        iv_used=sqrt(variance / t),
        rate_used=record.risk_free_rate,
        carry_used=record.risk_free_rate - log(f / spot) / t,
        forward_used=f,
        source_expirations=[left.expiration, right.expiration],
        quote_quality="local_static_calendar_checked",
    )
