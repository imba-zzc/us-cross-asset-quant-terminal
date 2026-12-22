from __future__ import annotations
import datetime
import json
from typing import Dict, List, Optional, Sequence
from sqlalchemy import func
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from .models import IndexConstituentSnapshotDB, IndexValuationSeriesDB
from ..models.valuation import ConstituentSnapshot, IndexValuationPoint


def _finish(db, commit):
    if commit:
        db.commit()
    else:
        db.flush()


def upsert_index_valuation_series(db: Session, points: Sequence[IndexValuationPoint], *, commit=True) -> int:
    """
    Bulk-upserts weekly historical index valuation points into `index_valuation_series`.
    Strictly preserves None for unavailable metrics (never coerces N/A to 0).
    """
    if not points:
        return 0

    dedup: Dict[tuple, IndexValuationPoint] = {}
    for pt in points:
        if not pt.index_id or not pt.basis or not pt.obs_date:
            continue
        dedup[(pt.index_id.upper(), pt.basis, pt.obs_date)] = pt

    if not dedup:
        return 0

    now = datetime.datetime.now(datetime.timezone.utc)
    rows = [
        {
            "index_id": pt.index_id.upper(),
            "basis": pt.basis,
            "obs_date": pt.obs_date,
            "index_price": pt.index_price,
            "pe": pt.pe,
            "ps": pt.ps,
            "pb": pt.pb,
            "pcf": pt.pcf,
            "p_fcf": pt.p_fcf,
            "fcf_yield_pct": pt.fcf_yield_pct,
            "total_market_cap_t": pt.total_market_cap_t,
            "ttm_net_income_b": pt.ttm_net_income_b,
            "ttm_revenue_b": pt.ttm_revenue_b,
            "book_equity_b": pt.book_equity_b,
            "ttm_ocf_b": pt.ttm_ocf_b,
            "ttm_capex_b": pt.ttm_capex_b,
            "ttm_fcf_b": pt.ttm_fcf_b,
            "constituent_count": int(pt.constituent_count),
            "covered_pe": int(pt.covered_pe),
            "covered_ps": int(pt.covered_ps),
            "covered_pb": int(pt.covered_pb),
            "covered_pcf": int(pt.covered_pcf),
            "covered_fcf": int(pt.covered_fcf),
            "weighting_method": pt.weighting_method,
            "updated_at": now,
        }
        for pt in dedup.values()
    ]

    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "sqlite":
        batch_size = 300
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            stmt = sqlite_insert(IndexValuationSeriesDB).values(batch)
            stmt = stmt.on_conflict_do_update(
                index_elements=["index_id", "basis", "obs_date"],
                set_={
                    "index_price": stmt.excluded.index_price,
                    "pe": stmt.excluded.pe,
                    "ps": stmt.excluded.ps,
                    "pb": stmt.excluded.pb,
                    "pcf": stmt.excluded.pcf,
                    "p_fcf": stmt.excluded.p_fcf,
                    "fcf_yield_pct": stmt.excluded.fcf_yield_pct,
                    "total_market_cap_t": stmt.excluded.total_market_cap_t,
                    "ttm_net_income_b": stmt.excluded.ttm_net_income_b,
                    "ttm_revenue_b": stmt.excluded.ttm_revenue_b,
                    "book_equity_b": stmt.excluded.book_equity_b,
                    "ttm_ocf_b": stmt.excluded.ttm_ocf_b,
                    "ttm_capex_b": stmt.excluded.ttm_capex_b,
                    "ttm_fcf_b": stmt.excluded.ttm_fcf_b,
                    "constituent_count": stmt.excluded.constituent_count,
                    "covered_pe": stmt.excluded.covered_pe,
                    "covered_ps": stmt.excluded.covered_ps,
                    "covered_pb": stmt.excluded.covered_pb,
                    "covered_pcf": stmt.excluded.covered_pcf,
                    "covered_fcf": stmt.excluded.covered_fcf,
                    "weighting_method": stmt.excluded.weighting_method,
                    "updated_at": stmt.excluded.updated_at,
                },
            )
            db.execute(stmt)
        _finish(db, commit)
        return len(rows)

    for r in rows:
        existing = (
            db.query(IndexValuationSeriesDB)
            .filter(
                IndexValuationSeriesDB.index_id == r["index_id"],
                IndexValuationSeriesDB.basis == r["basis"],
                IndexValuationSeriesDB.obs_date == r["obs_date"],
            )
            .first()
        )
        if existing:
            for k, v in r.items():
                setattr(existing, k, v)
        else:
            db.add(IndexValuationSeriesDB(**r))
    _finish(db, commit)
    return len(rows)


