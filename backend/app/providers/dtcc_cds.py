from __future__ import annotations
import csv
import datetime
import io
import logging
import math
import statistics
import urllib.error
import urllib.request
import zipfile
from collections import defaultdict
from dataclasses import dataclass, asdict
import json
from ..config import settings
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Tuple

from .. import __version__
from ..analytics.cds_pricing import (
    clean_upfront_to_par_spread,
    dirty_upfront_to_par_spread,
    implied_cumulative_default_prob,
    par_spread_to_upfront,
)
from ..analytics.market_calendar import us_eastern_today
from ..models.cds import CdsDailyObservation, CdsEntityConfig, CdsSampleTrade
from .treasury import TreasuryRateProvider, get_treasury_provider
from http.client import HTTPException

logger = logging.getLogger(__name__)


@dataclass
class _RawCdsTrade:
    symbol: str
    trade_date: datetime.date
    maturity_date: datetime.date
    tenor_years: float
    coupon_dec: float
    notional: float
    notional_display: str
    ufro_amount: Optional[float]
    ufro_abs_ratio: Optional[float]
    direct_spread_dec: Optional[float]
    clean_upfront_from_quote: Optional[float]
    dissemination_id: Optional[str]
    execution_timestamp: Optional[str]
    platform: Optional[str]
    cleared: Optional[str]
    data_source: str


def resolve_causal_anchor(anchors, target_date, max_age_days):
    eligible = [(d, v) for d, v in anchors if d <= target_date and 5 <= v <= 10000]
    if not eligible:
        return None, None, None
    day = max(d for d, _ in eligible)
    age = (target_date - day).days
    value = statistics.median(v for d, v in eligible if d == day)
    return day.isoformat(), age, value if age <= max_age_days else None


