from app.providers.mock import MockMarketDataProvider
from app.services.refresh_service import RefreshService


def test_partial_refresh_handles_failure(db_session):
    provider = MockMarketDataProvider()
    refresh_svc = RefreshService()

    # TEST_UNAVAIL is intentionally configured with spot=0 in MockMarketDataProvider to simulate unavailable ticker
    test_symbols = ["AAPL", "NVDA", "MSFT", "AMZN", "TEST_UNAVAIL"]
    records = refresh_svc.run_refresh_sync(
        db_session,
        provider,
        valuation_date="2026-09-01",
        target_symbols=test_symbols
    )

    assert len(records) == 5

    valid_records = [r for r in records if r.status == "valid"]
    unavail_records = [r for r in records if r.status != "valid"]

    assert len(valid_records) == 4
    assert len(unavail_records) == 1
    assert unavail_records[0].symbol == "TEST_UNAVAIL"

    # Valid records must have computed scores
    for r in valid_records:
        assert r.skew_score is not None
        assert r.raw_put_skew_vol_points is not None
        assert r.classification in ["high", "balanced", "low"]

    # Unavailable record must have None score and classification "unavailable"
    assert unavail_records[0].skew_score is None
    assert unavail_records[0].classification == "unavailable"
