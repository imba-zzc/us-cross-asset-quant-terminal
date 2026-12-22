"""Quote-first valuation on normalized EOD slices. Never extend a wing or maturity."""

from bisect import bisect_left
from datetime import date
from math import exp, isfinite, log, sqrt, isclose

from ..config import settings
from ..models.dashboard import Chain, ContractDetail
from .pricing import bsm_price, bsm_price_bounds, year_fraction
from .implied_vol import solve_implied_vol
from .quality import positive, rate_available, carry_available, FORWARD_FAILURES, parity_failure
from .quote_selection import market_ok, quote_rank
from .forward import parity_from_mids


def quote_iv(quote, spot, t, rate, carry):
    k, bid, ask = quote.strike, quote.bid, quote.ask
    if not market_ok(quote):
        return None
    mid = (bid + ask) / 2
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


# Only these side-specific buckets were serialized from one solved contract
# by extract_iv_smile_points. "atm" can average both sides, even on a full smile.
_WING_BUCKETS = {
    side: {f"{delta}d_{side}" for delta in (10, 15, 25, 35, 45)}
    for side in ("put", "call")
}


def _legacy_slice(record):
    if not (record.expiration and positive(record.implied_forward) and carry_available(record)):
        return []
    quotes = [
        q
        for side, wing in (("put", record.put_contract_details), ("call", record.call_contract_details))
        if wing
        for q in wing.source_contracts
        if q.option_type == side
    ]
    # Do not let a rounded smile copy compete with the original (strike, side).
    originals = {(q.strike, q.option_type) for q in quotes}
    if record.smile_source in ("full_chain_smile", "partial_chain_smile"):
        for p in record.smile_points:
            if (p.bucket not in _WING_BUCKETS[p.option_type]
                    or (p.strike, p.option_type) in originals
                    or not (0 < abs(p.delta) <= 1 and (p.delta < 0) == (p.option_type == "put"))
                    or p.bid is None or p.ask is None):
                continue
            quotes.append(ContractDetail(**p.model_dump(), mid=(p.bid + p.ask) / 2))
    if not quotes:
        return []
    return [Chain(
        expiration=record.expiration, forward=record.implied_forward, rate=record.risk_free_rate,
        carry=record.implied_carry, quotes=quotes, quality="legacy_verified_quotes",
    )]


def direct_quality(record, chain, strike, kind):
    if chain.quality != "legacy_verified_quotes":
        return chain.quality
    wing = record.put_contract_details if kind == "put" else record.call_contract_details
    if wing and any(q.strike == strike and q.option_type == kind for q in wing.source_contracts):
        return chain.quality
    return "legacy_single_contract_wing"


def calendar_evidence(chain, exact, spot, tau):
    """Rebuild legacy evidence from both sides before selecting a calendar put."""
    if chain.forward_sample_count is not None:
        failure = parity_failure(spot, tau, chain.rate, chain.forward, chain.carry,
                                 chain.forward_sample_count, chain.forward_warnings)
        if failure:
            return None, failure
    mids = {key: candidate[1] for key, candidate in exact.items()}
    # Legacy snapshots can store cent-rounded research mids. Only accept the
    # original NBBO midpoint or its actual cent rounding, never an arbitrary close.
    research = {}
    for q in chain.quotes:
        key = q.strike, q.option_type
        if key not in exact or (q.bid, q.ask) != exact[key][3:]:
            continue
        mid = mids[key]
        if q.mid in (mid, round(mid, 2)) and q.bid <= q.mid <= q.ask:
            research[key] = min(research.get(key, q.mid), q.mid)

    reason = "missing_call_put_pair_for_forward"
    for prices in (mids, {**mids, **research}):
        calls = {k: v for (k, side), v in prices.items() if side == "call"}
        puts = {k: v for (k, side), v in prices.items() if side == "put"}
        forward, carry, count, _, warnings = parity_from_mids(calls, puts, spot, tau, chain.rate)
        reason = parity_failure(spot, tau, chain.rate, forward, carry, count, warnings)
        if reason:
            continue
        if isclose(carry, chain.carry, rel_tol=0, abs_tol=settings.CARRY_RATE_TOLERANCE):
            return count, None
        reason = "inconsistent_forward"
    return None, reason


