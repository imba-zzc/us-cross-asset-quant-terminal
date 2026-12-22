"""File-backed restart/legacy isolation, no user DB, network or market credentials."""

import sqlite3
from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.database import init_db
from app.db.models import OptionSkewRecordDB as Row
from app.db.valuation_repository import get_index_valuation_series_map
from app.db.cds_repository import get_cds_observations
from app.services.analytics_service import get_market_breadth_and_sectors
from app.config import settings


def test_legacy_dry_run_backup_and_restart(tmp_path, monkeypatch):
    from app.scripts.upgrade_integrity import migrate

    db = tmp_path / "old.sqlite"
    engine = create_engine("sqlite:///" + db.as_posix())
    Row.__table__.create(engine)
    engine.dispose()
    with sqlite3.connect(db) as c:
        c.executescript(
            """
            ALTER TABLE option_skew_records DROP COLUMN chains_v2;
            CREATE TABLE index_valuation_series (pe REAL);
            INSERT INTO index_valuation_series VALUES(10);
            CREATE TABLE cds_spread_records (par_spread_bps REAL);
            INSERT INTO cds_spread_records VALUES(79.04);
            CREATE TABLE personal (value TEXT);
            INSERT INTO personal VALUES('preserve');
        """
        )
    before = db.read_bytes()
    plan = migrate(db)
    assert plan["legacy"]["index_valuation_series"] == plan["legacy"]["cds_spread_records"] == 1
    assert before == db.read_bytes() and not list(tmp_path.glob("*.bak"))
    applied = migrate(db, apply=True)
    with sqlite3.connect(applied["backup"]) as c:
        assert c.execute("SELECT * FROM personal").fetchone() == ("preserve",)
        assert "chains_v2" not in [r[1] for r in c.execute("PRAGMA table_info(option_skew_records)")]
    migrate(db, apply=True)
    monkeypatch.setattr(settings, "tickers", ["AMD"])
    with Session(engine) as s:
        assert not get_cds_observations(s) and not get_index_valuation_series_map(s)
        s.add(Row(symbol="AMD", valuation_date="2025-04-01", raw_put_skew_vol_points=0))
        s.commit()
        a = get_market_breadth_and_sectors(s)
    engine.dispose()
    init_db(engine)
    with Session(engine) as s:
        assert a == get_market_breadth_and_sectors(s)
    engine.dispose()
    with sqlite3.connect(db) as c:
        assert c.execute("SELECT * FROM personal").fetchone() == ("preserve",)
        assert c.execute("SELECT * FROM cds_spread_records").fetchone() == (79.04,)
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_new_database_and_version_diagnostics(tmp_path, api_client):
    from app.scripts.upgrade_integrity import migrate

    path = tmp_path / "new.db"
    assert migrate(path)["exists"] is False and not path.exists()
    assert migrate(path, apply=True)["schema"] == 2
    h = api_client.get("/api/analytics/data-health").json()
    assert h["storage"]["methods"]["cds"] == "cds-v2"
    assert api_client.get("/api/valuation/dashboard?mode=restated").json()["metadata"]["mode"] == "restated"
    assert api_client.get("/api/valuation/dashboard").json()["metadata"]["mode"] == "point_in_time"
    assert api_client.get("/api/valuation/dashboard?mode=mixed").status_code == 422
    assert (
        api_client.get("/api/analytics/tri-pillar?as_of_date=2025-03-28").json()["evaluated_on"] == "2025-03-28"
    )


def test_archive_and_rebuild_without_network(tmp_path, monkeypatch):
    from app.services.valuation_service import valuation_service
    from app.models.valuation import (
        CompanyFundamentals,
        FundamentalObservation,
        ShareObservation,
        IndexConstituentHolding,
        StockPriceHistory,
        PricePoint,
    )
    from app.services.cds_service import CdsService
    from app.scripts.rebuild_integrity import replay
    from app.db.models import CdsSpreadRecordDB, IndexValuationSeriesDB
    from app.providers.dtcc_cds import DtccCdsProvider, _RawCdsTrade
    from app.services.cds_service import load_cds_entity_configs
    from types import SimpleNamespace

    names = list(map(str, range(10)))
    holdings = [
        IndexConstituentHolding(index_id="SPX", ticker=k, cik=k, company_name=k, etf_weight_pct=10)
        for k in names
    ]
    prices = StockPriceHistory(
        ticker="X", prices=[PricePoint(date=d, close=100) for d in ["2025-04-04", "2025-05-02"]]
    )
    facts = {
        k: CompanyFundamentals(
            cik=k,
            net_income_ttm=[
                FundamentalObservation(end_date="2024-12-31", filed_date="2025-02-01", value=500e6),
                FundamentalObservation(end_date="2025-03-31", filed_date="2025-04-30", value=1e9),
            ],
            shares=[ShareObservation(end_date="2024-12-31", filed_date="2025-02-01", shares=1e8)],
        )
        for k in names
    }
    bundle = dict(
        holdings_by_index={"SPX": holdings},
        benchmarks={"SPX": prices},
        fx_rates={},
        fundamentals_by_cik=facts,
        prices_by_ticker=dict.fromkeys(names, prices),
    )
    provider = SimpleNamespace(fetch_full_universe_bundle=lambda **kw: bundle)
    engine = create_engine("sqlite:///" + (tmp_path / "replay.db").as_posix())
    init_db(engine)
    dtcc = DtccCdsProvider(load_cds_entity_configs())
    dtcc._get_risk_free_rate = lambda d: (0.04, "fixture")
    dtcc.fetch_raw_trades_for_date = lambda d, ref: [
        _RawCdsTrade(
            "ORCL",
            d,
            date(2030, 6, 20),
            5.2,
            0.01,
            1e6,
            "1M",
            None,
            0.01 if d.day == 2 else None,
            0.011 if d.day == 1 else None,
            None,
            str(d),
            None,
            None,
            None,
            "test",
        )
    ]
    with Session(engine) as db:
        valuation_service.sync_now(db, provider=provider)
        CdsService().run_refresh_sync(db, lookback_days=1, end_date=date(2025, 4, 2), provider=dtcc)
        expected = get_cds_observations(db)
        assert [v.pe for v in get_index_valuation_series_map(db, "all")["SPX"]] == [20, 10]
        assert [v.pe for v in get_index_valuation_series_map(db, "restated_all")["SPX"]] == [10, 10]
        db.query(IndexValuationSeriesDB).update({"pe": None})
        db.query(CdsSpreadRecordDB).update({"par_spread_bps": None})
        db.commit()
    engine.dispose()
    with Session(engine) as db:
        assert replay(db)["tapes"] == 2
        assert get_cds_observations(db)[0].par_spread_bps is None
        replay(db, apply=True)
        assert get_cds_observations(db) == expected
        assert [v.pe for v in get_index_valuation_series_map(db, "all")["SPX"]] == [20, 10]
        replay(db, apply=True, resume=True)
        assert get_cds_observations(db) == expected
    engine.dispose()
