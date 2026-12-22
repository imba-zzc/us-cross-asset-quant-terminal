"""Regression coverage for delayed dates, source provenance and incremental repair."""
import datetime as dt
import json
from types import SimpleNamespace

import pandas as pd
import pytest
from sqlalchemy.orm import sessionmaker

from app.analytics.quality import lag_day, parse_smile, smile_source, valid_term
from app.config import settings
from app.db.models import OptionSkewRecordDB as Row
from app.db.repository import get_record_for_symbol_date, upsert_records
from app.models.market_data import ProviderMetadata
from app.providers.mock import MockMarketDataProvider
from app.providers.thetadata import ThetaDataMarketDataProvider
from app.services.cds_service import CdsService
from app.services.option_health import get_option_health
from app.services.option_repair import repair_window, apply_patch
from app.services.refresh_service import refresh_service

DAY = "2026-11-25"


def observation(day=DAY, sym="NVDA"):
    p = MockMarketDataProvider()
    rec = refresh_service.process_symbol(p, sym, day, p.get_risk_free_rate(day), fetch_term_structure=True)
    # The demo provider rounds each side separately. Use a symmetric test
    # spread so the audit can isolate a changed IV from a changed midpoint.
    for side in (rec.put_contract_details, rec.call_contract_details):
        for contract in side.source_contracts:
            contract.bid = contract.mid - .01
            contract.ask = contract.mid + .01
    rec.provider = "TestFixture"
    assert rec.status == "valid"
    return rec


@pytest.fixture
def universe(monkeypatch):
    monkeypatch.setattr(settings, "tickers", ["NVDA", "AMD", "SPY"])
    monkeypatch.setattr(settings, "COVERAGE_RECENT_SESSIONS", 3)
    monkeypatch.setattr(settings, "MIN_HISTORY_FOR_ROLLING_52W", 2)
    monkeypatch.setattr("app.services.option_health.previous_us_trading_day", lambda: dt.date(2026, 11, 27))


def test_coverage_missing_sessions_historical_replay_and_zero_denominators(universe, db_session, api_client):
    stats, rows = get_option_health(db_session)
    assert stats["lag_sessions"] is None and stats["term_90d_coverage_pct"] is None
    assert rows[0]["valid_rate_30d_pct"] is None
    bad = observation(sym="AMD")
    bad.status = "invalid_quote"
    demo = observation("2026-11-27")
    demo.provider = "MockProvider (DEMO DATA)"
    old = observation("2025-10-01")
    upsert_records(db_session, [old, observation("2026-11-23"), observation(), bad, demo, observation(sym="AAPL")])
    data = api_client.get("/api/dashboard").json()
    stats = data["coverage"]
    assert data["is_stale"] and stats["lag_sessions"] == 1
    assert stats["missing_sessions"][-1] == "2026-11-24"
    assert stats["latest_valid"] == 1 and stats["latest_received"] == 2
    assert stats["latest_missing"] == ["SPY"] and stats["latest_failures"] == {"invalid_quote": 1}
    assert stats["term_90d_rows"] == stats["full_smile_rows"] == stats["valid_rows"] == 3
    health = api_client.get("/api/analytics/data-health").json()
    rows = {t["symbol"]: t for t in health["tickers"]}
    assert rows["AMD"]["term_90d_coverage_pct"] is None
    assert rows["SPY"]["valid_rate_30d_pct"] == 0
    assert rows["NVDA"]["valid_rate_30d_pct"] == 66.67 and rows["NVDA"]["rolling_samples"] == 2
    earlier = api_client.get("/api/dashboard?valuation_date=2026-11-23").json()
    assert earlier["coverage"]["valid_rows"] == 2 and earlier["coverage"]["rolling_52w_ready_count"] == 0
    assert earlier["is_stale"] is False
    hist = api_client.get("/api/ticker/NVDA/history?as_of_date=2026-11-23").json()
    assert hist["history"][-1]["valuation_date"] == "2026-11-23"
    assert hist["comparison_dates"]["5d"] == "2026-11-16"
    assert hist["comparison_dates"]["21d"] == lag_day("2026-11-23", 21)


