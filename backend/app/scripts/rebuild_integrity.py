"""Offline only. Replay archived v2 inputs, never import v1 aggregates."""

import argparse
import hashlib
import json
from collections import defaultdict

from ..config import settings
from ..db.cds_repository import upsert_cds_observations
from ..db.database import SessionLocal, METHODS
from ..db.models import CdsSpreadRecordDB as Row, ResearchInputDB as Input
from ..db.valuation_repository import restore_bundle
from ..services.cds_service import load_cds_entity_configs
from ..services.valuation_service import valuation_service
from ..providers.dtcc_cds import DtccCdsProvider


def replay(db, apply=False, resume=False):
    manifest = db.get(Input, "filings-v2")
    tapes = defaultdict(dict)
    rates = defaultdict(dict)
    digest = hashlib.sha256(
        json.dumps(
            [
                METHODS,
                settings.CDS_ANCHOR_MAX_AGE_DAYS,
                settings.CDS_RECOVERY_RATE,
                settings.CDS_TARGET_TENOR_MIN_YEARS,
                settings.CDS_TARGET_TENOR_MAX_YEARS,
                settings.cds_entities,
                settings.VALUATION_MAX_YEARS,
                settings.VALUATION_SHARE_MAX_FACTOR,
                settings.VALUATION_SHARE_CONFIRM_FACTOR,
            ],
            sort_keys=True,
        ).encode()
    )
    for row in db.query(Row).filter(Row.tape_json.isnot(None)).order_by(Row.symbol, Row.trade_date):
        tapes[row.symbol][row.symbol, row.trade_date] = row.tape_json
        rates[row.symbol][row.trade_date] = row.risk_free_rate, row.rate_source
        digest.update(row.tape_json.encode())
        digest.update(repr(rates[row.symbol][row.trade_date]).encode())
    result = dict(
        apply=apply,
        tapes=sum(map(len, tapes.values())),
        filings=bool(manifest),
        unavailable="Missing inputs require source refresh",
        completed=[],
    )
    if not apply:
        return result
    if manifest:
        for key, payload in (
            db.query(Input.name, Input.payload).filter(~Input.name.startswith("resume/")).order_by(Input.name)
        ):
            digest.update(key.encode())
            digest.update(payload)
    signature = digest.digest()

    def done(key):
        saved = db.get(Input, "resume/" + key)
        return resume and saved and saved.payload == signature

    def checkpoint(key):
        db.merge(Input(name="resume/" + key, payload=signature))
        db.commit()
        result["completed"].append(key)

    if manifest and not done("valuation"):
        meta = json.loads(manifest.payload)
        valuation_service.persist_bundle(db, restore_bundle(db, meta), meta["years"], archive=False)
        checkpoint("valuation")
    provider = DtccCdsProvider(
        load_cds_entity_configs(),
        recovery_rate=settings.CDS_RECOVERY_RATE,
        tenor_min_years=settings.CDS_TARGET_TENOR_MIN_YEARS,
        tenor_max_years=settings.CDS_TARGET_TENOR_MAX_YEARS,
    )
    for symbol, cached in tapes.items():
        if done(symbol):
            continue
        trades = [t for payload in cached.values() for t in provider.decode_tape(payload)]
        if any(
            t.trade_date.isoformat() not in rates[symbol] or rates[symbol][t.trade_date.isoformat()][0] is None
            for t in trades
        ):
            raise ValueError(f"Missing stored rate for {symbol}. Refresh required.")
        observations = provider.resolve_daily_observations(trades, saved_rates=rates[symbol])
        upsert_cds_observations(db, observations, cached)
        checkpoint(symbol)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    with SessionLocal() as db:
        print(json.dumps(replay(db, args.apply, args.resume), indent=2))