class DtccCdsProvider:
    """
    Fetches and parses official DTCC Public Price Dissemination (PPD) cumulative credit trade tapes:
      - SEC SBSDR (`SEC_CUMULATIVE_CREDITS_YYYY_MM_DD.zip`): Single-name corporate CDS
      - CFTC SDR (`CFTC_CUMULATIVE_CREDITS_YYYY_MM_DD.zip`): Credit indices (CDX.NA.IG, CDX.NA.HY)

    All DTCC-specific HTTP fetching, ZIP/CSV parsing, disk caching, and unsigned UFRO
    sign disambiguation remain encapsulated in this provider layer.
    """

    SEC_URL = "https://pddata.dtcc.com/ppd/api/report/cumulative/sec/SEC_CUMULATIVE_CREDITS_{date_tag}.zip"
    CFTC_URL = "https://pddata.dtcc.com/ppd/api/report/cumulative/cftc/CFTC_CUMULATIVE_CREDITS_{date_tag}.zip"

    def __init__(
        self,
        entities: List[CdsEntityConfig],
        cache_dir: Optional[Path] = None,
        treasury_provider: Optional[TreasuryRateProvider] = None,
        recovery_rate: float = 0.40,
        tenor_min_years: float = 3.75,
        tenor_max_years: float = 5.75,
        fallback_rf_rate: float = 0.041,
    ):
        self.entities = entities
        self.entity_map: Dict[str, CdsEntityConfig] = {e.symbol: e for e in entities}
        self.sec_entities = [e for e in entities if e.category != "benchmark"]
        self.cftc_entities = [e for e in entities if e.category == "benchmark"]

        self.cache_dir = Path(cache_dir) if cache_dir else None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

        self.treasury_provider = treasury_provider or get_treasury_provider(
            cache_dir=self.cache_dir / "treasury" if self.cache_dir else None
        )
        self.recovery_rate = recovery_rate
        self.tenor_min_years = tenor_min_years
        self.tenor_max_years = tenor_max_years
        self.fallback_rf_rate = fallback_rf_rate

    def _download_zip(
        self,
        url: str,
        cache_name: str,
        is_recent: bool = False,
        allow_negative_cache: bool = False,
    ) -> Optional[bytes]:
        cache_path = self.cache_dir / cache_name if self.cache_dir else None
        if cache_path and cache_path.exists() and not is_recent:
            try:
                raw = cache_path.read_bytes()
                if raw == b"MISSING":
                    if allow_negative_cache:
                        return None
                    # Stale negative sentinel on a recent date: retry network
                elif len(raw) > 22:
                    return raw
            except OSError as e:
                logger.debug("download_zip_failed: %s", type(e).__name__)

        headers = {
            "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) QuantCDSMonitor/{__version__}",
            "Accept": "*/*",
        }
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
                if cache_path and len(data) > 22:
                    try:
                        cache_path.write_bytes(data)
                    except OSError as e:
                        logger.debug("download_zip_failed: %s", type(e).__name__)
                return data
        except urllib.error.HTTPError as e:
            # Only cache HTTP 404 (confirmed absent archive) for dates safely past long holiday weekends (>7d).
            # Never permanently cache 403/429 transient WAF or rate-limit responses.
            if e.code == 404 and cache_path and allow_negative_cache and not is_recent:
                try:
                    cache_path.write_bytes(b"MISSING")
                except OSError as e:
                    logger.debug("download_zip_failed: %s", type(e).__name__)
            logger.debug("DTCC HTTP %s", e.code)
            return None
        except (OSError, ValueError, HTTPException) as e:
            logger.warning("dtcc_fetch_failed: %s", type(e).__name__)
            # Fall back to cached copy if recent re-fetch failed
            if cache_path and cache_path.exists():
                try:
                    raw = cache_path.read_bytes()
                    if raw != b"MISSING" and len(raw) > 22:
                        return raw
                except OSError as e:
                    logger.debug("download_zip_failed: %s", type(e).__name__)
            return None

    def _iter_csv_rows_from_zip(self, zip_bytes: bytes) -> Iterator[Dict[str, str]]:
        try:
            with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                names = zf.namelist()
                if not names:
                    return
                with zf.open(names[0]) as f:
                    reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", errors="replace"))
                    for row in reader:
                        yield row
        except (OSError, zipfile.BadZipFile, csv.Error, ValueError, KeyError, RuntimeError) as e:
            logger.warning("Failed parsing DTCC ZIP payload: %s", type(e).__name__)
            return

    def _match_entity(
        self, row: Dict[str, str], candidates: List[CdsEntityConfig]
    ) -> Optional[CdsEntityConfig]:
        uan = (row.get("Underlying Asset Name") or "").strip()
        upi = (row.get("UPI Underlier Name") or "").strip()
        uid = (row.get("Underlier ID-Leg 1") or "").strip()
        combined = f"{uan} | {upi} | {uid}".lower()
        for ent in candidates:
            for pat in ent.match_patterns:
                if pat in combined:
                    return ent
        return None

    @staticmethod
    def _parse_float(val: Optional[str]) -> Optional[float]:
        if not val:
            return None
        cleaned = val.replace(",", "").replace("+", "").strip()
        if not cleaned:
            return None
        try:
            value = float(cleaned)
            return value if math.isfinite(value) else None
        except ValueError:
            return None

    def _get_risk_free_rate(self, trade_date_str: str) -> Tuple[Optional[float], str]:
        try:
            obs = self.treasury_provider.get_rate(trade_date_str, tenor="5Y")
            if obs and obs.valuation_date <= trade_date_str and math.isfinite(obs.rate):
                return obs.rate, obs.source
        except Exception as e:
            logger.debug("Treasury 5Y lookup failed for %s: %s", trade_date_str, type(e).__name__)
            return None, "treasury_5y_failed"
        return self.fallback_rf_rate, "FALLBACK_5Y"

    def parse_sec_rows(
        self, rows: Iterable[Dict[str, str]], trade_date: datetime.date
    ) -> List[_RawCdsTrade]:
        trades: List[_RawCdsTrade] = []
        for row in rows:
            # Treat the public tape date as the earliest possible disclosure day.
            published = row.get("Dissemination Timestamp") or row.get("Dissemination timestamp")
            if published and published[:10] > trade_date.isoformat():
                continue
            if (row.get("Action type") or "").strip() != "NEWT":
                continue
            if (row.get("Event type") or "").strip() != "TRAD":
                continue

            fisn = (row.get("UPI FISN") or "").strip()
            # Strictly filter to Senior Single-Name Corporate CDS (excludes loan DDTL / bond TRS)
            if "CDS Corp SN Sr" not in fisn:
                continue

            ccy = (row.get("Notional currency-Leg 1") or "").strip().upper()
            if ccy != "USD":
                continue

            ent = self._match_entity(row, self.sec_entities)
            if not ent:
                continue

            exp_s = (row.get("Expiration Date") or "").strip()
            if len(exp_s) < 10:
                continue
            try:
                mat_d = datetime.date.fromisoformat(exp_s[:10])
            except ValueError:
                continue

            tenor_years = (mat_d - trade_date).days / 365.25
            # Capture 1Y (0.5-1.75), 3Y (2.25-3.75), 5Y (3.75-5.75), and 10Y (8.0-11.2) from the same tape
            if not (0.5 <= tenor_years <= 11.2):
                continue

            notional_raw = (row.get("Notional amount-Leg 1") or "").strip()
            notional = self._parse_float(notional_raw)
            if notional is None or notional < 50_000:
                continue

            # Parse coupon (standard SNAC is 0.01 = 100 bps or 0.05 = 500 bps)
            fixed_raw = self._parse_float(row.get("Fixed rate-Leg 1"))
            if fixed_raw is not None and fixed_raw > 0:
                coupon_dec = fixed_raw  # SDR Fixed rate-Leg 1 is already decimal
                # Guard against corrupted coupon prints outside standard SNAC [0.0025, 0.10]
                if not (settings.CDS_SNAC_MIN <= coupon_dec <= settings.CDS_SNAC_MAX):
                    coupon_dec = ent.standard_coupon_bps / 10000.0
            else:
                coupon_dec = ent.standard_coupon_bps / 10000.0

            is_package = (row.get("Package indicator") or "").strip().upper() == "TRUE"

            # Parse UFRO upfront payment
            utype = (row.get("Other payment type") or "").strip().upper()
            ufro_val = self._parse_float(row.get("Other payment amount")) if utype == "UFRO" else None
            ufro_abs_ratio: Optional[float] = None
            if ufro_val is not None and ufro_val > 0 and not is_package:
                ratio = abs(ufro_val) / notional
                # Sanity bound: upfront cannot exceed 90% of notional
                if 0.00005 <= ratio <= 0.90:
                    ufro_abs_ratio = ratio

            # Parse direct Spread-Leg 1
            spread_val = self._parse_float(row.get("Spread-Leg 1"))
            direct_spread_dec: Optional[float] = None
            clean_upfront_quote: Optional[float] = None

            if spread_val is not None and spread_val > 0:
                if ent.is_points_upfront:
                    # High-yield CDS (e.g. CoreWeave) sometimes reports points upfront / 10000 in Spread-Leg 1
                    # e.g., 0.0016 -> 16% clean upfront (0.16). Validate against UFRO if present.
                    if ufro_abs_ratio is not None and abs(spread_val * 100.0 - ufro_abs_ratio) < 0.03:
                        clean_upfront_quote = spread_val * 100.0
                else:
                    # Normal IG/Crossover running par spread in decimal (e.g. 0.0148 = 148 bps)
                    if 0.0005 <= spread_val <= 0.30:
                        direct_spread_dec = spread_val

            if direct_spread_dec is None and ufro_abs_ratio is None and clean_upfront_quote is None:
                continue

            trades.append(
                _RawCdsTrade(
                    symbol=ent.symbol,
                    trade_date=trade_date,
                    maturity_date=mat_d,
                    tenor_years=tenor_years,
                    coupon_dec=coupon_dec,
                    notional=notional,
                    notional_display=notional_raw,
                    ufro_amount=ufro_val,
                    ufro_abs_ratio=ufro_abs_ratio,
                    direct_spread_dec=direct_spread_dec,
                    clean_upfront_from_quote=clean_upfront_quote,
                    dissemination_id=(row.get("Dissemination Identifier") or "").strip() or None,
                    execution_timestamp=(row.get("Execution Timestamp") or "").strip() or None,
                    platform=(row.get("Platform identifier") or "").strip() or None,
                    cleared=(row.get("Cleared") or "").strip() or None,
                    data_source="DTCC_SEC_SBSDR",
                )
            )
        return trades

    def parse_cftc_rows(
        self, rows: Iterable[Dict[str, str]], trade_date: datetime.date
    ) -> List[_RawCdsTrade]:
        """Parses 5Y on-the-run CDX.NA.IG and CDX.NA.HY benchmark trades from DTCC CFTC Credits."""
        trades: List[_RawCdsTrade] = []
        for row in rows:
            # Treat the public tape date as the earliest possible disclosure day.
            published = row.get("Dissemination Timestamp") or row.get("Dissemination timestamp")
            if published and published[:10] > trade_date.isoformat():
                continue
            if (row.get("Action type") or "").strip() != "NEWT":
                continue
            if (row.get("Event type") or "").strip() != "TRAD":
                continue
            ccy = (row.get("Notional currency-Leg 1") or "").strip().upper()
            if ccy != "USD":
                continue
            is_package = (row.get("Package indicator") or "").strip().upper() == "TRUE"
            if is_package:
                continue

            ent = self._match_entity(row, self.cftc_entities)
            if not ent:
                continue

            # Exclude options/swaptions on CDX (only plain index CDS)
            if (row.get("Option Type") or "").strip() or (row.get("Strike Price") or "").strip():
                continue

            exp_s = (row.get("Expiration Date") or "").strip()
            if len(exp_s) < 10:
                continue
            try:
                mat_d = datetime.date.fromisoformat(exp_s[:10])
            except ValueError:
                continue

            tenor_years = (mat_d - trade_date).days / 365.25
            if not (self.tenor_min_years <= tenor_years <= self.tenor_max_years):
                continue

            notional_raw = (row.get("Notional amount-Leg 1") or "").strip()
            notional = self._parse_float(notional_raw)
            if notional is None or notional < 1_000_000:
                continue

            coupon_dec = ent.standard_coupon_bps / 10000.0
            spread_val = self._parse_float(row.get("Spread-Leg 1"))
            price_val = self._parse_float(row.get("Price"))
            direct_spread_dec: Optional[float] = None
            clean_upfront_quote: Optional[float] = None

            if ent.symbol == "CDX_IG":
                if spread_val is not None and 0.0020 <= spread_val <= 0.0300:
                    direct_spread_dec = spread_val
            elif ent.symbol == "CDX_HY":
                # CDX.NA.HY trades on clean price (typically 80-115).
                # DTCC CFTC often reports clean price divided by 10,000 in Spread-Leg 1 (e.g. 0.01052 = 105.20)
                # or clean price directly in Price (e.g. 105.20).
                clean_px: Optional[float] = None
                if price_val is not None and 60.0 <= price_val <= 125.0:
                    clean_px = price_val
                elif spread_val is not None and 0.0060 <= spread_val <= 0.0125:
                    clean_px = spread_val * 10000.0
                if clean_px is not None:
                    # Clean upfront = (100 - Clean Price) / 100
                    clean_upfront_quote = (100.0 - clean_px) / 100.0

            if direct_spread_dec is None and clean_upfront_quote is None:
                continue

            trades.append(
                _RawCdsTrade(
                    symbol=ent.symbol,
                    trade_date=trade_date,
                    maturity_date=mat_d,
                    tenor_years=tenor_years,
                    coupon_dec=coupon_dec,
                    notional=notional,
                    notional_display=notional_raw,
                    ufro_amount=self._parse_float(row.get("Other payment amount")),
                    ufro_abs_ratio=None,
                    direct_spread_dec=direct_spread_dec,
                    clean_upfront_from_quote=clean_upfront_quote,
                    dissemination_id=(row.get("Dissemination Identifier") or "").strip() or None,
                    execution_timestamp=(row.get("Execution Timestamp") or "").strip() or None,
                    platform=(row.get("Platform identifier") or "").strip() or None,
                    cleared=(row.get("Cleared") or "").strip() or None,
                    data_source="DTCC_CFTC_SDR",
                )
            )
        return trades

    def fetch_raw_trades_for_date(
        self, trade_date: datetime.date, today: Optional[datetime.date] = None
    ) -> List[_RawCdsTrade]:
        ref_today = today or us_eastern_today()
        age_days = (ref_today - trade_date).days
        is_recent = age_days <= 4
        allow_negative_cache = age_days > 7
        date_tag = trade_date.strftime("%Y_%m_%d")
        all_trades: List[_RawCdsTrade] = []

        sec_bytes = self._download_zip(
            self.SEC_URL.format(date_tag=date_tag),
            f"SEC_CUMULATIVE_CREDITS_{date_tag}.zip",
            is_recent=is_recent,
            allow_negative_cache=allow_negative_cache,
        )
        if sec_bytes:
            all_trades.extend(self.parse_sec_rows(self._iter_csv_rows_from_zip(sec_bytes), trade_date))

        if self.cftc_entities:
            cftc_bytes = self._download_zip(
                self.CFTC_URL.format(date_tag=date_tag),
                f"CFTC_CUMULATIVE_CREDITS_{date_tag}.zip",
                is_recent=is_recent,
                allow_negative_cache=allow_negative_cache,
            )
            if cftc_bytes:
                all_trades.extend(self.parse_cftc_rows(self._iter_csv_rows_from_zip(cftc_bytes), trade_date))

        return all_trades

    @staticmethod
    def encode_tapes(trades):
        tapes = defaultdict(list)
        for t in sorted(trades, key=repr):
            tapes[t.symbol, t.trade_date.isoformat()].append(asdict(t))
        return {k: json.dumps(v, default=str) for k, v in tapes.items()}

    @staticmethod
    def decode_tape(payload):
        for row in json.loads(payload):
            for key in ("trade_date", "maturity_date"):
                row[key] = datetime.date.fromisoformat(row[key])
            yield _RawCdsTrade(**row)

    def resolve_daily_observations(
        self,
        raw_trades: List[_RawCdsTrade],
        historical_anchors: Optional[Dict[str, List[Tuple[datetime.date, float]]]] = None,
        saved_rates=None,
    ) -> List[CdsDailyObservation]:
        """
        Aggregates raw DTCC trades across a window of dates into auditable daily 5Y CDS observations.
        Uses temporal direct-spread anchors (combining current batch + historical DB anchors)
        to disambiguate unsigned DTCC UFRO payments without later dates or regime priors.
        """
        by_symbol_date: Dict[str, Dict[datetime.date, List[_RawCdsTrade]]] = defaultdict(
            lambda: defaultdict(list)
        )
        for tr in sorted(raw_trades, key=repr):
            by_symbol_date[tr.symbol][tr.trade_date].append(tr)

        # Cache risk-free rate per date
        rf_cache: Dict[str, Tuple[Optional[float], str]] = dict(saved_rates or {})

        def get_rf(dt: datetime.date) -> Tuple[Optional[float], str]:
            ds = dt.isoformat()
            if ds not in rf_cache:
                rf_cache[ds] = self._get_risk_free_rate(ds)
            return rf_cache[ds]

        observations: List[CdsDailyObservation] = []

        for symbol, date_buckets in sorted(by_symbol_date.items()):
            ent = self.entity_map.get(symbol)
            if not ent:
                continue

            # Pass 1: Build direct-spread temporal anchors (merged with historical DB anchors if provided)
            anchors: List[Tuple[datetime.date, float]] = []
            if ent.category != "benchmark" and not ent.is_points_upfront:
                direct_anchors_raw: Dict[datetime.date, List[float]] = defaultdict(list)
                if historical_anchors and symbol in historical_anchors:
                    for h_dt, h_bps in historical_anchors[symbol]:
                        if h_dt not in date_buckets:
                            direct_anchors_raw[h_dt].append(h_bps)
                for dt, trades in date_buckets.items():
                    for tr in trades:
                        if not (self.tenor_min_years <= tr.tenor_years <= self.tenor_max_years):
                            continue
                        if tr.direct_spread_dec is not None and 5 <= tr.direct_spread_dec * 10000 <= 10000:
                            direct_anchors_raw[dt].append(tr.direct_spread_dec * 10000.0)

                anchors = sorted(
                    (dt, statistics.median(vals))
                    for dt, vals in direct_anchors_raw.items()
                    if vals
                )

            # Pass 2: Resolve each trading day
            for dt in sorted(date_buckets.keys()):
                day_trades = date_buckets[dt]
                r_val, r_src = get_rf(dt)
                anchor_date, anchor_age, anchor_bps = resolve_causal_anchor(anchors, dt, settings.CDS_ANCHOR_MAX_AGE_DAYS)
                directions = []
                audit = dict(anchor_date=anchor_date, anchor_age_days=anchor_age, anchor_bps=anchor_bps,
                             direct_anchor_bps=anchor_bps if anchor_age == 0 else None)

                # Primary benchmark bucket must remain 5Y [3.75, 5.75] (or 2.5Y-5.85Y fallback)
                primary_pool = [t for t in day_trades if 2.5 <= t.tenor_years <= 5.85]
                if not primary_pool:
                    continue

                # Prioritize 5Y trades; only fall back to 3Y-4Y if zero 5Y prints exist for this name/day
                five_y_trades = [
                    t for t in primary_pool if self.tenor_min_years <= t.tenor_years <= self.tenor_max_years
                ]
                if five_y_trades:
                    active_trades = five_y_trades
                    tenor_label = "5Y"
                else:
                    active_trades = primary_pool
                    med_tenor = statistics.median(t.tenor_years for t in active_trades)
                    tenor_label = f"{round(med_tenor)}Y"

                # Within 5Y trades, prefer on-the-run (most frequent maturity date) if >= 2 trades share it
                if len(active_trades) >= 3:
                    mat_counts: Dict[datetime.date, int] = defaultdict(int)
                    for t in active_trades:
                        mat_counts[t.maturity_date] += 1
                    top_mat, top_cnt = max(mat_counts.items(), key=lambda kv: (kv[1], kv[0]))
                    if top_cnt >= 2:
                        active_trades = [t for t in active_trades if t.maturity_date == top_mat]

                derived_spreads: List[float] = []
                direct_cnt = 0
                ufro_cnt = 0
                sample_prints: List[CdsSampleTrade] = []
                warnings: List[str] = []

                if r_val is None:
                    warnings.append("missing_cds_rate")
                if tenor_label != "5Y":
                    warnings.append(f"fallback_tenor_{tenor_label}_no_5y_prints")

                # Cache per-day inversion results by exact maturity, coupon and upfront.
                inv_cache: Dict[Tuple[datetime.date, float, float, str], Optional[float]] = {}

                for tr in active_trades:
                    sp_bps: Optional[float] = None
                    clean_uf_pct: Optional[float] = None
                    method = "unavailable"

                    if tr.direct_spread_dec is not None:
                        sp_bps = tr.direct_spread_dec * 10000.0
                        method = "direct_spread"
                        direct_cnt += 1
                    elif r_val is not None and tr.clean_upfront_from_quote is not None:
                        cu_key = (tr.maturity_date, tr.coupon_dec, tr.clean_upfront_from_quote, "cu")
                        if cu_key not in inv_cache:
                            inv_cache[cu_key] = clean_upfront_to_par_spread(
                                tr.clean_upfront_from_quote,
                                tr.coupon_dec,
                                dt,
                                tr.maturity_date,
                                r=r_val,
                                recovery=self.recovery_rate,
                            )
                        sp_dec = inv_cache[cu_key]
                        if sp_dec is not None:
                            sp_bps = sp_dec * 10000.0
                            clean_uf_pct = tr.clean_upfront_from_quote * 100.0
                            method = "isda_clean_upfront"
                            ufro_cnt += 1
                    elif r_val is not None and tr.ufro_abs_ratio is not None:
                        ratio_r = tr.ufro_abs_ratio
                        k_pos = (tr.maturity_date, tr.coupon_dec, ratio_r, "pos")
                        k_neg = (tr.maturity_date, tr.coupon_dec, ratio_r, "neg")
                        if k_pos not in inv_cache:
                            inv_cache[k_pos] = dirty_upfront_to_par_spread(
                                +tr.ufro_abs_ratio,
                                tr.coupon_dec,
                                dt,
                                tr.maturity_date,
                                r=r_val,
                                recovery=self.recovery_rate,
                            )
                        if k_neg not in inv_cache:
                            inv_cache[k_neg] = dirty_upfront_to_par_spread(
                                -tr.ufro_abs_ratio,
                                tr.coupon_dec,
                                dt,
                                tr.maturity_date,
                                r=r_val,
                                recovery=self.recovery_rate,
                            )
                        sp_pos = inv_cache[k_pos]
                        sp_neg = inv_cache[k_neg]

                        chosen_dec: Optional[float] = None
                        if sp_pos is not None and sp_neg is None:
                            chosen_dec = sp_pos
                        elif sp_neg is not None and sp_pos is None:
                            chosen_dec = sp_neg
                        elif sp_pos is not None and sp_neg is not None:
                            if anchor_bps is not None:
                                d_pos = abs(sp_pos * 10000.0 - anchor_bps)
                                d_neg = abs(sp_neg * 10000.0 - anchor_bps)
                                if d_pos != d_neg:
                                    chosen_dec = sp_pos if d_pos < d_neg else sp_neg
                        reason = ("single_feasible" if sp_pos is None or sp_neg is None else "nearest_direct")
                        if chosen_dec is None:
                            reason = ("no_anchor" if anchor_age is None else "expired_anchor" if anchor_bps is None
                                      else "ambiguous_or_invalid")
                            warnings.append(reason)
                        directions.append(dict(id=tr.dissemination_id, reason=reason,
                            positive_bps=sp_pos * 10000 if sp_pos is not None else None,
                            negative_bps=sp_neg * 10000 if sp_neg is not None else None,
                            chosen_bps=chosen_dec * 10000 if chosen_dec is not None else None))

                        if chosen_dec is not None:
                            sp_bps = chosen_dec * 10000.0
                            method = "isda_upfront_implied"
                            ufro_cnt += 1

                    if sp_bps is not None and 5.0 <= sp_bps <= 10000.0:
                        derived_spreads.append(sp_bps)
                        if len(sample_prints) < 6:
                            sample_prints.append(
                                CdsSampleTrade(
                                    dissemination_id=tr.dissemination_id,
                                    execution_timestamp=tr.execution_timestamp,
                                    maturity_date=tr.maturity_date.isoformat(),
                                    tenor_years=round(tr.tenor_years, 2),
                                    notional_display=tr.notional_display,
                                    coupon_bps=round(tr.coupon_dec * 10000.0, 1),
                                    upfront_amount=round(tr.ufro_amount, 2) if tr.ufro_amount is not None else None,
                                    upfront_pct=round(clean_uf_pct, 3) if clean_uf_pct is not None else None,
                                    reported_spread_bps=round(tr.direct_spread_dec * 10000.0, 2)
                                    if tr.direct_spread_dec is not None
                                    else None,
                                    derived_par_spread_bps=round(sp_bps, 2),
                                    method=method,
                                    platform=tr.platform,
                                    cleared=tr.cleared,
                                )
                            )

                if not derived_spreads:
                    observations.append(CdsDailyObservation(
                        **audit, symbol=symbol, entity_name=ent.name, category=ent.category,
                        trade_date=dt.isoformat(), status="unavailable", confidence="unavailable",
                        directions=directions, warnings=warnings or ["no_valid_spread"],
                        risk_free_rate=r_val, rate_source=r_src, recovery_rate=self.recovery_rate,
                        data_source=active_trades[0].data_source))
                    continue

                # Outlier robustness: if >= 4 prints, trim extreme prints > 35% away from median
                med_raw = statistics.median(derived_spreads)
                if len(derived_spreads) >= 4:
                    filtered = [s for s in derived_spreads if abs(s - med_raw) <= max(25.0, 0.35 * med_raw)]
                    if filtered:
                        derived_spreads = filtered

                final_spread = round(statistics.median(derived_spreads), 2)
                min_spread = round(min(derived_spreads), 2)
                max_spread = round(max(derived_spreads), 2)

                # Representative maturity date & coupon
                rep_mat = max(
                    {t.maturity_date for t in active_trades},
                    key=lambda m: (sum(1 for t in active_trades if t.maturity_date == m), m),
                )
                rep_tenor = round((rep_mat - dt).days / 365.25, 2)
                rep_coupon = round(statistics.median(t.coupon_dec * 10000.0 for t in active_trades), 1)

                # Compute exact ISDA clean upfront once on the daily median par spread
                med_upfront = None
                if r_val is not None:
                    _, cu_med, _ = par_spread_to_upfront(
                        final_spread / 10000.0,
                        rep_coupon / 10000.0,
                        dt,
                        rep_mat,
                        r=r_val,
                        recovery=self.recovery_rate,
                    )
                    med_upfront = round(cu_med * 100.0, 3)

                if direct_cnt > 0 and ufro_cnt > 0:
                    pricing_method = "direct_and_isda_implied"
                elif direct_cnt > 0:
                    pricing_method = "direct_spread"
                else:
                    pricing_method = "isda_upfront_implied"

                pd_5y = implied_cumulative_default_prob(final_spread, 5.0, self.recovery_rate)

                # Resolve secondary credit curve tenors (1Y, 3Y, 10Y) from the same day's DTCC tape
                def _resolve_bucket_median(bucket_trades: List[_RawCdsTrade]) -> Optional[float]:
                    if not bucket_trades:
                        return None
                    vals: List[float] = []
                    for bt in bucket_trades:
                        b_sp: Optional[float] = None
                        if bt.direct_spread_dec is not None:
                            b_sp = bt.direct_spread_dec * 10000.0
                        elif r_val is not None and bt.clean_upfront_from_quote is not None:
                            b_dec = clean_upfront_to_par_spread(
                                bt.clean_upfront_from_quote,
                                bt.coupon_dec,
                                dt,
                                bt.maturity_date,
                                r=r_val,
                                recovery=self.recovery_rate,
                            )
                            if b_dec is not None:
                                b_sp = b_dec * 10000.0
                        elif r_val is not None and bt.ufro_abs_ratio is not None:
                            sp_p = dirty_upfront_to_par_spread(
                                +bt.ufro_abs_ratio,
                                bt.coupon_dec,
                                dt,
                                bt.maturity_date,
                                r=r_val,
                                recovery=self.recovery_rate,
                            )
                            sp_n = dirty_upfront_to_par_spread(
                                -bt.ufro_abs_ratio,
                                bt.coupon_dec,
                                dt,
                                bt.maturity_date,
                                r=r_val,
                                recovery=self.recovery_rate,
                            )
                            chosen_b: Optional[float] = None
                            if sp_p is not None and sp_n is None:
                                chosen_b = sp_p
                            elif sp_n is not None and sp_p is None:
                                chosen_b = sp_n
                            elif sp_p is not None and sp_n is not None:
                                ref_bps = anchor_bps if anchor_bps is not None else final_spread
                                chosen_b = (
                                    sp_p
                                    if abs(sp_p * 10000.0 - ref_bps) <= abs(sp_n * 10000.0 - ref_bps)
                                    else sp_n
                                )
                            if chosen_b is not None:
                                b_sp = chosen_b * 10000.0
                        if b_sp is not None and 5.0 <= b_sp <= 10000.0:
                            vals.append(b_sp)
                    return round(statistics.median(vals), 2) if vals else None

                spread_1y = _resolve_bucket_median(
                    [t for t in day_trades if 0.5 <= t.tenor_years < 1.75]
                )
                spread_3y = (
                    _resolve_bucket_median([t for t in day_trades if 2.25 <= t.tenor_years < 3.75])
                    if tenor_label == "5Y"
                    else None
                )
                spread_10y = _resolve_bucket_median(
                    [t for t in day_trades if 8.0 <= t.tenor_years <= 11.2]
                )
                slope_1s5s = round(final_spread - spread_1y, 2) if spread_1y is not None else None
                slope_5s10s = round(spread_10y - final_spread, 2) if spread_10y is not None else None

                observations.append(
                    CdsDailyObservation(
                        **audit, directions=directions,
                        confidence=("low" if tenor_label != "5Y" or (ufro_cnt and "FALLBACK" in r_src)
                                    else "medium" if ufro_cnt else "high"),
                        symbol=ent.symbol,
                        entity_name=ent.name,
                        category=ent.category,
                        trade_date=dt.isoformat(),
                        par_spread_bps=final_spread,
                        spread_min_bps=min_spread,
                        spread_max_bps=max_spread,
                        upfront_pct=med_upfront,
                        standard_coupon_bps=rep_coupon,
                        implied_pd_5y_pct=pd_5y,
                        tenor_label=tenor_label,
                        maturity_date=rep_mat.isoformat(),
                        tenor_years=rep_tenor,
                        spread_1y_bps=spread_1y,
                        spread_3y_bps=spread_3y,
                        spread_10y_bps=spread_10y,
                        slope_1s5s_bps=slope_1s5s,
                        slope_5s10s_bps=slope_5s10s,
                        trade_count=len(derived_spreads),
                        direct_spread_count=direct_cnt,
                        upfront_implied_count=ufro_cnt,
                        pricing_method=pricing_method,
                        risk_free_rate=r_val,
                        rate_source=r_src,
                        recovery_rate=self.recovery_rate,
                        red_code=ent.red_code,
                        data_source=active_trades[0].data_source,
                        status="valid",
                        warnings=warnings,
                        sample_trades=sample_prints,
                    )
                )

        return observations