def test_surface_invalid_values_and_repricing_mismatch(universe, db_session):
    rec = observation()
    rec.term_slope_30_90 += 1
    rec.put_contract_details.source_contracts[0].iv *= 2
    upsert_records(db_session, [rec])
    stored = db_session.query(Row).one()
    stored.smile_points_json = json.dumps([p.model_dump(exclude={"bid", "ask"}) for p in rec.smile_points])
    db_session.commit()
    s, _ = get_option_health(db_session)
    assert s["term_90d_rows"] == s["full_smile_rows"] == 0
    assert s["quote_mismatches"] == [{"date": DAY, "symbol": "NVDA", "contracts": 1}]
    assert s["anomalies"]["inconsistent_term"] == s["anomalies"]["unaudited_smile"] == 1
    r = get_record_for_symbol_date(db_session, "NVDA", DAY)
    assert not r.smile_points and "reprice_mismatch" in r.warnings
    assert not parse_smile("not json")
    assert smile_source(rec.smile_points[:2]) == "partial_chain_smile"


def test_rescore_and_lightweight_refresh_cannot_erase_surface(db_session):
    rec = observation()
    upsert_records(db_session, [rec])
    rec.iv_90d = rec.term_slope_30_90 = rec.term_dte = rec.term_expiration = None
    rec.smile_points = []
    upsert_records(db_session, [rec])
    row = db_session.query(Row).one()
    assert valid_term(row) and smile_source(parse_smile(row.smile_points_json)) == "full_chain_smile"


def test_repair_dry_run_idempotence_and_stale_write_guard(universe, db_session, test_engine):
    class FixtureWindow(MockMarketDataProvider):
        calls = 0
        def get_provider_metadata(self):
            return ProviderMetadata(name="OfflineFixture")
        def eod_window(self, symbol, start, end, min_dte, max_dte):
            self.calls += 1
            return {d: {exp: (lambda exp=exp, d=d: self.get_option_chain_eod(symbol, exp, d))
                        for exp in self.get_expirations(symbol, d)} for d in [DAY, "2026-11-27"]}

    p = FixtureWindow()
    factory = sessionmaker(bind=test_engine)
    rec = observation()
    rec.smile_points = []
    rec.term_dte = rec.term_expiration = rec.iv_90d = rec.term_slope_30_90 = None
    upsert_records(db_session, [rec])
    args = (factory, p, "NVDA", DAY, "2026-11-27")
    assert repair_window(*args)["targets"] == 2 and p.calls == 0
    with factory() as db:
        old = db.query(Row).one()
        db.expunge_all()
    changes = repair_window(*args, apply=True)
    assert changes["term_added"] == changes["smile_updated"] == changes["new_valid"] == 1
    assert repair_window(*args, apply=True)["targets"] == 0 and p.calls == 1
    assert not apply_patch(db_session, old, {"iv_90d": .01})
    r = get_record_for_symbol_date(db_session, "NVDA", DAY)
    assert (r.raw_put_skew, r.underlying_price, r.atm_iv) == (rec.raw_put_skew, rec.underlying_price, rec.atm_iv)
    assert valid_term(r) and r.smile_source == "full_chain_smile"
    with pytest.raises(ValueError):
        repair_window(factory, MockMarketDataProvider(), "NVDA", DAY, DAY, apply=True)


def test_provider_partition_matches_quote_date_and_expiry_only(monkeypatch):
    p = ThetaDataMarketDataProvider()
    frames = pd.DataFrame([dict(symbol=sym, created=d, expiration="2026-12-24", right="PUT",
        strike=100, bid=bid, ask=2, last_trade="2026-11-20") for sym,d,bid in [
        ("NVDA", DAY, 1), ("NVDA", DAY, None), ("AMD", DAY, .3), ("NVDA", "2026-11-24", .5)]])
    monkeypatch.setattr(p, "_execute_with_retry", lambda fn: frames)
    monkeypatch.setattr("app.providers.thetadata.previous_us_trading_day", lambda: dt.date.fromisoformat(DAY))
    win = p.eod_window("NVDA", "2026-11-24", DAY, 21, 120)
    single = p.get_option_chain_eod("NVDA", "2026-12-24", DAY)
    assert len(single) == 1 and single[0].mid == 1.5
    results = win[DAY]["2026-12-24"]()
    assert len(results) == 1 and results[0].mid == 1.5 and results[0].valuation_date == DAY
    assert win["2026-11-24"]["2026-12-24"]()[0].mid == 1.25
    with pytest.raises(ValueError):
        p.eod_window("NVDA", DAY, "2026-11-27", 21, 120)