def _merged_slices(chains, issues):
    grouped = {}
    for chain in chains:
        grouped.setdefault(chain.expiration, []).append(chain)
    for expiry, parts in sorted(grouped.items()):
        inputs = {(c.forward, c.rate, c.carry, c.quality) for c in parts}
        dtes = {c.dte for c in parts if c.dte is not None}
        counts = {c.forward_sample_count for c in parts if c.forward_sample_count is not None}
        warnings = sorted({w for c in parts for w in c.forward_warnings})
        if len(inputs) > 1 or len(dtes) > 1 or len(counts) > 1:
            issues[expiry] = "inconsistent_chain"
            continue
        if any(w in FORWARD_FAILURES for w in warnings) or any(n <= 0 for n in counts):
            issues[expiry] = next((w for w in warnings if w in FORWARD_FAILURES),
                                  "missing_call_put_pair_for_forward")
            continue
        yield parts[0].model_copy(update=dict(
            quotes=[q for c in parts for q in c.quotes], forward_warnings=warnings,
            dte=next(iter(dtes), None), forward_sample_count=next(iter(counts), None),
        ))


def verified_slices(record, as_of, *, expirations=None, sides=None, issues=None):
    """Validate slices and invert direct quotes once, before any strike interpolation."""
    # An unsuccessful 25-delta selection can still leave a usable observed chain.
    if (not record or not rate_available(record)
            or record.status not in {"valid", "missing_25d_call", "missing_25d_put", "delta_too_far"}
            or record.valuation_date != as_of.isoformat() or not positive(record.underlying_price)):
        return
    spot = record.underlying_price
    chains = [c for c in record.chains if c.quotes and c.quality == "filtered_nbbo_local_bsm"]
    if not any(c.expiration == record.expiration for c in chains):
        chains.extend(_legacy_slice(record))
    if issues is None:
        issues = {}
    for chain in _merged_slices(chains, issues):
        if expirations is not None and chain.expiration not in expirations:
            continue
        try:
            tau = year_fraction(as_of, chain.expiration)
        except (ValueError, TypeError):
            continue
        if tau <= 0 or not positive(chain.forward) or not isfinite(chain.carry) or not isfinite(chain.rate):
            issues[chain.expiration] = "forward_estimation_failed"
            continue
        if chain.dte is not None and chain.dte / 365 != tau:
            issues[chain.expiration] = "invalid_expiration"
            continue
        if chain.expiration == record.expiration:
            if record.dte is not None and record.dte / 365 != tau:
                continue
            if not carry_available(record):
                continue
        if not isclose(chain.rate, record.risk_free_rate, rel_tol=0, abs_tol=settings.CARRY_RATE_TOLERANCE):
            issues[chain.expiration] = "inconsistent_forward"
            continue
        if abs((log(chain.forward) - log(spot)) / tau + chain.carry - chain.rate) > settings.CARRY_RATE_TOLERANCE:
            issues[chain.expiration] = "inconsistent_forward"
            continue
        nodes, exact = {}, {}
        for q in chain.quotes:
            if sides is not None and q.option_type not in sides:
                continue
            solved = quote_iv(q, spot, tau, chain.rate, chain.carry)
            if not solved:
                continue
            iv, _ = solved
            key = (q.strike, q.option_type)
            candidate = quote_rank(q, iv)
            if key not in exact or candidate < exact[key]:
                exact[key] = candidate
        # Build smile nodes only from the exact winners, including across fragments.
        for (strike, side), candidate in sorted(exact.items()):
            otm = "call" if strike >= chain.forward else "put"
            rank = (side != otm, candidate[0], candidate[2])
            if strike not in nodes or rank < nodes[strike]:
                nodes[strike] = rank
        if nodes:
            yield tau, chain, {k: r[-1] for k, r in nodes.items()}, exact


def verified_term_cache(record):
    """Used by explicit repair and by writes that may preserve an older term."""
    if not record.term_expiration:
        return False
    for tau, chain, _, exact in verified_slices(
            record, date.fromisoformat(record.valuation_date), expirations={record.term_expiration}):
        count, failure = calendar_evidence(chain, exact, record.underlying_price, tau)
        return positive(count) and failure is None
    return False


def primary_smile_nodes(record, as_of):
    if not record:
        return []
    for _, _, nodes, _ in verified_slices(record, as_of, expirations={record.expiration}):
        return [dict(strike=k, iv=iv) for k, iv in nodes.items()]
    return []


def resolve(record, strike, expiry, kind, as_of):
    if not record or not positive(strike) or kind not in ("call", "put"):
        return None
    spot, t = record.underlying_price, year_fraction(as_of, expiry)
    if t <= 0:
        return None
    slices = {}
    for tau, chain, nodes, exact in verified_slices(record, as_of):
        if tau == t and (strike, kind) in exact:
            _, mid, iv, bid, ask = exact[strike, kind]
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
                quote_quality=direct_quality(record, chain, strike, kind),
            )
        slices[tau] = chain, nodes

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
        source_qualities=[left.quality, right.quality],
        quote_quality="local_static_calendar_checked",
    )
