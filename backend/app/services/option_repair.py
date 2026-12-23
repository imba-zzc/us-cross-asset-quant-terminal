"""Incremental repairs of delayed EOD snapshots. Network access stays outside write transactions."""
from __future__ import annotations

import json
from collections import Counter

from ..analytics.quality import carry_available, parse_smile, positive, rate_available, sessions, smile_source, valid_term
from ..analytics.option_selection import filter_valid_quotes, calculate_chain_iv_and_deltas
from ..analytics.pricing import year_fraction
from ..analytics.volatility_metrics import extract_iv_smile_points
from ..analytics.volatility_surface import verified_term_cache
from ..config import settings
from ..db.models import OptionSkewRecordDB as Row
from ..models.dashboard import TickerSkewRecord
from ..db.repository import MOCK_PROVIDER_PREFIX, record_to_db, db_to_record, encode_chains, decode_chains
from .refresh_service import apply_universe_scoring, refresh_service


class Window:
    """Reuse the standard refresh engine with only the expiries listed on each EOD."""
    def __init__(self, provider, chains):
        self.provider = provider
        self.chains = chains

    def get_provider_metadata(self):
        return self.provider.get_provider_metadata()

    def get_underlying_eod(self, symbol, valuation_date):
        return self.provider.get_underlying_eod(symbol, valuation_date)

    def get_expirations(self, symbol, valuation_date):
        return sorted(self.chains.get(valuation_date, {}))

    def get_option_chain_eod(self, symbol, expiration, valuation_date):
        reader = self.chains.get(valuation_date, {}).get(expiration)
        if not reader:
            return []
        return [q for q in reader() if q.valuation_date == valuation_date and q.expiration == expiration
                and q.underlying == symbol]


def _supported_term(row, chains):
    if not valid_term(row) or not any(c.expiration == row.term_expiration for c in chains):
        return False
    record = db_to_record(row)
    record.chains = chains
    return verified_term_cache(record)


def needs_surface(row, term=True):
    if row.status != "valid" or row.term_method != "single_expiry":
        return False
    chains = decode_chains(row.chains_v2)
    return (not any(c.expiration == row.expiration and c.quotes for c in chains)
            or (term and not _supported_term(row, chains))
            or smile_source(parse_smile(row.smile_points_json)) != "full_chain_smile")


def patch_surface(row, provider, term=True):
    """Compute missing fields on a detached row. Preserve all original 30D anchors."""
    if (row.status != "valid" or not rate_available(row) or not positive(row.underlying_price)
            or not positive(row.atm_iv) or not carry_available(row) or not positive(row.implied_forward) or not row.expiration):
        return {}
    sym, day = row.symbol, row.valuation_date
    patch = {}
    from ..models.dashboard import Chain
    chains = decode_chains(row.chains_v2)
    old_points = parse_smile(row.smile_points_json)
    if not any(c.expiration == row.expiration and c.quotes for c in chains) or smile_source(old_points) != "full_chain_smile":
        chain = provider.get_option_chain_eod(sym, row.expiration, day)
        chain = [q for q in chain if q.valuation_date == day and q.expiration == row.expiration and q.underlying == sym and q.dte == row.dte]
        quotes = filter_valid_quotes(chain, settings.MIN_OPTION_MID, settings.MAX_RELATIVE_SPREAD)
        contracts = calculate_chain_iv_and_deltas(
            quotes, row.underlying_price, year_fraction(day, row.expiration), row.risk_free_rate,
            row.implied_carry, iv_min=settings.IV_MIN, iv_max=settings.IV_MAX)
        if contracts:
            chains = [c for c in chains if c.expiration != row.expiration]
            chains.append(Chain(expiration=row.expiration, forward=row.implied_forward, rate=row.risk_free_rate,
                                carry=row.implied_carry, quotes=contracts, dte=row.dte,
                                forward_sample_count=row.forward_sample_count))
        pts = extract_iv_smile_points(contracts, row.implied_forward)
        if pts and (smile_source(pts) == "full_chain_smile" or len(pts) > len(old_points)):
            patch["smile_points_json"] = json.dumps([p.model_dump() for p in pts], allow_nan=False)
    if term and not _supported_term(row, chains):
        replacements = []
        expirations = provider.get_expirations(sym, day)
        if valid_term(row) and row.term_expiration not in expirations:
            expirations = [row.term_expiration, *expirations]
        iv, expiry, dte = refresh_service._compute_term_iv90(
            provider, sym, day, expirations, row.underlying_price, row.risk_free_rate, chains=replacements)
        if positive(iv):
            chains = [c for c in chains if c.expiration != expiry] + replacements
            patch.update(iv_90d=round(iv, 6), term_expiration=expiry, term_dte=dte,
                         term_slope_30_90=round((row.atm_iv - iv) * 100, 2))
            if row.warnings:
                warnings = json.loads(row.warnings)
                patch["warnings"] = json.dumps([w for w in warnings
                                                if w != "term_90d_unavailable" and not w.startswith("term:")])
    encoded = encode_chains(chains)
    if encoded and encoded != row.chains_v2:
        patch["chains_v2"] = encoded
    return patch


