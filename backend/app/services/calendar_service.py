from __future__ import annotations
import datetime
import logging
import threading
from typing import Any, Dict, List, Optional, Sequence, Tuple
import httpx
from sqlalchemy.orm import Session

from .. import __version__
from ..analytics.market_calendar import us_eastern_today
from ..config import settings
from ..db.database import SessionLocal
from ..db.models import CalendarEventDB

logger = logging.getLogger(__name__)

# Official Federal Reserve FOMC decision dates (2025–2027) + Quarterly US Tax & Treasury QRA schedule
STATIC_MACRO_EVENTS: List[Dict[str, str]] = [
    # 2025 FOMC
    {"event_date": "2025-01-29", "event_type": "fomc", "title": "FOMC Rate Decision", "title_zh": "美联储 FOMC 利率决议", "importance": "high"},
    {"event_date": "2025-03-19", "event_type": "fomc", "title": "FOMC Rate Decision + SEP", "title_zh": "美联储 FOMC 决议 + 点阵图", "importance": "high"},
    {"event_date": "2025-05-07", "event_type": "fomc", "title": "FOMC Rate Decision", "title_zh": "美联储 FOMC 利率决议", "importance": "high"},
    {"event_date": "2025-06-18", "event_type": "fomc", "title": "FOMC Rate Decision + SEP", "title_zh": "美联储 FOMC 决议 + 点阵图", "importance": "high"},
    {"event_date": "2025-07-30", "event_type": "fomc", "title": "FOMC Rate Decision", "title_zh": "美联储 FOMC 利率决议", "importance": "high"},
    {"event_date": "2025-09-17", "event_type": "fomc", "title": "FOMC Rate Decision + SEP", "title_zh": "美联储 FOMC 决议 + 点阵图", "importance": "high"},
    {"event_date": "2025-10-29", "event_type": "fomc", "title": "FOMC Rate Decision", "title_zh": "美联储 FOMC 利率决议", "importance": "high"},
    {"event_date": "2025-12-10", "event_type": "fomc", "title": "FOMC Rate Decision + SEP", "title_zh": "美联储 FOMC 决议 + 点阵图", "importance": "high"},
    # 2026 FOMC
    {"event_date": "2026-01-28", "event_type": "fomc", "title": "FOMC Rate Decision", "title_zh": "美联储 FOMC 利率决议", "importance": "high"},
    {"event_date": "2026-03-18", "event_type": "fomc", "title": "FOMC Rate Decision + SEP", "title_zh": "美联储 FOMC 决议 + 点阵图", "importance": "high"},
    {"event_date": "2026-04-29", "event_type": "fomc", "title": "FOMC Rate Decision", "title_zh": "美联储 FOMC 利率决议", "importance": "high"},
    {"event_date": "2026-06-17", "event_type": "fomc", "title": "FOMC Rate Decision + SEP", "title_zh": "美联储 FOMC 决议 + 点阵图", "importance": "high"},
    {"event_date": "2026-07-29", "event_type": "fomc", "title": "FOMC Rate Decision", "title_zh": "美联储 FOMC 利率决议", "importance": "high"},
    {"event_date": "2026-09-16", "event_type": "fomc", "title": "FOMC Rate Decision + SEP", "title_zh": "美联储 FOMC 决议 + 点阵图", "importance": "high"},
    {"event_date": "2026-10-28", "event_type": "fomc", "title": "FOMC Rate Decision", "title_zh": "美联储 FOMC 利率决议", "importance": "high"},
    {"event_date": "2026-12-09", "event_type": "fomc", "title": "FOMC Rate Decision + SEP", "title_zh": "美联储 FOMC 决议 + 点阵图", "importance": "high"},
    # 2027 FOMC
    {"event_date": "2027-01-27", "event_type": "fomc", "title": "FOMC Rate Decision", "title_zh": "美联储 FOMC 利率决议", "importance": "high"},
    {"event_date": "2027-03-17", "event_type": "fomc", "title": "FOMC Rate Decision + SEP", "title_zh": "美联储 FOMC 决议 + 点阵图", "importance": "high"},
    {"event_date": "2027-04-28", "event_type": "fomc", "title": "FOMC Rate Decision", "title_zh": "美联储 FOMC 利率决议", "importance": "high"},
    {"event_date": "2027-06-09", "event_type": "fomc", "title": "FOMC Rate Decision + SEP", "title_zh": "美联储 FOMC 决议 + 点阵图", "importance": "high"},
    {"event_date": "2027-07-28", "event_type": "fomc", "title": "FOMC Rate Decision", "title_zh": "美联储 FOMC 利率决议", "importance": "high"},
    {"event_date": "2027-09-15", "event_type": "fomc", "title": "FOMC Rate Decision + SEP", "title_zh": "美联储 FOMC 决议 + 点阵图", "importance": "high"},
    {"event_date": "2027-10-27", "event_type": "fomc", "title": "FOMC Rate Decision", "title_zh": "美联储 FOMC 利率决议", "importance": "high"},
    {"event_date": "2027-12-08", "event_type": "fomc", "title": "FOMC Rate Decision + SEP", "title_zh": "美联储 FOMC 决议 + 点阵图", "importance": "high"},
]


