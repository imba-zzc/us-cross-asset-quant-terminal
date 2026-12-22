"""Offline point-in-time rank checks. All observations and databases here are synthetic."""
import csv
from datetime import date, timedelta
from io import StringIO
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, event, update
from sqlalchemy.orm import Session

from app.analytics.market_calendar import add_us_business_days
from app.config import settings
from app.db.database import Base, init_db
from app.db.models import OptionSkewRecordDB as Row, PortfolioPositionDB
from app.db.repository import (get_record_for_symbol_date, get_rolling_52w_bounds,
                               get_symbol_history, upsert_records)
from app.db.score_projection import score_book
from app.models.dashboard import TickerSkewRecord
from app.scripts.backfill_skew import rescore_existing_dates
from app.services.analytics_service import get_custom_signal_backtest, get_regime_backtest
from app.services.dashboard_service import get_dashboard_data
from app.services.refresh_service import apply_universe_scoring
from app.services.workspace_service import create_alert_rule, evaluate_alert_rules

DAYS = [add_us_business_days(date(2025, 4, 1), i).isoformat() for i in range(10)]
IVS = [.20, .40, .30, .29, .25, .37, .30, .28]


@pytest.fixture(autouse=True)
def policy(monkeypatch):
    monkeypatch.setattr(settings, "tickers", ["ORCL", "AMD"])
    monkeypatch.setattr(settings, "SKEW_SCORE_METHOD", "cross_sectional_percentile")
    monkeypatch.setattr(settings, "MIN_HISTORY_FOR_ROLLING_52W", 3)
    monkeypatch.setattr(settings, "IV_RANK_HIGH_MIN", 60)
    monkeypatch.setattr(settings, "IV_RANK_LOW_MAX", 30)
    monkeypatch.setattr(settings, "iv_ranges", {"ORCL": {"low": .20, "high": .40}})


def row(day, iv, symbol="ORCL", **override):
    # Every stored score, classification, warning and range is deliberately unreliable.
    fields = dict(symbol=symbol, valuation_date=day, atm_iv=iv, provider="OFFLINE_FIXTURE",
                  underlying_price=100 + (DAYS.index(day) if day in DAYS else 0),
                  raw_put_skew_vol_points=2, iv_rank=1, iv_classification="low",
                  iv_52w_low=.01, iv_52w_high=4, range_source="stale",
                  warnings=["insufficient_history_for_iv_rank", "preserve_me"])
    return TickerSkewRecord(**{**fields, **override})


def read(db, day, sym="ORCL"):
    return get_record_for_symbol_date(db, sym, day)


def history(db, end=None):
    return {r.valuation_date: (r.iv_rank, r.iv_52w_low, r.iv_52w_high, r.range_source,
                               r.iv_classification, r.regime_key)
            for r in get_symbol_history(db, "ORCL", as_of_date=end)}


def test_closed_calendar_window_current_version_and_metric_isolation(db_session):
    db = db_session
    end = date(2026, 4, 1)
    def day(offset):
        return (end - timedelta(days=offset)).isoformat()

    upsert_records(db, [row(day(366), .99), row(day(365), .15, raw_put_skew_vol_points=None),
                        row(day(10), .35), row(day(5), .05, provider="MockProvider (DEMO DATA)"),
                        row(day(4), .60, status="invalid_quote"), row(day(3), .90, "AMD"),
                        row(day(2), .009), row(day(1), 5.01), row(day(-1), 2.0)])
    before = read(db, day(0))
    assert before is None
    fresh = row(day(0), .23, raw_put_skew_vol_points=None)
    apply_universe_scoring(db, [fresh], day(0))
    # (.23 - .15) / (.35 - .15) = .40 on exactly the third valid observation.
    assert (fresh.iv_rank, fresh.iv_52w_low, fresh.iv_52w_high) == (40, .15, .35)
    assert fresh.range_source == "db_rolling_52w" and fresh.skew_score is None
    assert fresh.warnings == ["preserve_me"]
    upsert_records(db, [row(day(0), .98), fresh, fresh])
    assert read(db, day(0)).iv_rank == 40
    assert get_rolling_52w_bounds(db, ["ORCL"], day(0))["ORCL"]["iv_samples"] == 3
    for offset in (1, 2, 4):
        assert read(db, day(offset)).iv_rank is None
    assert read(db, day(2)).skew_score == 50
    assert read(db, day(3), "AMD").iv_rank is None
    # Same-day old extreme must leave the window *before* the replacement is scored.
    upsert_records(db, [row(day(0), .99)])
    apply_universe_scoring(db, [fresh], day(0))
    assert (fresh.iv_rank, fresh.iv_52w_high) == (40, .35)