def apply_patch(db, row, patch):
    """Optimistic compare-and-set protects a concurrent refresh from stale repairs."""
    if not patch:
        return False
    fields = ("id", "valuation_date", "symbol", "status", "provider", "underlying_price",
              "expiration", "risk_free_rate", "implied_carry", "implied_forward", "atm_iv", *patch.keys())
    query = db.query(Row).filter_by(**{k: getattr(row, k) for k in fields})
    return query.update(patch, synchronize_session=False) == 1


def repair_window(factory, provider, symbol, start, end, *, apply=False, add_sessions=True):
    meta = provider.get_provider_metadata()
    if meta.name.lower().startswith("mock") or meta.realtime or meta.feed.upper() != "EOD":
        raise ValueError("A non-demo EOD provider is required")
    with factory() as db:
        old = {r.valuation_date: r for r in db.query(Row).filter(
            Row.symbol == symbol, Row.valuation_date.between(start, end))}
        db.expunge_all()
    targets = [d for d in sessions(start, end) if (d not in old and add_sessions) or
               (d in old and not old[d].provider.startswith(MOCK_PROVIDER_PREFIX) and
                (needs_surface(old[d]) or (add_sessions and old[d].status in
                 {"missing_underlying", "no_option_data", "missing_rate", "no_valid_expiration"})))]
    counts = Counter(targets=len(targets))
    if not targets or not apply:
        return counts
    chains = provider.eod_window(symbol, targets[0], targets[-1], settings.MIN_DTE, settings.TERM_MAX_DTE)
    view = Window(provider, chains)
    pending = [d for d in targets if d not in old or (old[d].status != "valid" and
               (d in chains or not positive(old[d].underlying_price)))]
    stocks = provider.preload_underlying_history(symbol, pending[0], pending[-1]) if pending else {}
    for day in targets:
        row = old.get(day)
        if day not in chains:
            counts["no_chain"] += 1
            if row and (row.status == "valid" or positive(row.underlying_price)):
                continue
        if row and row.status == "valid":
            patch = patch_surface(row, view)
            if not patch:
                counts["no_improvement"] += 1
                continue
            with factory() as db:
                if apply_patch(db, row, patch):
                    db.commit()
                    counts["term_added"] += int("iv_90d" in patch)
                    counts["smile_updated"] += int("smile_points_json" in patch)
                else:
                    counts["conflicts"] += 1
            continue

        rate = provider.get_risk_free_rate(day) if day in chains else None
        if not rate or rate.source in {"MISSING_RATE", "FALLBACK_RATE"} or rate.valuation_date > day:
            if day in chains:
                counts["no_rate"] += 1
            price = stocks.get(day) if stocks is not None else provider.get_underlying_eod(symbol, day)
            if (price is None or price.valuation_date != day or price.symbol != symbol or not positive(price.price)):
                counts["no_observation"] += 1
                continue
            reason = "missing_rate" if day in chains else "no_option_data"
            rec = TickerSkewRecord(symbol=symbol, valuation_date=day, status=reason,
                                   underlying_price=price.price, underlying_price_source=price.price_source,
                                   provider=meta.name, warnings=[reason])
        else:
            rec = refresh_service.process_symbol(view, symbol, day, rate, fetch_term_structure=True)
            if not positive(rec.underlying_price) or any("fetch_failed" in w for w in rec.warnings):
                counts["no_observation"] += 1
                continue
        # Never downgrade an existing mark or store errors as a fresh observation.
        if row is not None and rec.status != "valid" and positive(row.underlying_price):
            counts["no_improvement"] += 1
            continue
        with factory() as db:
            apply_universe_scoring(db, [rec], day, merge_existing_for_cross_sectional=True)
            item = record_to_db(rec)
            if row is None:
                if db.query(Row.id).filter_by(symbol=symbol, valuation_date=day).first():
                    counts["conflicts"] += 1
                    continue
                db.add(item)
            elif not apply_patch(db, row, {c.name: getattr(item, c.name) for c in Row.__table__.columns
                                          if c.name not in {"id", "symbol", "valuation_date", "created_at"}}):
                counts["conflicts"] += 1
                continue
            db.commit()
            counts["new_valid" if rec.status == "valid" else "price_only"] += 1
    return counts
