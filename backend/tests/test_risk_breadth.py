from datetime import date
import pytest
from app.analytics.market_calendar import add_us_business_days
from app.analytics.scoring import calculate_cross_sectional_percentiles
from app.config import settings
from app.db.models import OptionSkewRecordDB as Row
from app.db.score_projection import score_book
from app.services.analytics_service import get_market_breadth_and_sectors, get_tri_pillar_overview


def test_sixty_names_shock_and_future_invariance(db_session, monkeypatch):
    syms = [f"T{i}" for i in range(60)]
    monkeypatch.setattr(settings, "tickers", syms)
    monkeypatch.setattr(settings, "SKEW_SCORE_METHOD", "cross_sectional_percentile")
    days = [add_us_business_days(date(2025, 1, 2), i).isoformat() for i in range(122)]

    def insert(i, bias):
        db_session.execute(
            Row.__table__.insert(),
            [
                dict(
                    valuation_date=days[i],
                    symbol=s,
                    raw_put_skew_vol_points=j / 10 + bias,
                    atm_iv=0.25,
                    status="valid",
                )
                for j, s in enumerate(syms)
            ],
        )
        db_session.commit()

    for i in range(120):
        insert(i, (i % 10) - 4.5)
    insert(120, 0)

    def read():
        return get_market_breadth_and_sectors(db_session, lookback_days=5)

    a = read()["breadth_series"][-1]
    raw = {s: i / 10 for i, s in enumerate(syms)}
    pct = calculate_cross_sectional_percentiles(raw)
    assert pct == calculate_cross_sectional_percentiles({s: v + 10 for s, v in raw.items()})
    assert sum(p >= 80 for p in pct.values()) == 12
    assert a["high_skew_pct"] == 0 and a["eligible_count"] == 60
    db_session.query(Row).filter_by(valuation_date=days[120]).update(
        {Row.raw_put_skew_vol_points: Row.raw_put_skew_vol_points + 10}
    )
    db_session.commit()
    b = read()
    last = b["breadth_series"][-1]
    assert last["median_skew_vol"] - a["median_skew_vol"] == pytest.approx(10)
    assert last["high_skew_pct"] == 100
    tri = get_tri_pillar_overview(db_session, as_of_date=days[121])
    monkeypatch.setattr(settings, "SKEW_SCORE_METHOD", "52w_rank")
    assert read() == b
    assert get_tri_pillar_overview(db_session, as_of_date=days[121]) == tri
    pair = score_book(db_session).pairs[days[120], syms[0]]
    insert(121, 30)
    assert pair == score_book(db_session).pairs[days[120], syms[0]]
    assert get_market_breadth_and_sectors(db_session, 5, days[120]) == b
    assert get_tri_pillar_overview(db_session, as_of_date=days[121]) == tri


def test_insufficient_dynamic_and_sector(db_session, monkeypatch):
    monkeypatch.setattr(settings, "tickers", ["AMD", "NVDA", "IPO"])
    monkeypatch.setattr(settings, "ticker_metadata", {"AMD": {"sector": "semis"}, "NVDA": {"sector": "cloud"}})
    db_session.add(Row(symbol="AMD", valuation_date="2025-01-03", raw_put_skew_vol_points=0))
    db_session.commit()
    r = get_market_breadth_and_sectors(db_session)
    pt = r["breadth_series"][-1]
    assert pt["high_skew_pct"] is None and pt["median_skew_vol"] == 0
    assert pt["excluded_count"] == 3 and pt["exclusion_reasons"] == {"missing": 2, "insufficient_history": 1}
    assert next(s for s in r["sectors"] if s["sector_id"] == "cloud")["valid_count"] == 0
    assert all(s["regime_shift_count"] is None for s in r["sectors"])
    monkeypatch.setattr(settings, "tickers", ["AMD"])
    assert get_market_breadth_and_sectors(db_session)["breadth_series"][-1]["universe_size"] == 1


def test_midrank_and_robust():
    from app.analytics.breadth import historical

    assert historical(1, [1] * 120)["percentile"] == 50
    assert historical(1, [1] * 120)["z"] is None
    assert historical(1, [1] * 59) is None
    assert historical(0, [-1, 0, 1] * 40 + [1000])["robust_z"] == 0
    assert calculate_cross_sectional_percentiles({"a": 0, "b": 0, "c": 1}) == {"a": 25, "b": 25, "c": 100}


def test_sector_shift_serializes_after_warmup(db_session, monkeypatch, api_client):
    monkeypatch.setattr(settings, "tickers", ["AMD"])
    monkeypatch.setattr(settings, "BREADTH_MIN_HISTORY", 2)
    for i, skew in enumerate([0, 1, 0.5, 2]):
        d = add_us_business_days(date(2025, 4, 1), i).isoformat()
        db_session.add(Row(symbol="AMD", valuation_date=d, raw_put_skew_vol_points=skew, atm_iv=0.25))
    db_session.commit()
    response = api_client.get("/api/analytics/breadth")
    assert response.status_code == 200
    sector = response.json()["sectors"][0]
    assert sector["shift_samples"] == 1 and sector["regime_shift_count"] == 1
    assert sector["high_skew_pct"] == 100