def replace_index_constituent_snapshots(
    db: Session,
    index_id: str,
    snapshots: Sequence[ConstituentSnapshot],
    *, commit=True,
) -> int:
    """Replaces the latest constituent roster snapshots for an index cleanly."""
    idx = index_id.upper()
    db.query(IndexConstituentSnapshotDB).filter(
        IndexConstituentSnapshotDB.index_id == idx
    ).delete(synchronize_session=False)

    if not snapshots:
        _finish(db, commit)
        return 0

    now = datetime.datetime.now(datetime.timezone.utc)
    seen_ciks = set()
    objs: List[IndexConstituentSnapshotDB] = []
    for snap in snapshots:
        if not snap.cik or snap.cik in seen_ciks:
            continue
        seen_ciks.add(snap.cik)
        objs.append(
            IndexConstituentSnapshotDB(
                index_id=idx,
                cik=snap.cik,
                ticker=snap.ticker,
                company_name=snap.company_name,
                sector=snap.sector,
                is_financial=1 if snap.is_financial else 0,
                etf_weight_pct=snap.etf_weight_pct,
                price_usd=snap.price_usd,
                price_date=snap.price_date,
                market_cap_b=snap.market_cap_b,
                ttm_revenue_b=snap.ttm_revenue_b,
                ttm_net_income_b=snap.ttm_net_income_b,
                book_equity_b=snap.book_equity_b,
                ttm_ocf_b=snap.ttm_ocf_b,
                ttm_capex_b=snap.ttm_capex_b,
                ttm_fcf_b=snap.ttm_fcf_b,
                pe=snap.pe,
                ps=snap.ps,
                pb=snap.pb,
                pcf=snap.pcf,
                p_fcf=snap.p_fcf,
                fcf_yield_pct=snap.fcf_yield_pct,
                latest_period_end=snap.latest_period_end,
                filing_audit_json=json.dumps(snap.filing_audit),
                latest_filed=snap.latest_filed,
                reporting_currency=snap.reporting_currency,
                share_calibration=snap.share_calibration,
                holdings_source=snap.holdings_source,
                updated_at=now,
            )
        )

    db.bulk_save_objects(objs)
    _finish(db, commit)
    return len(objs)


def _row_to_valuation_point(row: IndexValuationSeriesDB) -> IndexValuationPoint:
    return IndexValuationPoint(
        index_id=row.index_id,
        basis=row.basis,
        obs_date=row.obs_date,
        index_price=row.index_price,
        pe=row.pe,
        ps=row.ps,
        pb=row.pb,
        pcf=row.pcf,
        p_fcf=row.p_fcf,
        fcf_yield_pct=row.fcf_yield_pct,
        total_market_cap_t=row.total_market_cap_t,
        ttm_net_income_b=row.ttm_net_income_b,
        ttm_revenue_b=row.ttm_revenue_b,
        book_equity_b=row.book_equity_b,
        ttm_ocf_b=row.ttm_ocf_b,
        ttm_capex_b=row.ttm_capex_b,
        ttm_fcf_b=row.ttm_fcf_b,
        constituent_count=int(row.constituent_count or 0),
        covered_pe=int(row.covered_pe or 0),
        covered_ps=int(row.covered_ps or 0),
        covered_pb=int(row.covered_pb or 0),
        covered_pcf=int(row.covered_pcf or 0),
        covered_fcf=int(row.covered_fcf or 0),
        weighting_method=row.weighting_method or "market_cap",
    )


