from datetime import date, timedelta
from types import SimpleNamespace
import math
import pytest
from app.analytics.portfolio import mark_position, tail_hedge
from app.analytics.pricing import bsm_price, bsm_greeks
from app.providers.mock import MockMarketDataProvider
from app.services.refresh_service import refresh_service
from app.models.dashboard import TickerSkewRecord, ContractDetail, OptionContractSummary, SmilePoint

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


def legacy_fixture():
    r = fixture()
    near = r.chains.pop(0)
    r.expiration, r.implied_forward, r.dte = near.expiration, near.forward, 30
    left, call, right = near.quotes
    put = call.model_copy(update=dict(option_type="put", delta=-.48, bid=3.10, ask=3.14, mid=3.12))
    r.put_contract_details = OptionContractSummary(target_delta=-.25, source_contracts=[left, put])
    r.call_contract_details = OptionContractSummary(target_delta=.25, source_contracts=[call, right])
    r.smile_source = "full_chain_smile"
    r.smile_points = [SmilePoint(strike=100, option_type="call", moneyness_pct=0, delta=.5,
                                 bucket="atm", bid=3, ask=3.001, iv=.26)]
    return r


def test_display_point_cannot_compete_with_either_side_or_change_interpolation(monkeypatch):
    from app.analytics import volatility_surface
    r = legacy_fixture()
    real_call = r.call_contract_details.source_contracts[0]
    real_put = r.put_contract_details.source_contracts[1]
    seen = []
    original = volatility_surface.quote_iv

    def audit(quote, *args):
        seen.append((quote.bid, quote.ask))
        return original(quote, *args)

    monkeypatch.setattr(volatility_surface, "quote_iv", audit)
    marks = []
    for bid, iv in [(3, .26), (19, 1.68)]:
        point = r.smile_points[0]
        point.bid, point.ask, point.iv = bid, bid + .001, iv
        cases = [pos(100, "call", 30), pos(100, "put", 30), pos(105, n=30), pos(105, n=60)]
        results = [mark_position(p, r, DAY, strict=True)[0] for p in cases]
        assert [m["mark_method"] for m in results] == [
            "market_quote", "market_quote", "smile_interpolation", "surface_interpolation"]
        for m, q in zip(results[:2], [real_call, real_put]):
            assert (m["quote_bid"], m["quote_ask"], m["mark_price"]) == (q.bid, q.ask, (q.bid + q.ask) / 2)
        assert results[2]["iv_used"] == pytest.approx(.25)
        assert results[3]["iv_used"] == pytest.approx(math.sqrt((30 * .25**2 + 90 * .30**2) / 120))
        for m in results[2:]:
            assert m["confidence"] == "medium" and m.get("quote_bid") is m.get("quote_ask") is None
        assert (point.bid, point.ask) not in seen
        marks.append(results)
    assert marks[0] == marks[1]


@pytest.mark.parametrize("bucket", ["atm", None, "reconstructed", "synthetic", "25d_put"])
def test_display_only_is_neither_side_nor_a_hedge(bucket):
    r = legacy_fixture()
    r.chains.clear()
    r.smile_points[0].bucket = bucket
    r.call_contract_details = None
    assert mark_position(pos(100, n=30), r, DAY, strict=True)[0]["mark_method"] == "unavailable"
    assert mark_position(pos(100, "put", 30), r, DAY, strict=True)[0]["mark_price"] == 3.12
    assert tail_hedge(r, 1000, 1000, DAY)[0]["method"] == "market_quote"
    r.put_contract_details = None
    for side in ("put", "call"):
        m, warnings = mark_position(pos(100, side, 30), r, DAY, strict=True)
        assert m["mark_method"] == "unavailable" and m["mark_price"] is None
        assert "no_verified_quote_or_surface" in warnings
    assert tail_hedge(r, 1000, 1000, DAY) == (None, "missing_put_quote")


def test_legacy_wing_requires_known_provenance_and_never_displaces_original():
    r = legacy_fixture()
    point = r.smile_points[0]
    point.bucket, point.delta = "45d_call", .45
    direct = pos(100, n=30)
    # Rounded wing copy with a narrower spread must lose to raw source_contracts.
    assert mark_position(direct, r, DAY, True)[0]["quote_bid"] == r.call_contract_details.source_contracts[0].bid
    r.call_contract_details = r.put_contract_details = None
    wing = mark_position(direct, r, DAY, True)[0]
    assert wing["quote_bid"] == point.bid and wing["quote_quality"] == "legacy_single_contract_wing"
    for source in ("3pt_anchor", "unknown"):
        r.smile_source = source
        assert mark_position(direct, r, DAY, True)[0]["mark_price"] is None


