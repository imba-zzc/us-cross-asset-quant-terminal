from __future__ import annotations
import csv
import datetime
import io
import logging
import threading
import time
import urllib.request
from pathlib import Path
from typing import Dict, Optional, Tuple, Any

from .. import __version__
from ..models.market_data import InterestRateObservation
from http.client import HTTPException

logger = logging.getLogger(__name__)

class TreasuryRateProvider:
    """
    Fetches and caches official U.S. Department of the Treasury Daily Par Yield Curve Rates.
    Website: https://home.treasury.gov/resource-center/data-chart-center/interest-rates/
    """
    CSV_URL_TEMPLATE = (
        "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
        "daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv"
    )

    def __init__(self, cache_dir: Optional[Path] = None, ttl_seconds: int = 43200):
        self.cache_dir = cache_dir
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_seconds
        self._memory_cache: Dict[int, Tuple[float, Dict[datetime.date, Dict[str, float]]]] = {}
        self._lock = threading.Lock()

    def _fetch_year_csv(self, year: int) -> Optional[str]:
        url = self.CSV_URL_TEMPLATE.format(year=year)
        headers = {
            "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) OptionsAnalyticsEngine/{__version__}",
            "Accept": "text/csv,application/csv;q=0.9,*/*;q=0.8",
        }
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=12) as response:
                content = response.read().decode("utf-8-sig", errors="replace")
                if content and "Date" in content:
                    return content
        except (OSError, ValueError, HTTPException) as e:
            logger.warning("Failed to fetch U.S. Treasury CSV for year %d: %s", year, type(e).__name__)

        # Fallback to local disk cache if available
        if self.cache_dir:
            cache_file = self.cache_dir / f"treasury_{year}.csv"
            if cache_file.exists():
                try:
                    logger.info("Falling back to local disk cache: %s", cache_file)
                    return cache_file.read_text(encoding="utf-8")
                except (OSError, UnicodeError) as e:
                    logger.warning("Failed to read disk cache %s: %s", cache_file, type(e).__name__)

        return None

    def _parse_csv(self, csv_text: str) -> Dict[datetime.date, Dict[str, float]]:
        """
        Parses U.S. Treasury CSV content into a date-keyed dictionary of yields.
        Yields are parsed as decimals (e.g. 3.79% -> 0.0379).
        """
        date_map: Dict[datetime.date, Dict[str, float]] = {}
        reader = csv.reader(io.StringIO(csv_text.strip()))
        rows = list(reader)
        if not rows or len(rows) < 2:
            return date_map

        header = [col.strip().strip('"').strip() for col in rows[0]]
        date_col_idx = -1
        for idx, col in enumerate(header):
            if col.lower() == "date":
                date_col_idx = idx
                break

        if date_col_idx == -1:
            return date_map

        for row in rows[1:]:
            if not row or len(row) <= date_col_idx:
                continue
            date_str = row[date_col_idx].strip()
            if not date_str:
                continue

            # Parse date: typically MM/DD/YYYY or YYYY-MM-DD
            d_val: Optional[datetime.date] = None
            for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m-%d-%Y"):
                try:
                    d_val = datetime.datetime.strptime(date_str, fmt).date()
                    break
                except ValueError:
                    continue

            if not d_val:
                continue

            tenor_rates: Dict[str, float] = {}
            for idx, col in enumerate(header):
                if idx == date_col_idx or idx >= len(row):
                    continue
                val_str = row[idx].strip()
                if not val_str or val_str.upper() in ("N/A", "ND", ""):
                    continue
                try:
                    pct_val = float(val_str)
                    if pct_val < 0.0 or pct_val > 50.0:
                        continue
                    # U.S. Treasury par yield CSV is ALWAYS quoted in percentage points (e.g. 0.15 -> 0.0015, 3.79 -> 0.0379)
                    dec_val = pct_val / 100.0
                    col_norm = col.lower().replace(" ", "").replace("-", "")
                    tenor_rates[col_norm] = dec_val
                except ValueError:
                    continue

            if tenor_rates:
                date_map[d_val] = tenor_rates

        return date_map

    def _get_year_data(self, year: int) -> Dict[datetime.date, Dict[str, float]]:
        with self._lock:
            now = time.monotonic()
            if year in self._memory_cache:
                cached_time, cached_data = self._memory_cache[year]
                if now - cached_time < self.ttl_seconds and cached_data:
                    return cached_data

            csv_text = self._fetch_year_csv(year)
            if not csv_text:
                return {}

            # Save to disk cache if present
            if self.cache_dir:
                try:
                    (self.cache_dir / f"treasury_{year}.csv").write_text(csv_text, encoding="utf-8")
                except (OSError, UnicodeError) as e:
                    logger.debug("get_year_data_failed: %s", type(e).__name__)

            data = self._parse_csv(csv_text)
            self._memory_cache[year] = (now, data)
            return data

    def get_rate(self, valuation_date: str, tenor: str = "1M") -> Optional[InterestRateObservation]:
        """
        Retrieves the official U.S. Treasury par yield for the given valuation date and tenor.
        If the exact date is a weekend/holiday, walks back to the nearest preceding trading day.
        """
        try:
            val_d = datetime.datetime.strptime(valuation_date, "%Y-%m-%d").date()
        except ValueError:
            logger.error("Invalid valuation_date format: %s", valuation_date)
            return None

        year_data = self._get_year_data(val_d.year)
        lookup_data: Dict[datetime.date, Dict[str, float]] = dict(year_data) if year_data else {}
        if val_d.month == 1 and val_d.day <= 10:
            # Always merge prior year tail in early January without mutating memory cache
            prev_year_data = self._get_year_data(val_d.year - 1)
            if prev_year_data:
                merged = dict(prev_year_data)
                merged.update(lookup_data)
                lookup_data = merged

        if not lookup_data:
            logger.warning("No U.S. Treasury data available for year %d", val_d.year)
            return None

        # Find closest date <= val_d (up to 10 calendar days back to bridge holidays)
        target_date: Optional[datetime.date] = None
        for step in range(11):
            candidate = val_d - datetime.timedelta(days=step)
            if candidate in lookup_data:
                target_date = candidate
                break

        if not target_date:
            logger.warning("Could not find U.S. Treasury rate on or preceding %s", valuation_date)
            return None

        rates = lookup_data[target_date]
        tenor_norm = tenor.upper()

        # Preferred column matching
        rate_val: Optional[float] = None
        source_label: str = f"US_TREASURY_{tenor_norm}"

        if tenor_norm in ("1M", "1MO"):
            rate_val = rates.get("1mo") or rates.get("1month") or rates.get("1.5month") or rates.get("2mo") or rates.get("3mo")
            source_label = "US_TREASURY_1M"
        elif tenor_norm in ("3M", "3MO"):
            rate_val = rates.get("3mo") or rates.get("3month") or rates.get("2mo") or rates.get("1mo")
            source_label = "US_TREASURY_3M"
        elif tenor_norm in ("6M", "6MO"):
            rate_val = rates.get("6mo") or rates.get("6month") or rates.get("3mo")
            source_label = "US_TREASURY_6M"
        elif tenor_norm in ("1Y", "1YR"):
            rate_val = rates.get("1yr") or rates.get("1year")
            source_label = "US_TREASURY_1Y"
        elif tenor_norm in ("5Y", "5YR"):
            rate_val = rates.get("5yr") or rates.get("5year") or rates.get("3yr") or rates.get("7yr")
            source_label = "US_TREASURY_5Y"
        else:
            # Fallback to any short term rate
            rate_val = rates.get("1mo") or rates.get("3mo") or next(iter(rates.values()), None)

        if rate_val is None:
            logger.warning("No rate found for tenor %s in U.S. Treasury data for %s", tenor, target_date)
            return None

        return InterestRateObservation(
            valuation_date=valuation_date,
            rate=float(rate_val),
            source=source_label
        )

# Global singleton
_treasury_provider: Optional[TreasuryRateProvider] = None

def get_treasury_provider(cache_dir: Optional[Path] = None, ttl_seconds: int = 43200) -> TreasuryRateProvider:
    global _treasury_provider
    if _treasury_provider is None:
        _treasury_provider = TreasuryRateProvider(cache_dir=cache_dir, ttl_seconds=ttl_seconds)
    return _treasury_provider