def get_index_valuation_series_map(
    db: Session,
    basis: str = "ex_financials",
    start_date: Optional[str] = None,
    index_ids: Optional[Sequence[str]] = None,
) -> Dict[str, List[IndexValuationPoint]]:
    """Returns date-ascending valuation series keyed by index_id (NDX / SPX / DJI)."""
    q = db.query(IndexValuationSeriesDB).filter(IndexValuationSeriesDB.basis == basis)
    if index_ids:
        q = q.filter(IndexValuationSeriesDB.index_id.in_([i.upper() for i in index_ids]))
    if start_date:
        q = q.filter(IndexValuationSeriesDB.obs_date >= start_date)
    q = q.order_by(IndexValuationSeriesDB.index_id.asc(), IndexValuationSeriesDB.obs_date.asc())

    grouped: Dict[str, List[IndexValuationPoint]] = {}
    for row in q.all():
        grouped.setdefault(row.index_id, []).append(_row_to_valuation_point(row))
    return grouped


def get_index_constituent_snapshots(
    db: Session,
    index_id: str,
) -> List[ConstituentSnapshot]:
    rows = (
        db.query(IndexConstituentSnapshotDB)
        .filter(IndexConstituentSnapshotDB.index_id == index_id.upper())
        .order_by(IndexConstituentSnapshotDB.etf_weight_pct.desc().nullslast())
        .all()
    )
    return [
        ConstituentSnapshot(
            index_id=r.index_id,
            cik=r.cik,
            ticker=r.ticker,
            company_name=r.company_name,
            sector=r.sector,
            is_financial=bool(r.is_financial),
            etf_weight_pct=r.etf_weight_pct,
            price_usd=r.price_usd,
            price_date=r.price_date,
            market_cap_b=r.market_cap_b,
            ttm_revenue_b=r.ttm_revenue_b,
            ttm_net_income_b=r.ttm_net_income_b,
            book_equity_b=r.book_equity_b,
            ttm_ocf_b=r.ttm_ocf_b,
            ttm_capex_b=r.ttm_capex_b,
            ttm_fcf_b=r.ttm_fcf_b,
            pe=r.pe,
            ps=r.ps,
            pb=r.pb,
            pcf=r.pcf,
            p_fcf=r.p_fcf,
            fcf_yield_pct=r.fcf_yield_pct,
            latest_period_end=r.latest_period_end,
            filing_audit=json.loads(r.filing_audit_json or "{}"),
            latest_filed=r.latest_filed,
            reporting_currency=r.reporting_currency or "USD",
            share_calibration=r.share_calibration or "sec_as_filed",
            holdings_source=r.holdings_source or "official_etf",
        )
        for r in rows
    ]


def get_valuation_latest_updated_at(db: Session) -> Optional[str]:
    val = db.query(func.max(IndexValuationSeriesDB.updated_at)).scalar()
    if val is None:
        return None
    if isinstance(val, datetime.datetime):
        if val.tzinfo is None:
            val = val.replace(tzinfo=datetime.timezone.utc)
        return val.isoformat()
    return str(val)


def get_valuation_latest_obs_date(db: Session) -> Optional[str]:
    return db.query(func.max(IndexValuationSeriesDB.obs_date)).scalar()

def archive_bundle(db, bundle, years):
    import zlib
    from .models import ResearchInputDB
    # Store small independent chunks to avoid materializing the whole universe in JSON.
    manifest = {"years": years, "keys": {}}
    for group in ("holdings_by_index","benchmarks","prices_by_ticker","fundamentals_by_cik","fx_rates"):
        manifest["keys"][group] = sorted(bundle[group])
        for key, item in bundle[group].items():
            raw = json.dumps(item,default=lambda o:o.model_dump(),allow_nan=False,separators=(",",":"))
            db.merge(ResearchInputDB(name=f"{group}/{key}",payload=zlib.compress(raw.encode())))
    db.merge(ResearchInputDB(name="filings-v2",payload=json.dumps(manifest,sort_keys=True).encode()))


def restore_bundle(db, manifest):
    import zlib
    from .models import ResearchInputDB
    from ..models.valuation import CompanyFundamentals, StockPriceHistory, IndexConstituentHolding
    restored = {}
    for group, keys in manifest["keys"].items():
        restored[group] = {}
        for key in keys:
            raw = zlib.decompress(db.get(ResearchInputDB,f"{group}/{key}").payload)
            if group == "holdings_by_index":
                item = [IndexConstituentHolding.model_validate(h) for h in json.loads(raw)]
            elif group == "fundamentals_by_cik":
                item = CompanyFundamentals.model_validate_json(raw)
            else:
                item = StockPriceHistory.model_validate_json(raw)
            restored[group][key] = item
    return restored