def test_multitenor_and_exact_cds_day(api_client):
    data = api_client.get("/api/ticker/NVDA/term-structure?valuation_date=2026-11-25&force_mock=true").json()
    assert data["source"] == "DEMO DATA" and data["method"] == "local_bsm"
    assert [r["bucket"] for r in data["points"]] == ["7D", "30D", "60D", "90D"]
    assert "180D_unavailable" in data["warnings"]
    def change(prior):
        obs = [SimpleNamespace(trade_date=prior, par_spread_bps=100),
               SimpleNamespace(trade_date="2026-11-27", par_spread_bps=110)]
        return CdsService._find_delta(obs, 1, 5)
    assert change("2026-11-24") is None
    assert change(DAY) == 10


def test_stock_midpoint_without_close_and_stale_quote_date(monkeypatch):
    p = ThetaDataMarketDataProvider()
    row = dict(bid=99, ask=101, last_trade=DAY, created="2026-11-24")
    obs = p._parse_stock_row("NVDA", DAY, row)
    assert obs.close is None and obs.price == 100
    with pytest.raises(ValueError):
        p._parse_stock_row("NVDA", DAY, {"close": float("nan")})
    monkeypatch.setattr(p, "_execute_with_retry", lambda fn: pd.DataFrame([row]))
    with pytest.raises(ValueError):
        p.get_underlying_eod("NVDA", DAY)


def test_all_rejected_session_does_not_reuse_yesterdays_marks(universe, db_session, api_client):
    rejected = observation("2026-11-27")
    rejected.status, rejected.underlying_price = "missing_underlying", None
    upsert_records(db_session, [observation(), rejected])
    result = api_client.get("/api/dashboard?force_mock=false").json()
    assert result["valuation_date"] == "2026-11-27"
    assert result["coverage"]["latest_valid"] == 0
    assert api_client.get("/api/portfolio/risk").json()["valuation_date"] == "2026-11-27"


def test_positioning_return_does_not_bridge_skipped_trading_day():
    from app.analytics.positioning_engine import compute_cta_positioning_series
    rows = compute_cta_positioning_series(["2026-11-23", DAY, "2026-11-27"], [90, 100, 101])
    assert [r["daily_return_pct"] for r in rows] == [None, None, 1.0]


def test_missing_source_does_not_generate_a_synthetic_greek(db_session):
    from app.services.dashboard_service import _enrich_records_from_history
    rec = observation()
    rec.put_contract_details = None
    _enrich_records_from_history(db_session, [rec], DAY)
    assert "put_25d" not in rec.local_greeks and "call_25d" in rec.local_greeks


def test_provider_diagnostics_never_propagate_raw_vendor_messages(monkeypatch):
    provider = ThetaDataMarketDataProvider()
    monkeypatch.setattr(provider, "_get_client", object)
    def failing(_client):
        raise ValueError("sensitive-test-error")
    with pytest.raises(RuntimeError) as error:
        provider._execute_with_retry(failing, max_retries=1)
    assert "ValueError" in str(error.value) and "sensitive-test-error" not in str(error.value)