def _generate_recurring_liquidity_dates(years: Sequence[int] = (2025, 2026, 2027)) -> List[Dict[str, str]]:
    """
    Generates deterministic US Treasury Tax Collection dates (TGA surge / reserve drain)
    and Quarterly Refunding Announcement (QRA) windows (first Wednesday of Feb/May/Aug/Nov)
    plus monthly NFP (first Friday) and approximate CPI (mid-month) anchors.
    """
    out: List[Dict[str, str]] = []
    for yr in years:
        # US Quarterly Corporate & Individual Tax Deadlines (critical TGA liquidity drains)
        for m, d, label_en, label_zh in (
            (1, 15, "US Q4 Estimated Tax Deadline (TGA Drain)", "美国 Q4 预估税缴纳日 (TGA 抽水)"),
            (4, 15, "US Annual Tax Filing Deadline (Major TGA Surge)", "美国年度报税截止日 (重大 TGA 抽水)"),
            (6, 15, "US Q2 Corporate/Estimated Tax Date (TGA Drain)", "美国 Q2 企业/预估税缴纳日 (TGA 抽水)"),
            (9, 15, "US Q3 Corporate/Estimated Tax Date (TGA Drain)", "美国 Q3 企业/预估税缴纳日 (TGA 抽水)"),
            (12, 15, "US Q4 Corporate Tax Date (TGA Drain)", "美国 Q4 企业税缴纳日 (TGA 抽水)"),
        ):
            dt = datetime.date(yr, m, d)
            if dt.weekday() == 5:
                dt += datetime.timedelta(days=2)
            elif dt.weekday() == 6:
                dt += datetime.timedelta(days=1)
            out.append(
                {
                    "event_date": dt.isoformat(),
                    "event_type": "tax",
                    "title": label_en,
                    "title_zh": label_zh,
                    "importance": "high" if m in (4, 6, 9) else "medium",
                }
            )

        # US Treasury Quarterly Refunding Announcement (QRA: first Wednesday of Feb/May/Aug/Nov)
        for m, q_lbl in ((2, "Q1"), (5, "Q2"), (8, "Q3"), (11, "Q4")):
            dt = datetime.date(yr, m, 1)
            while dt.weekday() != 2:  # Wednesday
                dt += datetime.timedelta(days=1)
            out.append(
                {
                    "event_date": dt.isoformat(),
                    "event_type": "qra",
                    "title": f"US Treasury {q_lbl} Refunding Announcement (QRA)",
                    "title_zh": f"美国财政部 {q_lbl} 季度再融资公告 (QRA)",
                    "importance": "high",
                }
            )

        # US Non-Farm Payrolls (first Friday of each month)
        for m in range(1, 13):
            dt = datetime.date(yr, m, 1)
            while dt.weekday() != 4:  # Friday
                dt += datetime.timedelta(days=1)
            out.append(
                {
                    "event_date": dt.isoformat(),
                    "event_type": "nfp",
                    "title": "US Non-Farm Payrolls (NFP)",
                    "title_zh": "美国非农就业报告 (NFP)",
                    "importance": "high",
                }
            )
    return out