def test_bad_secondary_slice_cannot_downgrade_a_complete_matching_chain():
    import json
    import zlib
    from app.db.repository import decode_chains

    r = legacy_fixture()
    first = fixture().chains[0]
    blob = zlib.compress(json.dumps([{"expiration": exp(90)}, first.model_dump()]).encode())
    r.chains = decode_chains(blob)
    m = mark_position(pos(100, n=30), r, DAY, True)[0]
    assert m["quote_quality"] == first.quality
    assert m["mark_price"] == first.quotes[1].mid
    assert mark_position(pos(105, n=60), r, DAY, True)[0]["mark_price"] is None


@pytest.mark.parametrize("cache", ["absent", "other_expiry", "empty", "corrupt", "complete"])
def test_sqlite_fallback_tracks_source_and_preserves_chart(db_session, api_client, cache):
    from app.db.models import OptionSkewRecordDB, PortfolioPositionDB
    from app.db.repository import get_record_for_symbol_date, upsert_records

    r = legacy_fixture()
    call = r.call_contract_details.source_contracts[0]
    if cache == "empty":
        r.chains.append(fixture().chains[0].model_copy(update={"quotes": []}))
    elif cache == "complete":
        chain = fixture().chains[0]
        call = chain.quotes[1]
        r.chains.append(chain)
        r.call_contract_details.source_contracts[0].bid = 2.84
    elif cache != "other_expiry":
        r.chains.clear()
    db_session.add(PortfolioPositionDB(asset_type="option", symbol=r.symbol, option_type="call",
                                      strike=100, expiration=exp(30), quantity=1))
    upsert_records(db_session, [r])
    if cache == "corrupt":
        db_session.query(OptionSkewRecordDB).one().chains_v2 = b"not-a-zlib-stream"
        db_session.commit()
    db_session.expire_all()
    restored = get_record_for_symbol_date(db_session, r.symbol, exp(0))
    assert restored.smile_points == r.smile_points
    report = api_client.get("/api/portfolio/risk?strict=true").json()
    mark = report["positions"][0]
    assert report["priced_count"] == 1 and mark["mark_method"] == "market_quote"
    assert mark["quote_quality"] == ("filtered_nbbo_local_bsm" if cache == "complete" else "legacy_verified_quotes")
    assert mark["mark_price"] == (call.bid + call.ask) / 2
    assert (mark["quote_bid"], mark["quote_ask"]) == (call.bid, call.ask)


@pytest.mark.parametrize("failure", ["crossed", "spread", "bounds", "invalid_status", "carry", "rate"])
def test_sqlite_unusable_quotes_partial_totals_and_proxy(db_session, api_client, failure):
    from app.db.models import PortfolioPositionDB
    from app.db.repository import upsert_records

    r = legacy_fixture()
    r.chains.clear()
    r.put_contract_details = None
    q = r.call_contract_details.source_contracts[0]
    if failure == "crossed":
        q.bid = q.ask + 1
    elif failure == "spread":
        q.bid = 0
    elif failure == "bounds":
        q.bid, q.ask = 100, 102
    elif failure == "invalid_status":
        r.status = "invalid_quote"
    elif failure == "carry":
        r.implied_carry = .3
    else:
        r.rate_source = "MISSING_RATE"
    db_session.add_all([
        PortfolioPositionDB(asset_type="option", symbol=r.symbol, option_type="call", strike=100,
                            expiration=exp(30), quantity=1),
        PortfolioPositionDB(asset_type="stock", symbol=r.symbol, quantity=1),
    ])
    upsert_records(db_session, [r])
    report = api_client.get("/api/portfolio/risk?strict=true").json()
    assert report["priced_count"] == 1 and all(v is None for v in report["totals"].values())
    assert "no_verified_quote_or_surface" in report["warnings"]
    assert report["positions"][0]["mark_price"] is None and not report["regime_exposure"]
    relaxed = api_client.get("/api/portfolio/risk?strict=false").json()
    m = relaxed["positions"][0]
    if failure in ("invalid_status", "rate", "carry"):
        assert relaxed["priced_count"] == 1 and m["mark_price"] is None
    else:
        assert relaxed["priced_count"] == 2 and "atm_proxy" in m["warnings"]
        assert m["mark_method"] == "local_bsm_atm_proxy" and m["confidence"] == "low"
        assert m.get("quote_bid") is m.get("quote_ask") is None
