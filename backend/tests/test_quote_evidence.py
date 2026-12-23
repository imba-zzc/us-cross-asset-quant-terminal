"""Offline quote-selection, parity and persistence regressions."""
from datetime import date, timedelta
from math import exp
import random

import pytest

from app.analytics.advanced_vol import build_strategy_template, StrategyUnavailable
from app.analytics.forward import estimate_implied_forward_and_carry
from app.analytics.option_selection import calculate_atm_iv, calculate_chain_iv_and_deltas
from app.analytics.pricing import bsm_price
from app.analytics.quality import carry_available
from app.analytics.volatility_surface import resolve
from app.db.models import OptionSkewRecordDB
from app.db.repository import get_record_for_symbol_date, upsert_records, decode_chains
from app.models.market_data import OptionEODObservation
from app.providers.mock import MockMarketDataProvider
from app.services.refresh_service import RefreshService
from app.services.option_repair import needs_surface, patch_surface

DAY = "2025-04-01"


class Permuted(MockMarketDataProvider):
    def __init__(self, seed):
        super().__init__()
        self.seed = seed

    def get_option_chain_eod(self, symbol, expiration, valuation_date):
        rows = super().get_option_chain_eod(symbol, expiration, valuation_date)
        for q in rows.copy():
            if q.strike not in (165, 180, 195):
                continue
            rows += [q, q.model_copy(update={"ask": q.ask + 1, "mid": (q.bid + q.ask + 1)/2}),
                     q.model_copy(update={"ask": float("nan")}),
                     q.model_copy(update={"bid": 999, "ask": 999, "mid": 999, "volume": 77777}),
                     q.model_copy(update={"dte": q.dte + 1, "bid": 1, "ask": 1, "mid": 1})]
        if self.seed is None:
            rows.reverse()
        else:
            random.Random(self.seed).shuffle(rows)
        return rows


def process(provider):
    return RefreshService().process_symbol(provider, "NVDA", DAY, provider.get_risk_free_rate(DAY), True)


@pytest.mark.parametrize("seed", [None, 31, 91])
def test_both_months_permuted_and_persisted(seed, db_session):
    base, result = process(MockMarketDataProvider()), process(Permuted(seed))
    assert result.status == "valid" and result.atm_iv == pytest.approx(.4256627137839964, abs=1e-10)
    assert result.raw_put_skew_vol_points == pytest.approx(6.8358, abs=.0001)
    assert result.forward_sample_count > 0 and result.iv_90d > 0
    for field in ("implied_forward", "implied_carry", "forward_sample_count", "forward_dispersion",
                  "atm_iv", "iv_90d", "put_25d_iv", "call_25d_iv", "raw_put_skew", "chains",
                  "put_contract_details", "call_contract_details", "smile_points", "put_volume", "call_volume"):
        assert getattr(base, field) == getattr(result, field)
    result.provider = "SYNTHETIC_OFFLINE"
    upsert_records(db_session, [result])
    cached = get_record_for_symbol_date(db_session, "NVDA", DAY)
    assert cached.chains == base.chains
    for template in ["calendar_spread", "short_strangle"]:
        legs = build_strategy_template(template, cached)
        assert legs == build_strategy_template(template, base)
        for leg in legs:
            assert leg["entry_price"] == (leg["bid"] + leg["ask"]) / 2
    assert all(c.forward_sample_count > 0 for c in cached.chains)


def test_sparse_parity_and_equal_spread_ties():
    def quote(side, bid, ask):
        return OptionEODObservation(underlying="TEST", valuation_date=DAY, expiration="2025-05-01",
                                    strike=100, dte=30, option_type=side, bid=bid, ask=ask, mid=(bid+ask)/2)
    rows = [quote("call", 3, 3), quote("call", 4, 4), quote("put", 3, 3)]
    for order in [rows, rows[::-1]]:
        f, q, count, _, warnings = estimate_implied_forward_and_carry(order, 100, 30/365, 0)
        assert (f, q, count, warnings) == (100, 0, 1, [])
        solved = calculate_chain_iv_and_deltas(order, 100, 30/365, 0, 0)
        assert len(solved) == 2 and all(c.bid == 3 for c in solved)
        lower, upper = [solved[0].model_copy(update={"strike": k, "iv": k / 100}) for k in (99, 101)]
        assert calculate_atm_iv([upper, lower], 100)[0] == .99