def ensure_macro_calendar_seeded(db: Session) -> int:
    """Idempotently seeds deterministic official US macro policy & liquidity dates into SQLite."""
    existing_keys = {
        (r.event_date, r.event_type, r.symbol, r.title)
        for r in db.query(
            CalendarEventDB.event_date,
            CalendarEventDB.event_type,
            CalendarEventDB.symbol,
            CalendarEventDB.title,
        )
        .filter(CalendarEventDB.symbol.is_(None))
        .all()
    }
    all_macro = STATIC_MACRO_EVENTS + _generate_recurring_liquidity_dates()
    inserted = 0
    for ev in all_macro:
        key = (ev["event_date"], ev["event_type"], None, ev["title"])
        if key in existing_keys:
            continue
        db.add(
            CalendarEventDB(
                event_date=ev["event_date"],
                event_type=ev["event_type"],
                symbol=None,
                title=ev["title"],
                title_zh=ev.get("title_zh"),
                timing="intraday",
                importance=ev.get("importance", "high"),
                source="official_macro_schedule",
            )
        )
        inserted += 1
    if inserted:
        db.commit()
    return inserted


def parse_nasdaq_earnings_json(payload: Dict[str, Any], event_date: str, universe_set: set[str]) -> List[Dict[str, Any]]:
    """
    Pure offline parser for Nasdaq public earnings calendar JSON payload.
    Filters strictly to configured US universe tickers; never fabricates dates.
    """
    rows = ((payload or {}).get("data") or {}).get("rows") or []
    if not isinstance(rows, list):
        return []
    matched: List[Dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        sym = str(row.get("symbol") or "").strip().upper()
        if not sym or sym not in universe_set:
            continue
        raw_time = str(row.get("time") or "").lower()
        timing = "bmo" if "pre-market" in raw_time else ("amc" if "after-hours" in raw_time else "tbd")
        name = str(row.get("name") or sym).strip()
        matched.append(
            {
                "event_date": event_date,
                "event_type": "earnings",
                "symbol": sym,
                "title": f"{sym} Earnings ({timing.upper()})",
                "title_zh": f"{sym} 财报发布 ({'盘前' if timing == 'bmo' else ('盘后' if timing == 'amc' else '待定')})",
                "timing": timing,
                "importance": "high",
                "source": "nasdaq_public_calendar",
                "company_name": name,
            }
        )
    return matched


def sync_upcoming_earnings(
    db: Session,
    days_ahead: int = 45,
    symbols: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """
    Best-effort sync of upcoming earnings dates from Nasdaq's public earnings calendar API.
    Zero fabrication: unreachable dates or symbols without scheduled releases are simply omitted.
    """
    ensure_macro_calendar_seeded(db)
    universe_set = {s.upper() for s in (symbols or settings.tickers)}
    today = us_eastern_today()
    days_clamped = max(7, min(int(days_ahead), 60))

    headers = {
        "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) USQuantTerminal/{__version__}",
        "Accept": "application/json, text/plain, */*",
    }
    saved = 0
    scanned = 0
    errors: List[str] = []

    with httpx.Client(headers=headers, timeout=10.0) as client:
        for offset in range(days_clamped + 1):
            dt = today + datetime.timedelta(days=offset)
            if dt.weekday() >= 5:
                continue
            d_str = dt.isoformat()
            url = f"https://api.nasdaq.com/api/calendar/earnings?date={d_str}"
            try:
                resp = client.get(url)
                resp.raise_for_status()
                events = parse_nasdaq_earnings_json(resp.json(), d_str, universe_set)
                scanned += 1
                for ev in events:
                    existing = (
                        db.query(CalendarEventDB)
                        .filter(
                            CalendarEventDB.event_type == "earnings",
                            CalendarEventDB.symbol == ev["symbol"],
                            CalendarEventDB.event_date == ev["event_date"],
                        )
                        .first()
                    )
                    if existing:
                        if existing.source != ev["source"]:
                            # A matching date and ticker do not make a user entry ours to edit.
                            continue
                        existing.timing = ev["timing"]
                        existing.title = ev["title"]
                        existing.title_zh = ev["title_zh"]
                        existing.source = ev["source"]
                        existing.updated_at = datetime.datetime.now(datetime.timezone.utc)
                    else:
                        db.add(
                            CalendarEventDB(
                                event_date=ev["event_date"],
                                event_type="earnings",
                                symbol=ev["symbol"],
                                title=ev["title"],
                                title_zh=ev["title_zh"],
                                timing=ev["timing"],
                                importance="high",
                                source=ev["source"],
                            )
                        )
                    saved += 1
            except (httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError) as e:
                logger.debug("sync_upcoming_earnings_failed: %s", type(e).__name__)
                errors.append(f"{d_str}: {type(e).__name__}")
                if len(errors) >= 5:
                    break
    if saved:
        db.commit()
    return {
        "synced_earnings_count": saved,
        "days_scanned": scanned,
        "warnings": errors[:5],
    }


class EarningsRefreshService:
    """Share one calendar job between automatic and manual requests."""

    def __init__(self):
        self._lock = threading.Lock()
        self._progress = {"status": "idle"}

    def get_refresh_status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._progress)

    def _begin(self) -> bool:
        with self._lock:
            if self._progress["status"] == "running":
                return False
            self._progress = {
                "status": "running",
                "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }
            return True

    def trigger_refresh_async(self) -> bool:
        if not self._begin():
            return False
        threading.Thread(target=self._worker, name="earnings-sync", daemon=True).start()
        return True

    def _worker(self) -> None:
        with SessionLocal() as db:
            self._sync(db)

    def refresh_manual(self, db: Session, days_ahead: int) -> Optional[Dict[str, Any]]:
        if self._begin():
            return self._sync(db, days_ahead)
        return None

    def _sync(self, db: Session, days_ahead: int = 45) -> Dict[str, Any]:
        try:
            result = sync_upcoming_earnings(db, days_ahead=days_ahead)
        except Exception as exc:
            logger.warning("Earnings sync failed (%s)", type(exc).__name__)
            result = {"synced_earnings_count": None, "days_scanned": None,
                      "warnings": ["earnings_sync_failed", type(exc).__name__]}
        failed = result["days_scanned"] in (None, 0)
        with self._lock:
            self._progress.update(
                **result, status="error" if failed else "completed",
                finished_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            )
        return result


earnings_service = EarningsRefreshService()


def upsert_calendar_event(
    db: Session,
    event_date: str,
    event_type: str,
    title: str,
    symbol: Optional[str] = None,
    title_zh: Optional[str] = None,
    timing: Optional[str] = None,
    importance: str = "high",
    source: str = "user_manual",
) -> Dict[str, Any]:
    sym_clean = symbol.strip().upper() if symbol and symbol.strip() else None
    et_clean = event_type.strip().lower()
    row = (
        db.query(CalendarEventDB)
        .filter(
            CalendarEventDB.event_date == event_date,
            CalendarEventDB.event_type == et_clean,
            CalendarEventDB.symbol == sym_clean,
            CalendarEventDB.title == title.strip(),
        )
        .first()
    )
    if row:
        row.title_zh = title_zh or row.title_zh
        row.timing = timing or row.timing
        row.importance = importance
        row.source = source
        row.updated_at = datetime.datetime.now(datetime.timezone.utc)
    else:
        row = CalendarEventDB(
            event_date=event_date,
            event_type=et_clean,
            symbol=sym_clean,
            title=title.strip(),
            title_zh=title_zh or title.strip(),
            timing=timing,
            importance=importance,
            source=source,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize_calendar_event(row)


def delete_calendar_event(db: Session, event_id: int) -> bool:
    row = db.query(CalendarEventDB).filter(CalendarEventDB.id == event_id).first()
    if not row:
        return False
    db.delete(row)
    db.commit()
    return True


def _serialize_calendar_event(row: CalendarEventDB, ref_date: Optional[datetime.date] = None) -> Dict[str, Any]:
    days_until: Optional[int] = None
    if ref_date:
        try:
            days_until = (datetime.date.fromisoformat(row.event_date) - ref_date).days
        except ValueError:
            pass
    return {
        "id": row.id,
        "event_date": row.event_date,
        "event_type": row.event_type,
        "symbol": row.symbol,
        "title": row.title,
        "title_zh": row.title_zh or row.title,
        "timing": row.timing,
        "importance": row.importance,
        "source": row.source,
        "days_until": days_until,
    }


def get_upcoming_earnings_map(
    db: Session,
    symbols: Sequence[str],
    as_of_date: Optional[str] = None,
    max_days_ahead: int = 90,
) -> Dict[str, Tuple[str, int]]:
    """
    Returns {symbol: (next_earnings_date, days_to_earnings)} strictly from persisted calendar_events.
    Missing symbols are absent (never fabricated).
    """
    if not symbols:
        return {}
    ref_dt = datetime.date.fromisoformat(as_of_date) if as_of_date else us_eastern_today()
    end_dt = ref_dt + datetime.timedelta(days=max_days_ahead)

    rows = (
        db.query(CalendarEventDB.symbol, CalendarEventDB.event_date)
        .filter(
            CalendarEventDB.event_type == "earnings",
            CalendarEventDB.symbol.in_([s.upper() for s in symbols]),
            CalendarEventDB.event_date >= ref_dt.isoformat(),
            CalendarEventDB.event_date <= end_dt.isoformat(),
        )
        .order_by(CalendarEventDB.event_date.asc())
        .all()
    )
    out: Dict[str, Tuple[str, int]] = {}
    for sym, ev_date in rows:
        if sym and sym not in out:
            try:
                d_until = (datetime.date.fromisoformat(ev_date) - ref_dt).days
                out[sym] = (ev_date, d_until)
            except ValueError:
                pass
    return out


def list_calendar_events(
    db: Session,
    days_ahead: int = 60,
    days_back: int = 7,
    event_type: Optional[str] = None,
    symbol: Optional[str] = None,
    *,
    read_only: bool = False,
) -> Dict[str, Any]:
    if not read_only:
        ensure_macro_calendar_seeded(db)
    ref_dt = us_eastern_today()
    start_str = (ref_dt - datetime.timedelta(days=max(0, days_back))).isoformat()
    end_str = (ref_dt + datetime.timedelta(days=max(1, days_ahead))).isoformat()

    q = db.query(CalendarEventDB).filter(
        CalendarEventDB.event_date >= start_str,
        CalendarEventDB.event_date <= end_str,
    )
    if event_type and event_type != "all":
        q = q.filter(CalendarEventDB.event_type == event_type.lower())
    if symbol:
        q = q.filter(CalendarEventDB.symbol == symbol.upper())

    rows = q.order_by(CalendarEventDB.event_date.asc(), CalendarEventDB.id.asc()).all()
    items = [_serialize_calendar_event(r, ref_date=ref_dt) for r in rows]
    if read_only and not symbol:
        # Include the same local schedule without seeding or committing the caller's session.
        seen = {(r.event_date, r.event_type, r.title) for r in rows if not r.symbol}
        for event in STATIC_MACRO_EVENTS + _generate_recurring_liquidity_dates():
            day, kind = event["event_date"], event["event_type"]
            if not start_str <= day <= end_str or (day, kind, event["title"]) in seen:
                continue
            if event_type and event_type not in ("all", kind):
                continue
            items.append(_serialize_calendar_event(
                CalendarEventDB(**event, timing="intraday", source="local_macro_schedule"), ref_dt
            ))
        items.sort(key=lambda item: item["event_date"])
    return {
        "as_of_date": ref_dt.isoformat(),
        "window_start": start_str,
        "window_end": end_str,
        "items": items,
        "macro_count": sum(1 for x in items if x["event_type"] != "earnings"),
        "earnings_count": sum(1 for x in items if x["event_type"] == "earnings"),
    }
