import csv
from io import StringIO

import pytest

from app import config as app_config
from app.api import config as config_api
from app.config import settings
from app.db.models import OptionSkewRecordDB
from app.db.repository import get_records_for_date, upsert_records
from app.models.dashboard import TickerSkewRecord
from app.services.refresh_service import apply_universe_scoring, refresh_service


DAYS = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08",
        "2026-01-09", "2026-01-12", "2026-01-13"]
CROSS = "cross_sectional_percentile"
ROLLING = "52w_rank"


@pytest.fixture
def scoring(tmp_path, monkeypatch):
    monkeypatch.setattr(config_api, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(settings, "SKEW_SCORE_METHOD", CROSS)
    monkeypatch.setattr(settings, "MIN_HISTORY_FOR_ROLLING_52W", 3)
    monkeypatch.setattr(settings, "SCORE_LOW_MAX", 25)
    monkeypatch.setattr(settings, "SCORE_HIGH_MIN", 80)
    monkeypatch.setattr(settings, "IV_RANK_HIGH_MIN", 60)
    monkeypatch.setattr(settings, "IV_RANK_LOW_MAX", 30)
    monkeypatch.setattr(settings, "skew_ranges", {"AMD": {"low": 0, "high": 10}})
    # .30 maps to 45 at cold start. From day three the constant window scores 50.
    monkeypatch.setattr(settings, "iv_ranges", {"AMD": {"low": .21, "high": .41}})
    monkeypatch.setattr(settings, "tickers", ["AMD", "NVDA", "SPY"])
    monkeypatch.setattr(refresh_service, "_mock_cache", {})


def row(sym, day, skew, **kwargs):
    # Deliberately stale legacy scores must never drive reads, labels or filters.
    return TickerSkewRecord(symbol=sym, valuation_date=day, raw_put_skew_vol_points=skew,
                            skew_score=99, historical_percentile_1y=99, classification="high",
                            iv_classification="high", atm_iv=.3, iv_rank=99,
                            underlying_price=100 + DAYS.index(day) if day in DAYS else 100, **kwargs)


def switch(client, method, **extra):
    res = client.put("/api/config/runtime", json={"skew_score_method": method, **extra})
    assert res.status_code == 200
    assert res.json()["config"]["skew_score_method"] == method


def test_switch_reprojects_all_consumers_without_mutating_legacy_rows(scoring, db_session, api_client):
    rows = []
    for day, value in zip(DAYS, [0, 10, 4, 6, 2, 5, 50]):
        rows.extend([row("AMD", day, value), row("NVDA", day, 1), row("SPY", day, 3)])
    upsert_records(db_session, rows)
    day = DAYS[5]
    for method, score, category, delta in [(CROSS, 100, "high", 50), (ROLLING, 50, "balanced", 30),
                                           (CROSS, 100, "high", 50)]:
        switch(api_client, method)
        dash = api_client.get(f"/api/dashboard?valuation_date={day}").json()
        amd = next(r for r in dash["items"] if r["symbol"] == "AMD")
        assert dash["skew_score_method"] == amd["skew_score_method"] == method
        assert (amd["cross_sectional_percentile"], amd["skew_rank_52w"]) == (100, 50)
        assert amd["historical_percentile_1y"] == 50  # future extreme cannot enter the range
        assert amd["skew_score"] == score and amd["classification"] == category
        assert amd["regime_key"] == f"neutral_{category}"
        assert amd["skew_score_chg_1d"] == delta
        assert amd["skew_score_chg_5d"] == score
        assert amd["iv_classification"] == "neutral"
        assert amd["iv_rank"] == 50
        assert dash["summary"]["high"] == (1 if method == CROSS else 0)
        assert api_client.get(f"/api/ticker/AMD?valuation_date={day}").json()["skew_score"] == score
        hist = api_client.get("/api/ticker/AMD/history").json()["history"]
        assert hist[5]["skew_score"] == score and hist[5]["skew_score_method"] == method
        export = api_client.get(f"/api/dashboard/export?valuation_date={day}")
        csv_row = next(r for r in csv.DictReader(StringIO(export.text)) if r["symbol"] == "AMD")
        assert float(csv_row["skew_score"]) == score and csv_row["skew_score_method"] == method
        assert float(csv_row["skew_rank_52w"]) == 50 and float(csv_row["cross_sectional_percentile"]) == 100
        traj = api_client.get(f"/api/analytics/trajectories?as_of_date={day}&symbols=AMD").json()
        assert traj["trajectories"]["AMD"][-1]["skew_score"] == score
        peers = api_client.get("/api/analytics/compare?symbols=AMD").json()
        assert peers["series"][5]["AMD__skew_score"] == score
        breadth = api_client.get("/api/analytics/breadth").json()["breadth_series"]
        assert breadth[5]["high_skew_pct"] is None  # Five prior sessions cannot establish historical breadth.
        assert breadth[5]["exclusion_reasons"] == {"insufficient_history": 3}
        result = api_client.get("/api/analytics/backtest/custom?symbol=AMD&horizon=1&min_skew_score=80&cooldown_days=0").json()
        assert result["skew_score_method"] == method
        assert result["samples"] == (3 if method == CROSS else 1)
        regimes = api_client.get("/api/analytics/backtest?symbol=AMD&horizons=1").json()
        high = next(r for r in regimes["regimes"] if r["regime_key"] == "neutral_high")
        assert high["horizons"]["1d"]["samples"] == result["samples"]
    assert all(r.skew_score == 99 for r in db_session.query(OptionSkewRecordDB))


def test_threshold_only_change_reclassifies_history_and_mock(scoring, api_client, db_session):
    upsert_records(db_session, [row("AMD", DAYS[0], 5), row("NVDA", DAYS[0], 1), row("SPY", DAYS[0], 8)])
    demo = api_client.get("/api/dashboard?force_mock=true").json()
    switch(api_client, CROSS, score_high_min=50, iv_rank_high_min=50, iv_rank_low_max=46)
    amd = api_client.get("/api/ticker/AMD").json()
    assert amd["iv_rank"] == 45
    assert amd["skew_score"] == 50 and amd["regime_key"] == "low_high"
    assert amd["classification"] == "high" and amd["iv_classification"] == "low"
    switch(api_client, ROLLING)
    again = api_client.get("/api/dashboard?force_mock=true").json()
    assert again["valuation_date"] == demo["valuation_date"]
    assert all(r["skew_score_method"] == ROLLING and r["skew_score"] == r["skew_rank_52w"]
               for r in again["items"])
    assert db_session.query(OptionSkewRecordDB).count() == 3


def test_partial_update_ties_missing_baseline_and_session_invalidation(scoring, db_session, monkeypatch):
    d = DAYS[0]
    upsert_records(db_session, [row("AMD", d, 2), row("NVDA", d, 4),
                                row("FAKE", d, 100, provider="MockProvider (DEMO DATA)"),
                                row("ORCL", d, 100, status="delta_too_far")])
    assert {r.symbol: r.skew_score for r in get_records_for_date(db_session, d)} == {
        "AMD": 0, "NVDA": 100, "ORCL": None}
    update = row("SPY", d, 4)
    apply_universe_scoring(db_session, [update], d, merge_existing_for_cross_sectional=True)
    assert update.skew_score == 75
    upsert_records(db_session, [update])
    records = {r.symbol: r for r in get_records_for_date(db_session, d)}
    assert records["NVDA"].skew_score == records["SPY"].skew_score == 75
    monkeypatch.setattr(settings, "SKEW_SCORE_METHOD", ROLLING)
    records = {r.symbol: r for r in get_records_for_date(db_session, d)}
    assert records["AMD"].skew_score == 20
    assert records["AMD"].skew_range_source == "config_baseline"
    assert records["AMD"].historical_percentile_1y is None
    assert records["NVDA"].skew_score is None and records["NVDA"].classification == "unavailable"
    assert "insufficient_history_for_skew_rank" in records["NVDA"].warnings


def test_rolling_boundary_overwrite_and_no_false_daily_change(scoring, db_session, api_client):
    upsert_records(db_session, [row("AMD", "2025-01-05", -20), row("AMD", DAYS[0], 0),
                                row("AMD", DAYS[1], 10), row("AMD", DAYS[3], 3)])
    switch(api_client, ROLLING)
    record = api_client.get("/api/ticker/AMD").json()
    assert record["skew_score"] == 30
    assert record["skew_score_chg_1d"] is None and not record["regime_shifted"]
    # A historical price correction must also affect later rolling ranges.
    upsert_records(db_session, [row("AMD", DAYS[1], 5)])
    assert api_client.get("/api/ticker/AMD").json()["skew_score"] == 60
    replacement = row("AMD", DAYS[3], 1)
    apply_universe_scoring(db_session, [replacement], DAYS[3])
    assert replacement.skew_score == 20 and replacement.skew_range_source == "db_rolling_52w"


def test_saved_method_survives_restart_unless_explicitly_overridden(scoring, api_client, tmp_path, monkeypatch):
    monkeypatch.setattr(app_config, "CONFIG_DIR", tmp_path)
    monkeypatch.delenv("SKEW_SCORE_METHOD", raising=False)
    switch(api_client, ROLLING)
    switch(api_client, CROSS)

    def startup_method():
        fresh = app_config.Settings(_env_file=tmp_path / ".env")
        fresh.load_configs()
        return fresh.SKEW_SCORE_METHOD

    assert startup_method() == CROSS
    (tmp_path / ".env").write_text(f"SKEW_SCORE_METHOD={ROLLING}\n", encoding="utf-8")
    assert startup_method() == ROLLING
    monkeypatch.setenv("SKEW_SCORE_METHOD", CROSS)
    assert startup_method() == CROSS


def test_failed_save_keeps_active_method_and_file(scoring, api_client, tmp_path, monkeypatch):
    original = tmp_path / "thresholds.json"
    original.write_text('{"scoring":{"method":"cross_sectional_percentile"}}', encoding="utf-8")

    def fail(*args):
        raise OSError("simulated disk failure")

    monkeypatch.setattr(config_api.os, "replace", fail)
    res = api_client.put("/api/config/runtime", json={"skew_score_method": ROLLING})
    assert res.status_code == 500
    assert api_client.get("/api/config").json()["skew_score_method"] == CROSS
    assert CROSS in original.read_text(encoding="utf-8")
    assert list(tmp_path.iterdir()) == [original]
