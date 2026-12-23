from __future__ import annotations
import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from functools import lru_cache
from typing import Optional, Set
import logging

logger = logging.getLogger(__name__)


def _eastern_zone():
    try:
        return ZoneInfo("America/New_York")
    except ZoneInfoNotFoundError as e:
        logger.warning("eastern_zone_unavailable: %s", type(e).__name__)
        return None


US_EASTERN = _eastern_zone()
if US_EASTERN is None:
    raise RuntimeError("eastern_zone_unavailable")


def us_eastern_now() -> datetime.datetime:
    """Returns current timestamp in US Eastern Time (America/New_York)."""
    return datetime.datetime.now(US_EASTERN)


def us_eastern_today() -> datetime.date:
    """Returns current calendar date in US Eastern Time (America/New_York)."""
    return us_eastern_now().date()


def _observed_fixed_holiday(year: int, month: int, day: int) -> datetime.date:
    """Standard US federal/NYSE observed rule: Sat -> Fri, Sun -> Mon."""
    d = datetime.date(year, month, day)
    if d.weekday() == 5:  # Saturday
        return d - datetime.timedelta(days=1)
    if d.weekday() == 6:  # Sunday
        return d + datetime.timedelta(days=1)
    return d


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> datetime.date:
    """Returns the n-th (1-based) occurrence of weekday (0=Mon..6=Sun) in month."""
    first = datetime.date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + datetime.timedelta(days=offset + (n - 1) * 7)


def _last_weekday(year: int, month: int, weekday: int) -> datetime.date:
    """Returns the last occurrence of weekday (0=Mon..6=Sun) in month."""
    if month == 12:
        last = datetime.date(year, 12, 31)
    else:
        last = datetime.date(year, month + 1, 1) - datetime.timedelta(days=1)
    offset = (last.weekday() - weekday) % 7
    return last - datetime.timedelta(days=offset)


def _easter_sunday(year: int) -> datetime.date:
    """Anonymous Gregorian algorithm for Western Easter Sunday."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return datetime.date(year, month, day)


@lru_cache(maxsize=64)
def us_equity_holidays(year: int) -> Set[datetime.date]:
    """
    Returns standard NYSE / US equity options full market holidays for a given year.
    Note: Includes the 2018 and 2025 mourning closures.
    """
    holidays: Set[datetime.date] = set()

    # New Year's Day (if Jan 1 is Saturday, NYSE usually does not close prior Dec 31,
    # except federal holiday rules; Jan 1 Sunday -> observed Jan 2 Monday)
    ny = datetime.date(year, 1, 1)
    if ny.weekday() == 6:
        holidays.add(datetime.date(year, 1, 2))
    elif ny.weekday() < 5:
        holidays.add(ny)
    # Check if next year's Jan 1 is Saturday -> Dec 31 of current year rarely closed by NYSE, skip

    # MLK Jr. Day (3rd Monday in January)
    holidays.add(_nth_weekday(year, 1, 0, 3))
    # Presidents' Day / Washington's Birthday (3rd Monday in February)
    holidays.add(_nth_weekday(year, 2, 0, 3))
    # Good Friday (2 days before Easter Sunday)
    holidays.add(_easter_sunday(year) - datetime.timedelta(days=2))
    # Memorial Day (last Monday in May)
    holidays.add(_last_weekday(year, 5, 0))
    # Juneteenth (June 19, observed since 2022)
    if year >= 2022:
        holidays.add(_observed_fixed_holiday(year, 6, 19))
    # Independence Day (July 4)
    holidays.add(_observed_fixed_holiday(year, 7, 4))
    # Labor Day (1st Monday in September)
    holidays.add(_nth_weekday(year, 9, 0, 1))
    # Thanksgiving Day (4th Thursday in November)
    holidays.add(_nth_weekday(year, 11, 3, 4))
    # Christmas Day (December 25)
    holidays.add(_observed_fixed_holiday(year, 12, 25))

    holidays.update(d for d in (datetime.date(2018, 12, 5), datetime.date(2025, 1, 9)) if d.year == year)
    return holidays


def equity_close(day: datetime.date) -> datetime.time:
    early = ((day.month, day.day) in {(7, 3), (12, 24)}
             or day == _nth_weekday(day.year, 11, 3, 4) + datetime.timedelta(days=1))
    return datetime.time(13 if early else 16)


@lru_cache(maxsize=64)
def us_bond_holidays(year: int) -> Set[datetime.date]:
    """
    Returns US SIFMA / Federal Reserve bank holidays used for USD CDS settlement
    (NYSE holidays plus Columbus Day and Veterans Day).
    """
    holidays = set(us_equity_holidays(year))
    # Columbus Day (2nd Monday in October)
    holidays.add(_nth_weekday(year, 10, 0, 2))
    # Veterans Day (November 11, observed)
    holidays.add(_observed_fixed_holiday(year, 11, 11))
    return holidays


def is_us_equity_trading_day(d: datetime.date) -> bool:
    return d.weekday() < 5 and d not in us_equity_holidays(d.year)


def is_us_bond_business_day(d: datetime.date) -> bool:
    return d.weekday() < 5 and d not in us_bond_holidays(d.year)


def previous_us_trading_day(ref: Optional[datetime.date] = None) -> datetime.date:
    """Returns the most recent completed US equity trading day strictly before ref (defaults to ET today)."""
    cur = (ref or us_eastern_today()) - datetime.timedelta(days=1)
    while not is_us_equity_trading_day(cur):
        cur -= datetime.timedelta(days=1)
    return cur


def previous_us_bond_business_day(ref: datetime.date) -> datetime.date:
    cur = ref - datetime.timedelta(days=1)
    while not is_us_bond_business_day(cur):
        cur -= datetime.timedelta(days=1)
    return cur


def add_us_business_days(d: datetime.date, n: int, bond_calendar: bool = False) -> datetime.date:
    """Adds n US business days to date d."""
    check = is_us_bond_business_day if bond_calendar else is_us_equity_trading_day
    cur = d
    added = 0
    while added < n:
        cur += datetime.timedelta(days=1)
        if check(cur):
            added += 1
    return cur


def adjust_modified_following(d: datetime.date, bond_calendar: bool = True) -> datetime.date:
    """Modified Following business day adjustment for ISDA IMM coupon dates."""
    check = is_us_bond_business_day if bond_calendar else is_us_equity_trading_day
    if check(d):
        return d
    cur = d
    while not check(cur):
        cur += datetime.timedelta(days=1)
    if cur.month != d.month:
        cur = d
        while not check(cur):
            cur -= datetime.timedelta(days=1)
    return cur