def test_cold_start_warning_flat_history_and_true_zero(db_session):
    db = db_session
    upsert_records(db, [row(d, .323456, "AMD") for d in DAYS[:3]])
    cold = read(db, DAYS[1], "AMD")
    assert cold.iv_rank is cold.iv_52w_low is cold.iv_52w_high is cold.range_source is None
    assert cold.warnings.count("insufficient_history_for_iv_rank") == 1
    flat = read(db, DAYS[2], "AMD")
    assert (flat.iv_rank, flat.iv_52w_low, flat.iv_52w_high) == (50, .3235, .3235)
    assert "insufficient_history_for_iv_rank" not in flat.warnings
    upsert_records(db, [row(DAYS[3], .21, "AMD"), row(DAYS[4], None, "AMD")])
    assert read(db, DAYS[3], "AMD").iv_rank == 0
    assert read(db, DAYS[4], "AMD").iv_rank is None
    for iv, bounds in [(.1, (.095, .4)), (.5, (.2, .525))]:
        rec = row(DAYS[1], iv)
        apply_universe_scoring(db, [rec], DAYS[1])
        assert (rec.iv_52w_low, rec.iv_52w_high) == bounds
        assert rec.range_source == "config_baseline"


@pytest.mark.parametrize("bad", [None, 0, -1, float("inf"), float("nan"), .0099, 5.0001])
def test_bad_iv_does_not_disable_skew(db_session, bad):
    rec = row(DAYS[0], bad)
    apply_universe_scoring(db_session, [rec], DAYS[0])
    assert rec.skew_score == 50 and rec.iv_rank is rec.regime_key is rec.range_source is None
    assert "invalid_atm_iv" in rec.warnings and rec.iv_classification == "unavailable"
    upsert_records(db_session, [rec, row(DAYS[1], .01), row(DAYS[2], 5.0)])
    assert read(db_session, DAYS[2]).range_source == "config_baseline"


def test_nonfinite_values_do_not_break_comparisons_or_leak_into_csv(db_session, api_client):
    upsert_records(db_session, [row(DAYS[0], .2, raw_put_skew_vol_points=float("inf")),
                                row(DAYS[1], float("inf"), raw_put_skew_vol_points=0)])
    assert read(db_session, DAYS[0]).iv_rank == 0
    assert read(db_session, DAYS[0]).skew_score is None
    latest = api_client.get("/api/dashboard").json()["items"][0]
    assert latest["iv_rank"] is latest["atm_iv"] is None and "invalid_atm_iv" in latest["warnings"]
    assert latest["raw_put_skew_vol_points"] == 0
    exported = next(csv.DictReader(StringIO(api_client.get("/api/dashboard/export").text)))
    assert exported["iv_rank"] == exported["atm_iv_pct"] == ""
    assert float(exported["raw_put_skew_vol"]) == 0
    peers = api_client.get("/api/analytics/compare?symbols=ORCL").json()["latest"][0]
    dispersion = api_client.get("/api/analytics/dispersion").json()["relative_rankings"][0]
    for point in (peers, dispersion):
        assert point["atm_iv_pct"] is point["iv_rank"] is None and point["raw_skew_vol"] == 0
    assert db_session.query(Row).filter_by(valuation_date=DAYS[1]).one().atm_iv == float("inf")


