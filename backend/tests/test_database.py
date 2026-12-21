import datetime
from app.db.models import OptionSkewRecordDB
from app.db.repository import (
    upsert_records,
    get_latest_valuation_date,
    get_records_for_date,
    get_record_for_symbol_date,
    get_symbol_history,
    get_rolling_52w_bounds,
)
from app.models.dashboard import TickerSkewRecord


def test_database_upsert_and_retrieve(db_session):
    rec1 = TickerSkewRecord(
        symbol="NVDA",
        valuation_date="2026-09-01",
        underlying_price=180.0,
        underlying_price_source="nbbo_mid",
        expiration="2026-10-01",
        dte=30,
        risk_free_rate=0.052,
        rate_source="SOFR",
        implied_forward=180.5,
        implied_carry=0.015,
        put_25d_iv=0.45,
        put_25d_delta=-0.25,
        call_25d_iv=0.38,
        call_25d_delta=0.25,
        atm_iv=0.41,
        raw_put_skew=0.07,
        raw_put_skew_vol_points=7.0,
        skew_score=85.0,
        classification="high",
        provider="ThetaData",
        status="valid",
        warnings=[],
    )

    upsert_records(db_session, [rec1])

    records = get_records_for_date(db_session, "2026-09-01")
    nvda = next((r for r in records if r.symbol == "NVDA"), None)
    assert nvda is not None
    assert nvda.raw_put_skew_vol_points == 7.0
    # Storage still round-trips the write-time snapshot. The API uses raw inputs.
    assert db_session.query(OptionSkewRecordDB).one().classification == "high"
    assert nvda.cross_sectional_percentile == 50.0

    # Single-row lookup
    single = get_record_for_symbol_date(db_session, "NVDA", "2026-09-01")
    assert single is not None
    assert single.symbol == "NVDA"

    # Idempotency / update
    rec1_updated = rec1.model_copy()
    rec1_updated.raw_put_skew_vol_points = 7.5
    rec1_updated.skew_score = 88.0
    upsert_records(db_session, [rec1_updated])

    nvda_after = get_record_for_symbol_date(db_session, "NVDA", "2026-09-01")
    assert nvda_after is not None
    assert nvda_after.raw_put_skew_vol_points == 7.5
    assert db_session.query(OptionSkewRecordDB).one().skew_score == 88.0
    assert nvda_after.cross_sectional_percentile == 50.0
    assert nvda_after.skew_rank_52w != nvda.skew_rank_52w


def test_get_symbol_history_returns_latest_n_chronologically_and_excludes_mock(db_session):
    base = datetime.date(2026, 1, 1)
    recs = []
    for i in range(10):
        d_str = (base + datetime.timedelta(days=i)).isoformat()
        recs.append(
            TickerSkewRecord(
                symbol="AAPL",
                valuation_date=d_str,
                atm_iv=0.25 + i * 0.01,
                raw_put_skew=0.02,
                raw_put_skew_vol_points=2.0 + i * 0.5,
                provider="ThetaData",
                status="valid",
            )
        )
    # Also insert a mock record on a newer date -> must be excluded by default
    recs.append(
        TickerSkewRecord(
            symbol="AAPL",
            valuation_date="2026-02-01",
            atm_iv=0.99,
            raw_put_skew=0.10,
            raw_put_skew_vol_points=10.0,
            provider="MockProvider (DEMO DATA)",
            status="valid",
        )
    )
    upsert_records(db_session, recs)

    hist = get_symbol_history(db_session, "AAPL", limit=3, exclude_mock=True)
    assert [h.valuation_date for h in hist] == ["2026-01-08", "2026-01-09", "2026-01-10"]
    assert get_latest_valuation_date(db_session, exclude_mock=True) == "2026-01-10"


def test_rolling_52w_bounds_from_db(db_session):
    base = datetime.date(2026, 1, 1)
    recs = []
    for i in range(10):
        d_str = (base + datetime.timedelta(days=i)).isoformat()
        recs.append(
            TickerSkewRecord(
                symbol="ORCL",
                valuation_date=d_str,
                atm_iv=0.40 + i * 0.05,  # 0.40 .. 0.85
                raw_put_skew_vol_points=-2.0 + i * 1.5,  # -2.0 .. 11.5
                provider="ThetaData",
                status="valid",
            )
        )
    upsert_records(db_session, recs)

    bounds = get_rolling_52w_bounds(
        db_session,
        symbols=["ORCL"],
        as_of_date="2026-01-10",
        min_samples=5,
    )
    assert "ORCL" in bounds
    assert bounds["ORCL"]["iv_low"] == 0.4
    assert bounds["ORCL"]["iv_high"] == 0.85
    assert bounds["ORCL"]["skew_low"] == -2.0
    assert bounds["ORCL"]["skew_high"] == 11.5