def test_cli_resume_preserves_progress_and_writes_an_independent_audit(tmp_path, monkeypatch, universe, test_engine, db_session):
    from app.scripts import repair_options as cli
    monkeypatch.setattr(cli, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cli, "SessionLocal", sessionmaker(bind=test_engine))
    monkeypatch.setattr(cli, "previous_us_trading_day", lambda: dt.date.fromisoformat(DAY))
    monkeypatch.setattr(cli, "get_market_data_provider", lambda: SimpleNamespace(is_configured=lambda: True))
    upsert_records(db_session, [observation()])
    calls = []
    def work(factory, provider, symbol, start, end, **kwargs):
        calls.append(symbol)
        return dict(targets=1)
    monkeypatch.setattr(cli, "repair_window", work)
    with cli.single_writer():
        with pytest.raises(SystemExit):
            with cli.single_writer():
                pytest.fail("Second writer was allowed")
    monkeypatch.setattr("sys.argv", ["repair_options", "--symbols", "NVDA,AMD", "--apply", "--resume"])
    journal = tmp_path / "option_repair.jsonl"
    journal.write_text(json.dumps(dict(task=["AMD", DAY, DAY], mode=False, counts={"targets": 99})) + "\n" +
                       json.dumps(dict(task=["NVDA", DAY, DAY], version="surface-v2", mode=False, counts={"targets": 2})) + "\n", encoding="utf-8")
    stop = tmp_path / "option_repair.stop"
    stop.touch()
    cli.main()
    assert not calls
    stop.unlink()
    cli.main()
    cli.main()
    assert calls == ["AMD"]
    status = json.loads((tmp_path / "option_repair.json").read_text())
    assert status["status"] == "finished" and status["completed"] == status["windows"] == 2
    assert status["counts"]["targets"] == 3
    audit = json.loads((tmp_path / "option_repair_audit.json").read_text())["coverage"]
    assert audit["quick_check"] == "ok" and audit["latest_valid"] == 1


def test_confirmed_empty_chain_keeps_observed_stock_only(monkeypatch, universe, test_engine, db_session):
    p = ThetaDataMarketDataProvider()
    class EmptyChain:
        def option_history_eod(self, **kwargs):
            raise LookupError("no data found")

        def stock_history_eod(self, **kwargs):
            return pd.DataFrame([dict(created=DAY, bid=99, ask=101, volume=0)])
    monkeypatch.setattr(p, "_get_client", EmptyChain)
    p.rate_limiter.interval = 0
    monkeypatch.setattr("app.providers.thetadata.previous_us_trading_day", lambda: dt.date.fromisoformat(DAY))
    monkeypatch.setattr(p, "get_risk_free_rate", lambda *_: pytest.fail("No rate needed for a stock only"))
    results = repair_window(sessionmaker(bind=test_engine), p, "NVDA", "2026-11-24", DAY, apply=True)
    assert results["no_chain"] == 2 and results["price_only"] == results["no_observation"] == 1
    row = db_session.query(Row).one()
    assert row.valuation_date == DAY and row.status == "no_option_data" and row.underlying_price == 100
    assert row.risk_free_rate is row.atm_iv is row.iv_90d is row.smile_points_json is None


def test_missing_rate_keeps_the_stock_and_does_not_price_options():
    from app.models.market_data import InterestRateObservation
    rate = InterestRateObservation(valuation_date=DAY, rate=0, source="MISSING_RATE")
    rec = refresh_service.process_symbol(MockMarketDataProvider(), "NVDA", DAY, rate)
    assert rec.underlying_price > 0 and rec.status == "missing_rate"
    assert rec.risk_free_rate is None and rec.atm_iv is None


def test_rate_revision_cannot_hide_below_the_price_audit_threshold(universe, db_session, monkeypatch):
    from app.analytics.quality import carry_available
    from app.services.option_repair import patch_surface
    rec = observation()
    assert carry_available(rec)
    rec.risk_free_rate += .0014
    monkeypatch.setattr(settings, "QUOTE_REPRICE_TOLERANCE_USD", 10)
    upsert_records(db_session, [rec])
    report, _ = get_option_health(db_session)
    assert report["anomalies"] == {"inconsistent_forward": 1}
    assert report["quote_mismatches"] == []
    marked = get_record_for_symbol_date(db_session, rec.symbol, DAY)
    assert "inconsistent_forward" in marked.warnings and not carry_available(marked)
    assert patch_surface(db_session.query(Row).one(), None) == {}