def test_rejects_cross_date_overlay(db_session):
    with pytest.raises(ValueError, match="one valuation date"):
        apply_universe_scoring(db_session, [row(DAYS[0], .25), row(DAYS[1], 2)], DAYS[0])


def test_config_changes_flush_commit_and_rollback(db_session, monkeypatch):
    db = db_session
    upsert_records(db, [row(DAYS[0], .30), row(DAYS[1], .40)])
    book = score_book(db)
    assert book is score_book(db) and book.iv_rank(DAYS[0], "ORCL") == 50
    settings.iv_ranges["ORCL"]["high"] = .60
    assert read(db, DAYS[0]).iv_rank == 25
    settings.iv_ranges["ORCL"]["high"] = float("inf")
    assert read(db, DAYS[0]).iv_rank is None
    settings.iv_ranges["ORCL"]["high"] = .40
    monkeypatch.setattr(settings, "IV_RANK_HIGH_MIN", 50)
    assert read(db, DAYS[0]).iv_classification == "high"
    monkeypatch.setattr(settings, "MIN_HISTORY_FOR_ROLLING_52W", 2)
    assert read(db, DAYS[1]).range_source == "db_rolling_52w"
    db.query(Row).filter_by(valuation_date=DAYS[0]).one().atm_iv = .5
    db.flush()
    assert read(db, DAYS[1]).iv_rank == 0
    db.rollback()
    assert read(db, DAYS[1]).iv_rank == 100
    db.execute(update(Row).where(Row.valuation_date == DAYS[0]).values(atm_iv=.5))
    assert read(db, DAYS[1]).iv_rank == 0
    db.commit()
    with db.begin_nested() as nested:
        db.execute(update(Row).where(Row.valuation_date == DAYS[0]).values(atm_iv=.25))
        assert read(db, DAYS[1]).iv_rank == 100
        nested.rollback()
    assert read(db, DAYS[1]).iv_rank == 0
    monkeypatch.setattr(settings, "IV_HISTORY_MAX", .45)
    assert read(db, DAYS[1]).range_source == "config_baseline"
    demo = row(DAYS[1], .25, provider="MockProvider (DEMO DATA)")
    apply_universe_scoring(db, [demo], DAYS[1], is_mock=True)
    assert demo.iv_rank == 25 and read(db, DAYS[1]).iv_rank == 100


def test_corrections_match_fresh_replay_and_survive_sqlite_restart(tmp_path):
    url = f"sqlite:///{(tmp_path / 'replay.db').as_posix()}"
    engine = create_engine(url)
    init_db(engine)
    rows = [row(d, v) for d, v in zip(DAYS, IVS)]
    rows.extend([row("2026-05-01", .20), row("2026-05-04", .30), row("2026-05-05", .25)])
    with Session(engine) as db:
        upsert_records(db, rows)
        original = history(db)
        for index, correction in [(1, row(DAYS[1], .26)), (5, row(DAYS[5], .37, status="invalid_quote"))]:
            rows[index] = correction
            upsert_records(db, [correction])
            actual = history(db)
            assert actual[DAYS[0]] == original[DAYS[0]]
            assert actual["2026-05-05"] == original["2026-05-05"]
            fresh = create_engine("sqlite:///:memory:")
            Base.metadata.create_all(fresh)
            with Session(fresh) as clean:
                upsert_records(clean, rows)
                assert history(clean) == actual
            fresh.dispose()
        assert actual[DAYS[5]] == (None, None, None, None, "unavailable", None)
        assert (original[DAYS[7]][0], actual[DAYS[7]][0]) == (40, 80)
    engine.dispose()
    restarted = create_engine(url)
    with Session(restarted) as db:
        assert history(db) == actual
    restarted.dispose()


