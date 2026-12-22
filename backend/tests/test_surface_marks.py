from datetime import date, timedelta
from types import SimpleNamespace
import math
import pytest
from app.analytics.portfolio import mark_position
from app.analytics.pricing import bsm_price, bsm_greeks
from app.providers.mock import MockMarketDataProvider
from app.services.refresh_service import refresh_service
from app.models.dashboard import TickerSkewRecord, ContractDetail

DAY = date(2025, 4, 1)


def exp(n):
    return (DAY + timedelta(days=n)).isoformat()


def pos(k, kind="call", n=29):
    return SimpleNamespace(
        asset_type="option",
        strike=k,
        option_type=kind,
        expiration=exp(n),
        quantity=2,
        avg_cost=1,
        symbol="NVDA",
    )


@pytest.mark.parametrize(
    "k,kind,mid", [(165, "put", 3.63), (170, "put", 5.04), (190, "call", 3.95), (195, "call", 2.57)]
)
def test_nvda_mock_exact(k, kind, mid):
    p = MockMarketDataProvider()
    rec = refresh_service.process_symbol(p, "NVDA", exp(0), p.get_risk_free_rate(exp(0)), True)
    fields, errors = mark_position(pos(k, kind), rec, DAY)
    assert fields["mark_price"] == pytest.approx(mid, abs=0.0051)
    exact = next(q for q in rec.chains[0].quotes if q.strike == k and q.option_type == kind)
    assert fields["mark_price"] == (exact.bid + exact.ask) / 2
    assert fields["mark_method"] == "market_quote" and fields["confidence"] == "high"
    assert fields["market_value_usd"] == pytest.approx(fields["mark_price"] * 200)
    assert fields["unrealized_pnl_usd"] == pytest.approx((fields["mark_price"] - 1) * 200)
    g = bsm_greeks(
        rec.underlying_price, k, 29 / 365, rec.risk_free_rate, rec.implied_carry, fields["iv_used"], kind
    )
    assert fields["delta_usd"] == pytest.approx(g["delta"] * 200 * rec.underlying_price)
    assert len(rec.chains) == 2


def fixture(rate=0, vols=(0.25, 0.25, 0.25), far=0.30):
    from app.analytics.volatility_surface import Chain

    rec = TickerSkewRecord(
        symbol="NVDA",
        valuation_date=exp(0),
        underlying_price=100,
        atm_iv=0.4,
        risk_free_rate=rate,
        implied_carry=rate,
    )
    for n, sigmas in ((30, vols), (90, (far,) * 3)):
        quotes = []
        for k, iv in zip((90, 100, 110), sigmas):
            kind = "put" if k < 100 else "call"
            mid = bsm_price(100, k, n / 365, rate, rate, iv, kind)
            quotes.append(
                ContractDetail(
                    strike=k,
                    option_type=kind,
                    bid=mid - 0.01,
                    ask=mid + 0.01,
                    mid=mid,
                    iv=iv,
                    delta=bsm_greeks(100, k, n / 365, rate, rate, iv, kind)["delta"],
                )
            )
        rec.chains.append(Chain(expiration=exp(n), forward=100, rate=rate, carry=rate, quotes=quotes))
    return rec


@pytest.mark.parametrize("rate", [0, -0.01])
def test_smile_and_variance(rate):
    rec = fixture(rate)
    assert mark_position(pos(105, n=30), rec, DAY)[0]["iv_used"] == pytest.approx(0.25)
    f, _ = mark_position(pos(105, n=60), rec, DAY)
    assert f["mark_method"] == "surface_interpolation"
    assert f["iv_used"] == pytest.approx(math.sqrt((30 * 0.25**2 + 90 * 0.3**2) / 120))
    rec = fixture(rate, (0.28, 0.25, 0.24))
    f, _ = mark_position(pos(95, n=30), rec, DAY)
    assert f["mark_method"] == "smile_interpolation"
    assert f["iv_used"] == pytest.approx(0.28 - 0.03 * math.log(95 / 90) / math.log(100 / 90))


@pytest.mark.parametrize("k,n", [(1, 30), (500, 60), (105, 200), (100, 0), (105, 1)])
def test_strict_no_extrapolation(k, n):
    f, _ = mark_position(pos(k, n=n), fixture(), DAY, strict=True)
    assert f["mark_price"] is None and f["mark_method"] == "unavailable"


def test_calendar_and_invalid_quotes():
    rec = fixture(far=0.15, vols=(0.4, 0.4, 0.4))
    assert mark_position(pos(102, n=60), rec, DAY, strict=True)[0]["mark_price"] is None
    rec.chains[0].quotes[1].bid = 200
    rec.chains[0].quotes[1].ask = 201
    f, _ = mark_position(pos(100, n=30), rec, DAY)
    assert f["mark_method"] != "market_quote"
    rec.chains.clear()
    f, errors = mark_position(pos(100, n=30), rec, DAY)
    assert f["confidence"] == "low" and "atm_proxy" in errors
    assert mark_position(pos(100, n=30), rec, DAY, strict=True)[0]["mark_price"] is None


def test_surface_storage_and_api(db_session, api_client):
    from app.db.repository import upsert_records
    from app.db.models import PortfolioPositionDB

    r = fixture()
    upsert_records(db_session, [r])
    db_session.add(
        PortfolioPositionDB(
            asset_type="option", quantity=1, symbol="NVDA", strike=100, expiration=exp(30), option_type="call"
        )
    )
    db_session.commit()
    db_session.expire_all()
    result = api_client.get("/api/portfolio/risk?strict=true").json()
    assert result["positions"][0]["mark_method"] == "market_quote"
    assert result["positions"][0]["iv_used"] == pytest.approx(0.25)
    assert result["totals"]["market_value_usd"] == pytest.approx(100 * r.chains[0].quotes[1].mid, abs=0.0051)


def test_duplicate_strike_selection_and_true_arbitrage():
    r = fixture()
    quotes = r.chains[0].quotes
    duplicate = quotes[1].model_copy(update={"bid": 1, "ask": 1.4, "mid": 1.2})
    quotes.insert(0, duplicate)
    a = mark_position(pos(100, n=30), r, DAY)[0]
    quotes.reverse()
    assert mark_position(pos(100, n=30), r, DAY)[0] == a
    assert a["iv_used"] == pytest.approx(0.25)
    r.chains[0].quotes = [duplicate.model_copy(update={"bid": 150, "ask": 151, "mid": 150.5})]
    assert mark_position(pos(100, n=30), r, DAY, strict=True)[0]["mark_price"] is None


def test_invalid_mid_and_stale_chain_dont_mask_unavailable():
    r = fixture()
    assert mark_position(pos(100, n=30), r, DAY + timedelta(days=1))[0]["mark_price"] is None
    for c in r.chains:
        c.quotes.clear()
    assert mark_position(pos(100, n=30), r, DAY, strict=True)[0]["mark_price"] is None
