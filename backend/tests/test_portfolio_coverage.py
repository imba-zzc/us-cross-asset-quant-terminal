"""Offline fixtures. No observed market data or production database is needed."""
import datetime as dt
import math

import pytest
from scipy.stats import norm

from app.analytics.market_calendar import add_us_business_days
from app.analytics.portfolio import beta_and_corr, aligned_returns
from app.analytics.pricing import bsm_price, bsm_delta
from app.config import settings
from app.db.models import PortfolioPositionDB
from app.db.repository import upsert_records
from app.models.dashboard import TickerSkewRecord
from app.services.workspace_service import compute_portfolio_risk_summary

DAY = "2026-01-15"


def row(symbol="AMD", **kwargs):
    return TickerSkewRecord(**dict(dict(symbol=symbol, valuation_date=DAY, status="valid",
        underlying_price=100, atm_iv=.25, implied_carry=0.0, risk_free_rate=0.0,
        put_25d_iv=.30, call_25d_iv=.20, raw_put_skew_vol_points=10.0), **kwargs))


def add(db, symbol="AMD", option=False, quantity=1, expiration="2026-02-20"):
    db.add(PortfolioPositionDB(symbol=symbol, quantity=quantity, asset_type="option" if option else "stock",
           option_type="call" if option else None, strike=100 if option else None,
           expiration=expiration if option else None))
    db.commit()


def test_no_quotes_never_zero_and_empty_book_is_zero(db_session, api_client):
    assert compute_portfolio_risk_summary(db_session)["totals"]["gross_exposure_usd"] == 0
    add(db_session, option=True)
    report = api_client.get("/api/portfolio/risk").json()
    assert all(v is None for v in report["totals"].values())
    assert report["tail_hedge"] is None and report["priced_count"] == 0
    assert report["positions"][0]["beta"] is None
    assert "missing_spot" in report["warnings"]
    for exp in [None, "2026-02-31"]:
        res = api_client.post("/api/portfolio/positions", json=dict(symbol="AMD", asset_type="option",
            option_type="call", strike=100, quantity=1, expiration=exp))
        assert res.status_code == 422


@pytest.mark.parametrize("field, value, reason", [
    ("risk_free_rate", None, "missing_rate"), ("rate_source", "FALLBACK_RATE", "missing_rate"),
    ("forward_sample_count", 0, "missing_carry"), ("warnings", ["carry_clamped_fallback"], "missing_carry"),
    ("implied_carry", None, "missing_carry"), ("atm_iv", None, "missing_iv"),
    ("status", "invalid_quote", "missing_iv"), ("underlying_price", 0, "missing_spot"),
])
def test_partial_book_invalidates_dependent_totals(db_session, field, value, reason):
    upsert_records(db_session, [row(**{field: value}), row("SPY")])
    add(db_session, option=True)
    add(db_session, "SPY", quantity=3)
    r = compute_portfolio_risk_summary(db_session)
    assert r["priced_count"] == 1 and reason in r["positions"][0]["warnings"]
    assert r["positions"][1]["delta_usd"] == 300 and r["positions"][1]["vega_usd"] == 0
    assert all(v is None for v in r["totals"].values())
    assert r["regime_exposure"] == {} and r["tail_hedge"] is None


@pytest.mark.parametrize("expiry", ["2026-01-14", DAY, "invalid", None])
def test_expired_or_legacy_invalid_position(db_session, expiry):
    upsert_records(db_session, [row()])
    add(db_session, option=True, expiration=expiry)
    r = compute_portfolio_risk_summary(db_session)
    assert r["positions"][0]["mark_price"] is None
    assert r["positions"][0]["theta_daily_usd"] is None
    assert {"invalid_expiration", "expired"} & set(r["warnings"])


def test_zero_rate_zero_carry_and_netting_are_observations(db_session):
    upsert_records(db_session, [row()])
    add(db_session, option=True)
    add(db_session, option=True, quantity=-1)
    r = compute_portfolio_risk_summary(db_session)
    assert r["totals"]["gross_exposure_usd"] > 0
    assert r["totals"]["net_delta_usd"] == r["totals"]["implied_30d_var95_usd"] == 0
    assert r["totals"]["beta_weighted_delta_usd"] is None


def test_no_substitute_benchmark_no_assumed_correlation(db_session):
    upsert_records(db_session, [row(), row("SPY")])
    add(db_session)
    add(db_session, "SPY")
    r = compute_portfolio_risk_summary(db_session, "QQQ")
    assert r["benchmark"] == "QQQ" and r["tail_hedge"] is None
    assert "correlation_unavailable" in r["warnings"]
    assert r["totals"]["implied_30d_var95_usd"] is None
    assert r["totals"]["gross_exposure_usd"] == 200
    assert all(p["beta"] is None for p in r["positions"])
    assert beta_and_corr([0.0]*20, list(range(20))) == (None, None)


def test_nonsynchronous_prices_do_not_span_gaps():
    assert aligned_returns({"2026-01-15": 10, "2026-01-20": 12}) == {}
    assert set(aligned_returns({"2026-01-16": 10, "2026-01-20": 12})) == {"2026-01-20"}


def test_observed_covariance_and_actual_zero_vega(db_session):
    first = dt.date(2026, 1, 5)
    records = []
    for i in range(settings.PORTFOLIO_MIN_RETURNS+1):
        day = add_us_business_days(first, i).isoformat()
        for sym, multiplier in [("SPY", 1), ("AMD", 2)]:
            records.append(row(sym, valuation_date=day, underlying_price=100*math.exp(.0002*i*i*multiplier)))
    upsert_records(db_session, records)
    add(db_session)
    add(db_session, "SPY")
    r = compute_portfolio_risk_summary(db_session)
    assert r["positions"][0]["beta"] == 2 and r["totals"]["vega_usd"] == 0
    assert r["correlation_samples"] == settings.PORTFOLIO_MIN_RETURNS
    assert r["totals"]["implied_30d_1sigma_usd"] == pytest.approx(
        r["totals"]["net_delta_usd"]*.25*math.sqrt(30/365), abs=.01)
    assert r["tail_hedge"] is None  # no observed put contract


def test_scalar_normal_cdf_matches_previous_pricing():
    for k in (30, 95, 100, 135, 250):
        for t in (1/365, 30/365, 90/365, 1):
            d1 = (math.log(100/k) + (.04-.015+.5*.3**2)*t)/(.3*math.sqrt(t))
            d2 = d1 - .3*math.sqrt(t)
            for opt, sign in [("call", 1), ("put", -1)]:
                value = sign*(100*math.exp(-.015*t)*norm.cdf(sign*d1) - k*math.exp(-.04*t)*norm.cdf(sign*d2))
                assert bsm_price(100,k,t,.04,.015,.3,opt) == pytest.approx(value, abs=1e-12)
                assert bsm_delta(100,k,t,.04,.015,.3,opt) == pytest.approx(
                    math.exp(-.015*t)*(norm.cdf(d1)-(opt=="put")), abs=1e-12)