def test_automatic_legacy_upgrade_and_offline_maintenance_preserve_inputs(tmp_path, monkeypatch):
    from app.scripts import maintain_db
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}")
    Row.__table__.create(engine)
    with Session(engine) as db:
        upsert_records(db, [row(d, v) for d, v in zip(DAYS, IVS)])
    with engine.begin() as conn:
        for column in ("chains_v2", "iv_rank", "iv_classification", "range_source", "iv_52w_low", "iv_52w_high"):
            conn.exec_driver_sql(f"ALTER TABLE option_skew_records DROP COLUMN {column}")
    init_db(engine)
    init_db(engine)
    with Session(engine) as db:
        before = history(db)
        assert before[DAYS[5]] == (85, .2, .4, "db_rolling_52w", "high", "high_balanced")
        rec = db.query(Row).filter_by(valuation_date=DAYS[5]).one()
        assert rec.iv_rank is None
        rec.warnings = "malformed"
        rec.chains_v2 = b"damaged legacy cache"
        db.commit()
    monkeypatch.setattr(maintain_db, "engine", engine)
    monkeypatch.setattr(maintain_db, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(maintain_db, "init_db", lambda: init_db(engine))
    monkeypatch.setattr(maintain_db, "settings", SimpleNamespace(load_configs=lambda: None))
    assert maintain_db.run_maintenance()["rescored_rows"] == len(IVS)
    with Session(engine) as db:
        assert history(db) == before
        rec = db.query(Row).filter_by(valuation_date=DAYS[5]).one()
        assert (rec.iv_rank, rec.iv_classification, rec.range_source) == (85, "high", "db_rolling_52w")
        assert rec.warnings == "malformed" and rec.chains_v2 == b"damaged legacy cache"
        assert "unreadable_snapshot_warnings" in read(db, DAYS[5]).warnings
    engine.dispose()


def test_short_replay_has_warmup_and_no_future_leakage(db_session):
    db = db_session
    upsert_records(db, [row(d, v) for d, v in zip(DAYS, IVS)])
    params = dict(symbol="ORCL", lookback_days=2, as_of_date=DAYS[7])

    def replay():
        return (history(db, DAYS[7]),
                get_custom_signal_backtest(db, horizon=1, min_iv_rank=80, **params),
                get_regime_backtest(db, horizons=[1], transitions_only=True, **params))

    initial = replay()
    assert initial[1]["samples"] == 1 and initial[1]["recent_trades"][0]["signal_date"] == DAYS[5]
    assert initial[2]["date_start"] == DAYS[5]
    high = next(r for r in initial[2]["regimes"] if r["regime_key"] == "high_balanced")
    assert high["horizons"]["1d"]["samples"] == 1
    upsert_records(db, [row(DAYS[8], 4.9), row(DAYS[9], .011)])
    assert replay() == initial
    db.query(Row).filter(Row.valuation_date.in_([DAYS[0], DAYS[4]])).delete()
    db.commit()
    missing = get_dashboard_data(db, DAYS[5]).items[0]
    assert missing.iv_rank_chg_1d is missing.iv_rank_chg_5d is missing.prev_regime_key is None
    assert not missing.regime_shifted
    assert sum(r["horizons"]["1d"]["samples"] for r in replay()[2]["regimes"]) == 0


def test_stale_columns_all_consumers_and_read_only_replay(db_session, api_client):
    db = db_session
    upsert_records(db, [row(d, v) for d, v in zip(DAYS, IVS)])
    db.add(PortfolioPositionDB(asset_type="stock", symbol="ORCL", quantity=1))
    create_alert_rule(db, dict(name="IV", scope="symbol", target="ORCL", metric="iv_rank", threshold=80,
                               secondary_metric="iv_rank_chg_1d", secondary_operator=">=", secondary_threshold=60))
    def snapshots():
        return db.query(Row.__table__).order_by(Row.valuation_date).all()

    def check():
        day = DAYS[5]
        detail = api_client.get(f"/api/ticker/ORCL?valuation_date={day}").json()
        dash = api_client.get(f"/api/dashboard?valuation_date={day}").json()["items"][0]
        for record in (detail, dash):
            assert (record["iv_rank"], record["iv_52w_low"], record["iv_52w_high"]) == (85, .2, .4)
            assert record["range_source"] == "db_rolling_52w" and record["iv_classification"] == "high"
            assert (record["iv_rank_chg_1d"], record["iv_rank_chg_5d"]) == (60, 85)
            assert record["prev_regime_key"] == "low_balanced" and record["regime_shifted"]
            assert record["regime_key"] == "high_balanced"
            assert "insufficient_history_for_iv_rank" not in record["warnings"]
        hist = api_client.get("/api/ticker/ORCL/history").json()["history"]
        assert [h["iv_rank"] for h in hist] == [0, 100, 50, 45, 25, 85, 50, 40]
        csv_text = api_client.get(f"/api/dashboard/export?valuation_date={day}").text
        export = next(csv.DictReader(StringIO(csv_text)))
        assert [float(export[k]) for k in ("iv_rank", "iv_rank_chg_1d", "iv_rank_chg_5d",
                                           "iv_52w_low_pct", "iv_52w_high_pct")] == [85, 60, 85, 20, 40]
        assert export["range_source"] == "db_rolling_52w" and export["iv_classification"] == "high"
        assert api_client.get("/api/analytics/compare?symbols=ORCL").json()["series"][5]["ORCL__iv_rank"] == 85
        traj = api_client.get(f"/api/analytics/trajectories?symbols=ORCL&days=2&as_of_date={day}").json()
        assert [x["iv_rank"] for x in traj["trajectories"]["ORCL"]] == [25, 85]
        cross = api_client.get(f"/api/analytics/cross-asset?symbol=ORCL&as_of_date={DAYS[6]}").json()
        assert cross["focus_pair"]["iv_rank"] == cross["series"][-1]["iv_rank"] == 85
        assert cross["series"][-1]["spot"] == 105
        assert api_client.get("/api/analytics/dispersion").json()["relative_rankings"][0]["iv_rank"] == 40
        assert api_client.get("/api/portfolio/risk?strict=true").json()["positions"][0]["iv_rank"] == 40
        matches = evaluate_alert_rules(db, dash=get_dashboard_data(db, day),
                                       cds_dash=SimpleNamespace(entities=[]), liq_dash=SimpleNamespace(indicators=[]))
        assert [m["target"] for m in matches] == ["ORCL"]
        trades = api_client.get("/api/analytics/backtest/custom?symbol=ORCL&min_iv_rank=80&horizon=1&cooldown_days=0").json()
        regimes = api_client.get("/api/analytics/backtest?symbol=ORCL&horizons=1").json()
        high = next(r for r in regimes["regimes"] if r["regime_key"] == "high_balanced")
        assert trades["samples"] == high["horizons"]["1d"]["samples"] == 2
        return trades, regimes, hist, detail

    before = snapshots()
    result = check()
    assert snapshots() == before
    assert rescore_existing_dates(db, DAYS[5], DAYS[5]) == 1
    assert snapshots()[5].iv_rank == 85 and snapshots()[4].iv_rank == 1
    assert rescore_existing_dates(db) == len(IVS)
    assert check() == result
    assert [r.atm_iv for r in snapshots()] == IVS


def test_rank_projection_is_one_narrow_read_per_transaction(db_session):
    statements = []
    engine = db_session.get_bind()
    def trace(conn, cursor, sql, params, context, many):
        statements.append(sql.lower())

    event.listen(engine, "before_cursor_execute", trace)
    try:
        upsert_records(db_session, [row(d, v, sym) for sym in ("ORCL", "AMD") for d, v in zip(DAYS, IVS)])
        assert sum(sql.startswith("select") for sql in statements) == 1
        statements.clear()
        for d in DAYS[:8]:
            for sym in ("ORCL", "AMD"):
                score_book(db_session).iv_rank(d, sym)
        assert len(statements) == 1
        assert "chains_v2" not in statements[0] and "iv_rank" not in statements[0]
        db_session.commit()
        score_book(db_session)
        assert len(statements) == 2
    finally:
        event.remove(engine, "before_cursor_execute", trace)
