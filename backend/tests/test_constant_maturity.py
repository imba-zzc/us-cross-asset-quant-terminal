"""Synthetic chains only. Exercise actual refresh, audit and projection paths."""
from datetime import date, timedelta
from math import sqrt

import pytest
from sqlalchemy import create_engine, text
from app.db.models import OptionSkewRecordDB

from app.analytics.constant_maturity import total_variance_iv
from app.analytics.option_selection import maturity_bracket
from app.config import settings
from app.db.database import init_db
from app.db.repository import get_record_for_symbol_date, upsert_records, get_rolling_52w_bounds
from app.db.score_projection import score_incoming
from app.providers.mock import MockMarketDataProvider
from app.services.refresh_service import RefreshService

DAY = "2025-04-01"


def expiry(days):
    return (date.fromisoformat(DAY) + timedelta(days=days)).isoformat()


class Market(MockMarketDataProvider):
    def __init__(self, days, missing=None):
        super().__init__()
        self.days, self.missing, self.fetched = days, missing, []

    def get_expirations(self, *args):
        return [expiry(d) for d in self.days]

    def get_option_chain_eod(self, symbol, expiration, day):
        self.fetched.append(expiration)
        if expiration == self.missing:
            return []
        return super().get_option_chain_eod(symbol, expiration, day)


def process(provider):
    rec = RefreshService().process_symbol(provider, "NVDA", DAY, provider.get_risk_free_rate(DAY), True)
    rec.provider = "offline_fixture"
    return rec


def test_variance_math():
    assert total_variance_iv(.25, .25, 21, 42, 30) == (.25, None)
    assert total_variance_iv(.2, .3, 25, 35, 30) == (sqrt(2.075 / 30), None)
    assert total_variance_iv(.4, .2, 25, 35, 30) == (None, "calendar_variance_inversion")
    assert total_variance_iv(None, .2, 25, 35, 30) == (None, "constant_maturity_unavailable")
    assert maturity_bracket([expiry(30)], DAY, 30, 21, 45) == [(expiry(30), 30, 1.)]


def test_constant_refresh_audit_and_mixed_rank(monkeypatch, db_session, api_client):
    monkeypatch.setattr(settings, "CONSTANT_MATURITY_ENABLED", True)
    market = Market([45, 33, 27, 21, 90])
    rec = process(market)
    assert rec.status == "valid", rec.warnings
    assert market.fetched == [expiry(27), expiry(33), expiry(90)]
    assert rec.term_method == "constant_maturity_total_variance"
    assert rec.implied_forward is rec.implied_carry is rec.expiration is None
    assert rec.raw_put_skew == rec.put_25d_iv - rec.call_25d_iv
    a, b = rec.term_inputs
    assert a.weight == b.weight == .5
    for leg in (a, b):
        assert leg.implied_forward and leg.implied_carry is not None and leg.risk_free_rate is not None
        assert leg.put_contract_details.source_contracts[0].ask > 0
    assert rec.atm_iv == pytest.approx(sqrt((27*a.atm_iv**2 + 33*b.atm_iv**2)/60))
    legacy = rec.model_copy(update=dict(valuation_date=expiry(-1), term_method="single_expiry", term_inputs=[]))
    upsert_records(db_session, [legacy])
    monkeypatch.setattr(settings, "MIN_HISTORY_FOR_ROLLING_52W", 1)
    assert score_incoming(db_session, [rec], DAY, False).iv_rank(DAY, rec.symbol) is None
    upsert_records(db_session, [rec])
    saved = get_record_for_symbol_date(db_session, rec.symbol, DAY)
    assert saved.term_inputs == saved.call_contract_details.term_inputs == rec.term_inputs
    detail = api_client.get(f"/api/ticker/NVDA?valuation_date={DAY}").json()
    assert detail["term_method"] == rec.term_method
    assert detail["term_inputs"] == detail["put_contract_details"]["term_inputs"]
    assert detail["term_inputs"][1]["call_contract_details"]["source_contracts"][0]["bid"] == (
        b.call_contract_details.source_contracts[0].bid)
    assert saved.iv_rank is saved.skew_rank_52w is None
    assert "mixed_term_methods" in saved.warnings
    assert get_rolling_52w_bounds(db_session, [rec.symbol], DAY) == {}
    assert get_record_for_symbol_date(db_session, rec.symbol, expiry(-1)).iv_rank == 50.


@pytest.mark.parametrize("market", [Market([25]), Market([25, 35, 40], expiry(35))])
def test_never_fall_back(monkeypatch, market):
    monkeypatch.setattr(settings, "CONSTANT_MATURITY_ENABLED", True)
    rec = process(market)
    assert rec.atm_iv is rec.put_25d_iv is rec.call_25d_iv is rec.raw_put_skew is None
    assert "constant_maturity_unavailable" in rec.warnings
    assert expiry(40) not in market.fetched


def test_exact_match_and_reuse(monkeypatch):
    market = Market([30])
    single = process(market)
    assert single.term_method == "single_expiry" and single.status == "valid"
    monkeypatch.setattr(settings, "CONSTANT_MATURITY_ENABLED", True)
    monkeypatch.setattr(settings, "TERM_MIN_DTE", 30)
    market.fetched.clear()
    exact = process(market)
    assert market.fetched == [expiry(30)]
    assert exact.term_inputs[0].weight == 1
    for field in ("atm_iv", "put_25d_iv", "call_25d_iv", "raw_put_skew"):
        assert getattr(exact, field) == getattr(single, field)


def test_upgrade_existing_rows():
    engine = create_engine("sqlite:///:memory:")
    init_db(engine)
    with engine.begin() as conn:
        conn.execute(OptionSkewRecordDB.__table__.insert().values(symbol="TEST", valuation_date=DAY))
        for col in ("term_inputs_json", "term_method"):
            conn.execute(text(f"ALTER TABLE option_skew_records DROP COLUMN {col}"))
    init_db(engine)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT term_method, term_inputs_json FROM option_skew_records")).one() == (
            "single_expiry", None)


def test_inversion_only_invalidates_affected_wing(monkeypatch):
    from app.analytics.constant_maturity import combine_terms
    from app.models.dashboard import TickerSkewRecord

    left, right = (process(Market([days])) for days in (25, 35))
    left.put_25d_iv, right.put_25d_iv = .6, .2
    record = TickerSkewRecord(symbol="NVDA", valuation_date=DAY, dte=30,
                              term_method="constant_maturity_total_variance")
    result = combine_terms(record, [(left, .5), (right, .5)])
    assert "calendar_variance_inversion" in result.warnings
    assert result.put_25d_iv is result.raw_put_skew is None
    assert result.call_25d_iv and result.atm_iv


def test_upgrade_plan_recognizes_pre_maturity_v2(tmp_path):
    from app.scripts.upgrade_integrity import migrate

    path = tmp_path / "snapshot"
    engine = create_engine("sqlite:///" + path.as_posix())
    init_db(engine)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE option_skew_records DROP COLUMN term_method"))
    engine.dispose()
    before = path.read_bytes()
    assert migrate(path)["missing_term_columns"] == ["term_method"]
    assert before == path.read_bytes()
    result = migrate(path, apply=True)
    assert result["backup"] and not result["missing_term_columns"]
    assert "backup" not in migrate(path, apply=True)
