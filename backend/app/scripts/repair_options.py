"""Resumable, rate-limited, non-demo EOD enrichment. Default mode plans without network writes."""
from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
from contextlib import closing, contextmanager
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import date, timedelta

from ..analytics.market_calendar import previous_us_trading_day
from ..config import settings, DATA_DIR
from ..db.database import SessionLocal
from ..db.models import OptionSkewRecordDB as Row
from ..db.repository import get_latest_valuation_date, MOCK_PROVIDER_PREFIX
from ..providers.factory import get_market_data_provider
from ..services.option_repair import repair_window
from ..services.option_health import get_option_health

logger = logging.getLogger(__name__)


@contextmanager
def single_writer():
    """An OS-backed lock that also releases after a crash. Never lock the market database."""
    with closing(sqlite3.connect(DATA_DIR / "option_repair.lock", timeout=0)) as lock:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError:
            raise SystemExit("Cannot acquire the repair lock. Check for an active job.") from None
        yield


def write_json(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    for attempt in range(5):
        try:
            os.replace(temp, path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.1)


def audit():
    """Recompute coverage from stored inputs. No provider access or stored holdings."""
    from sqlalchemy import text
    with SessionLocal() as db:
        stats, _ = get_option_health(db)
        stats.pop("repair", None)
        if db.get_bind().dialect.name == "sqlite":
            stats["quick_check"] = db.execute(text("PRAGMA quick_check")).scalar()
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--symbols", help="Comma-separated tickers, defaults to the configured universe")
    parser.add_argument("--surfaces-only", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--audit", action="store_true", help="Inspect current database coverage and integrity offline")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    # Preserve warning diagnostics and the caller’s logging configuration.
    if args.audit:
        print(json.dumps(audit()))
        return
    if args.apply:
        with single_writer():
            run_plan(parser, args)
    else:
        run_plan(parser, args)


def run_plan(parser, args):
    provider = get_market_data_provider()
    if args.apply and not provider.is_configured():
        parser.error("An EOD provider must be configured")
    symbols = list(dict.fromkeys(s.strip().upper() for s in args.symbols.split(","))) if args.symbols else list(settings.tickers)
    with SessionLocal() as db:
        latest = get_latest_valuation_date(db)
        first = db.query(Row.valuation_date).filter(~Row.provider.startswith(MOCK_PROVIDER_PREFIX)).order_by(Row.valuation_date).first()
    if not first or not latest:
        parser.error("Refresh an EOD snapshot before repairing history")
    last_day = min(date.fromisoformat(latest), previous_us_trading_day())
    end, start = args.end or last_day, args.start or date.fromisoformat(first[0])
    if not start <= end <= last_day:
        parser.error("Dates must be ordered and end at or before the latest delayed snapshot")
    width = settings.EOD_REPAIR_WINDOW_DAYS
    tasks = []
    while end >= start:
        lo = max(start, end - timedelta(days=width - 1))
        tasks.extend((s, lo.isoformat(), end.isoformat()) for s in symbols)
        end = lo - timedelta(days=1)
    progress = DATA_DIR / "option_repair.json"
    journal = DATA_DIR / "option_repair.jsonl"
    stop = DATA_DIR / "option_repair.stop"
    totals = Counter()
    planned = set(tasks)
    finished = {}
    if args.apply and args.resume and journal.exists():
        for line in journal.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
                task = tuple(item["task"])
                if item.get("version") == "surface-v2" and item.get("mode") == args.surfaces_only and task in planned:
                    if item.get("error"):
                        finished.pop(task, None)
                    else:
                        finished[task] = item["counts"]
            except (ValueError, TypeError, KeyError):
                continue
    for previous in finished.values():
        totals.update(previous)
    tasks = [t for t in tasks if t not in finished]
    workers = max(1, settings.MAX_CONCURRENT_REQUESTS)
    def run(task):
        return repair_window(SessionLocal, provider, *task, apply=args.apply, add_sessions=not args.surfaces_only)

    if not args.apply:
        for task in tasks:
            totals.update(run(task))
        print(json.dumps(dict(windows=len(tasks), **totals)))
        return
    completed, failures = len(finished), 0
    def report(status):
        payload = dict(status=status, updated_at=time.time(), windows=len(planned), completed=completed,
                       active=[list(t) for t in active.values()], errors=failures, counts=dict(totals))
        write_json(progress, payload)

    queue = iter(tasks)
    active = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while True:
            while len(active) < workers and not stop.exists():
                task = next(queue, None)
                if not task:
                    break
                active[pool.submit(run, task)] = task
            if not active:
                break
            report("stopping" if stop.exists() else "running")
            done, _ = wait(active, timeout=15, return_when=FIRST_COMPLETED)
            for future in done:
                task = active.pop(future)
                entry = dict(task=task, mode=args.surfaces_only, version="surface-v2")
                try:
                    entry["counts"] = future.result()
                    totals.update(entry["counts"])
                except Exception as exc:
                    logger.warning("run_plan_failed: %s", type(exc).__name__)
                    failures += 1
                    entry["warnings"] = ["repair_window_failed"]
                    entry["error"] = type(exc).__name__
                with journal.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(entry) + "\n")
                completed += 1
    if stop.exists():
        report("paused")
    else:
        report("verifying")
        try:
            results = audit()
            write_json(DATA_DIR / "option_repair_audit.json", dict(
                updated_at=time.time(), windows=completed, errors=failures,
                counts=dict(totals), coverage=results))
            if results.get("quick_check", "ok") != "ok":
                failures += 1
        except Exception as e:
            logger.warning("run_plan_failed: %s", type(e).__name__)
            report("verification_failed")
            raise RuntimeError("verification_failed") from None
        report("finished_with_errors" if failures else "finished")
    print(json.dumps(dict(windows=completed, errors=failures, **totals)))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