def test_legacy_fragments_merge_before_side_filter_and_mark(db_session, quoted_terms):
    rec = quoted_terms()
    far = rec.chains.pop()
    calls = [q for q in far.quotes if q.option_type == "call"]
    puts = [q for q in far.quotes if q.option_type == "put"]
    winner = next(q for q in puts if q.strike == 150)
    wide = winner.model_copy(update={"ask": winner.ask + .5})
    for parts in ([calls + [wide], puts], [puts, calls + [wide]]):
        rec.chains = [rec.chains[0], *(far.model_copy(update={"quotes": p}) for p in parts)]
        upsert_records(db_session, [rec])
        stored = get_record_for_symbol_date(db_session, "TEST", DAY)
        leg = build_strategy_template("calendar_spread", stored)[1]
        mark = resolve(stored, 150, far.expiration, "put", date.fromisoformat(DAY))
        assert leg["entry_price"] == mark["mark_price"] == (winner.bid + winner.ask)/2
        assert leg["forward_sample_count"] > 0


@pytest.mark.parametrize("kind", ["no_call", "different_strike", "wide", "zero_count", "clamped", "inconsistent"])
def test_calendar_legacy_or_explicit_bad_evidence(api_client, db_session, quoted_terms, kind):
    rec = quoted_terms()
    far = rec.chains[1]
    far.quotes = [q for q in far.quotes if q.strike == 150]
    call = next(q for q in far.quotes if q.option_type == "call")
    if kind == "no_call":
        far.quotes.remove(call)
    if kind == "different_strike":
        call.strike += 1
    if kind == "wide":
        call.bid = 0
    if kind == "zero_count":
        far.forward_sample_count = 0
    if kind == "clamped":
        far.forward_warnings = ["carry_clamped_fallback"]
    if kind == "inconsistent":
        # Algebraically self-consistent F/q, inconsistent with the actual pair.
        far.carry = 0
        far.forward = rec.underlying_price * exp(far.rate * 90/365)
    upsert_records(db_session, [rec])
    before = db_session.query(OptionSkewRecordDB).one().chains_v2
    res = api_client.post("/api/ticker/TEST/strategy/evaluate", json={"template_id": "calendar_spread"})
    assert res.status_code == 422
    detail = res.json()["detail"]
    assert detail["code"] == "no_valid_quote" and detail["leg"] == "far"
    assert detail["reason"] == {"inconsistent": "inconsistent_forward", "clamped": "carry_clamped_fallback"}.get(
        kind, "missing_call_put_pair_for_forward")
    assert "payoff_curve" not in res.json()
    db_session.expire_all()
    assert db_session.query(OptionSkewRecordDB).one().chains_v2 == before
    assert len(build_strategy_template("put_spread", rec)) == 2


def test_zero_carry_real_pair_and_front_single_side(quoted_terms):
    rec = quoted_terms()
    far = rec.chains[1]
    far.carry, far.forward = 0, rec.underlying_price * exp(far.rate * 90/365)
    far.quotes = [q for q in far.quotes if q.strike == 150]
    for q in far.quotes:
        mid = bsm_price(150, q.strike, 90/365, far.rate, 0, q.iv, q.option_type)
        q.mid, q.bid, q.ask = mid, mid-.01, mid+.01
    leg = build_strategy_template("calendar_spread", rec)[1]
    assert leg["carry"] == 0 and leg["forward_sample_count"] == 1
    rec.chains[0].quotes = [q for q in rec.chains[0].quotes if q.option_type == "put"]
    with pytest.raises(StrategyUnavailable) as err:
        build_strategy_template("calendar_spread", rec)
    assert err.value.detail["leg"] == "front"
    assert len(build_strategy_template("put_spread", rec)) == 2


class FarFailure(MockMarketDataProvider):
    second = False

    def get_expirations(self, symbol, valuation_date):
        exps = super().get_expirations(symbol, valuation_date)
        if self.second:
            exps.append((date.fromisoformat(valuation_date)+timedelta(days=98)).isoformat())
        return exps

    def get_option_chain_eod(self, symbol, expiration, valuation_date):
        rows = super().get_option_chain_eod(symbol, expiration, valuation_date)
        if rows[0].dte == 91:
            return [q for q in rows if q.option_type == "put"]
        return rows


def test_try_second_candidate_and_repair(db_session):
    provider = FarFailure()
    rec = process(provider)
    assert rec.status == "valid" and carry_available(rec)
    assert rec.iv_90d is rec.term_slope_30_90 is None
    assert any(w.endswith("missing_call_put_pair_for_forward") for w in rec.warnings)
    with pytest.raises(StrategyUnavailable) as err:
        build_strategy_template("calendar_spread", rec)
    assert err.value.detail["reason"] == "missing_call_put_pair_for_forward"
    rec.provider = "SYNTHETIC_OFFLINE"
    upsert_records(db_session, [rec])
    provider.second = True
    valid = process(provider)
    assert valid.term_dte == 98 and valid.iv_90d > 0
    assert build_strategy_template("calendar_spread", valid)[1]["dte"] == 98
    row = db_session.query(OptionSkewRecordDB).one()
    assert needs_surface(row)
    patch = patch_surface(row, provider)
    assert patch["term_dte"] == 98
    assert decode_chains(patch["chains_v2"])[-1].forward_sample_count > 0


def test_existing_scalar_cannot_hide_one_sided_legacy_cache_during_repair(db_session):
    provider = MockMarketDataProvider()
    rec = process(provider)
    rec.provider = "OFFLINE"
    far = rec.chains[-1]
    far.forward_sample_count = None
    far.quotes = [q for q in far.quotes if q.option_type == "put"]
    upsert_records(db_session, [rec])
    row = db_session.query(OptionSkewRecordDB).one()
    original = row.chains_v2
    assert needs_surface(row)
    repaired = patch_surface(row, provider)
    assert row.chains_v2 == original and row.iv_90d == rec.iv_90d
    fixed = decode_chains(repaired["chains_v2"])
    assert len(fixed) == 2 and fixed[-1].forward_sample_count > 0
    rec.chains = fixed
    assert build_strategy_template("calendar_spread", rec)[1]["strike"] == 180


def test_failed_refresh_cannot_restore_old_unverified_term(db_session):
    rec = process(MockMarketDataProvider())
    rec.provider = "OFFLINE"
    rec.chains[-1].quotes = [q for q in rec.chains[-1].quotes if q.option_type == "put"]
    rec.chains[-1].forward_sample_count = None
    upsert_records(db_session, [rec])
    failed = process(FarFailure())
    failed.provider = rec.provider
    upsert_records(db_session, [failed])
    stored = get_record_for_symbol_date(db_session, rec.symbol, DAY)
    assert stored.iv_90d is stored.term_slope_30_90 is None
    assert stored.status == "valid" and len(build_strategy_template("put_spread", stored)) == 2
    with pytest.raises(StrategyUnavailable):
        build_strategy_template("calendar_spread", stored)


def test_new_unpaired_front_cannot_be_presented_as_parity(db_session):
    class Unpaired(MockMarketDataProvider):
        def get_option_chain_eod(self, *args):
            return [q for q in super().get_option_chain_eod(*args) if q.option_type == "put"]
    rec = process(Unpaired())
    assert rec.forward_sample_count == 0 and rec.status == "missing_carry"
    assert rec.implied_carry is rec.atm_iv is rec.iv_90d is None
    assert "missing_call_put_pair_for_forward" in rec.warnings
    upsert_records(db_session, [rec])
    stored = db_session.query(OptionSkewRecordDB).one()
    assert stored.status == "missing_carry"
    assert stored.implied_forward is stored.implied_carry is stored.forward_dispersion is None
