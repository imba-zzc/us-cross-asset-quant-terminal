from __future__ import annotations
import concurrent.futures
import csv
import datetime
import io
import json
import logging
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
import httpx

from .. import __version__
from ..models.liquidity import LiquidityRawPoint

logger = logging.getLogger(__name__)


# FRED public CSV endpoint (keyless, official Federal Reserve Bank of St. Louis)
FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={start_date}"

# Federal Reserve Bank of New York official public feeds
NYFED_RDE_CSV_URL = "https://www.newyorkfed.org/medialibrary/research/interactives/data/elasticity/elasticity-data.csv"
NYFED_SRF_JSON_URL = "https://markets.newyorkfed.org/api/rp/results/search.json?startDate={start_date}&endDate={end_date}"
NYFED_PD_JSON_URL = "https://markets.newyorkfed.org/api/pd/get/{keyid}.json"
NYFED_SOFR_DIST_JSON_URL = "https://markets.newyorkfed.org/api/rates/secured/sofr/search.json?startDate={start_date}&endDate={end_date}"

# Office of Financial Research (U.S. Department of the Treasury) official daily FSI CSV
OFR_FSI_CSV_URL = "https://www.financialresearch.gov/financial-stress-index/data/fsi.csv"

# Federal Reserve Board GSW Svensson Smoothed Treasury Yield Curve CSV (FEDS 2006-28)
FED_SVENSSON_CSV_URL = "https://www.federalreserve.gov/data/yield-curve-tables/feds200628.csv"

# Yahoo Finance ICE BofA MOVE Index (^MOVE) daily close series
YAHOO_MOVE_JSON_URL = "https://query1.finance.yahoo.com/v8/finance/chart/%5EMOVE?range=5y&interval=1d"


FRED_SERIES_MAP: Dict[str, str] = {
    "fred_sofr": "SOFR",
    "fred_iorb": "IORB",
    "fred_effr": "EFFR",
    "fred_hy_oas": "BAMLH0A0HYM2",
    "fred_ig_oas": "BAMLC0A0CM",
    "fred_dcpf3m": "DCPF3M",
    "fred_dtb3": "DTB3",
    "fred_wresbal": "WRESBAL",
    "fred_walcl": "WALCL",
    "fred_wtregen": "WTREGEN",
    "fred_rrpontsyd": "RRPONTSYD",
    "fred_rpontsyd": "RPONTSYD",
    "fred_nfci": "NFCI",
    "fred_anfci": "ANFCI",
    "fred_stlfsi4": "STLFSI4",
    "fred_vixcls": "VIXCLS",
    "fred_t10y2y": "T10Y2Y",
    "fred_dgs2": "DGS2",
    "fred_dgs5": "DGS5",
    "fred_dgs10": "DGS10",
    "fred_dgs20": "DGS20",
    "fred_dgs30": "DGS30",
    "fred_dfii10": "DFII10",
    "fred_t10yie": "T10YIE",
    "fred_dtwexbgs": "DTWEXBGS",
}

NYFED_PD_SERIES_MAP: Dict[str, str] = {
    "nyfed_pd_treasury_fails": "PDFTD-USTET",
    "nyfed_pd_treasury_volume": "PDGSWOEXTTOT",
    "nyfed_pd_treasury_positions": "PDPOSGST-TOT",
}


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.upper() in ("NA", "N/A", "ND", ".", "NULL", "NONE", "NAN"):
        return None
    try:
        num = float(s)
        if num != num:  # NaN check
            return None
        return num
    except (TypeError, ValueError):
        return None


def _normalize_date(raw: str) -> Optional[str]:
    s = (raw or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d", "%m-%d-%Y"):
        try:
            return datetime.datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


class MacroLiquidityProvider:
    """
    Encapsulates all external HTTP fetching, disk caching, and raw payload parsing for
    US Macro Market Liquidity real-data sources:
      - FRED (St. Louis Fed public CSVs)
      - Federal Reserve Bank of New York (Official RDE CSV, SRF Repo API, Primary Dealer API)
      - Federal Reserve Board (GSW Svensson Yield Curve CSV `feds200628.csv`)
      - Office of Financial Research (U.S. Treasury OFR FSI CSV)
      - ICE BofA MOVE Index via Yahoo Finance (`^MOVE`)

    Strict zero-fabrication policy: failed or missing upstream feeds produce warnings and
    empty point lists; synthetic values are NEVER generated.
    """

    DEFAULT_HEADERS = {
        "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) MacroLiquidityTerminal/{__version__}",
        "Accept": "*/*",
    }

    def __init__(
        self,
        cache_dir: Optional[Path] = None,
        cache_ttl_hours: int = 6,
        timeout_seconds: int = 25,
    ) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_ttl_seconds = max(0, int(cache_ttl_hours) * 3600)
        self.timeout_seconds = max(5, int(timeout_seconds))

    # ------------------------------------------------------------------
    # Disk Cache Helpers
    # ------------------------------------------------------------------
    def _read_cache(self, cache_name: str, force_refresh: bool = False) -> Optional[str]:
        if force_refresh or not self.cache_dir:
            return None
        path = self.cache_dir / cache_name
        if not path.exists():
            return None
        try:
            age = time.time() - path.stat().st_mtime
            if age <= self.cache_ttl_seconds:
                return path.read_text(encoding="utf-8", errors="replace")
        except (OSError, UnicodeError) as e:
            logger.debug("read_cache_failed: %s", type(e).__name__)
            return None
        return None

    def _read_stale_cache(self, cache_name: str) -> Optional[str]:
        if not self.cache_dir:
            return None
        path = self.cache_dir / cache_name
        if path.exists():
            try:
                return path.read_text(encoding="utf-8", errors="replace")
            except (OSError, UnicodeError) as e:
                logger.debug("read_stale_cache_failed: %s", type(e).__name__)
                return None
        return None

    def _write_cache(self, cache_name: str, text: str) -> None:
        if not self.cache_dir or not text:
            return
        try:
            (self.cache_dir / cache_name).write_text(text, encoding="utf-8")
        except (OSError, UnicodeError) as e:
            logger.debug("Failed writing liquidity cache %s: %s", cache_name, type(e).__name__)

    def _fetch_text(
        self,
        client: httpx.Client,
        url: str,
        cache_name: str,
        force_refresh: bool = False,
        validator: Optional[Callable[[str], bool]] = None,
    ) -> Tuple[Optional[str], Optional[str]]:
        cached = self._read_cache(cache_name, force_refresh=force_refresh)
        if cached is not None and (validator is None or validator(cached)):
            return cached, None

        last_err: Optional[str] = None
        for attempt in range(2):
            try:
                resp = client.get(url, timeout=self.timeout_seconds, follow_redirects=True)
                if resp.status_code == 200:
                    text = resp.text
                    if validator is None or validator(text):
                        self._write_cache(cache_name, text)
                        return text, None
                    last_err = "unexpected_payload"
                else:
                    last_err = f"HTTP {resp.status_code}"
            except (httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError) as e:
                logger.debug("fetch_text_failed: %s", type(e).__name__)
                last_err = type(e).__name__
            if attempt == 0:
                time.sleep(0.6)

        stale = self._read_stale_cache(cache_name)
        if stale is not None and (validator is None or validator(stale)):
            logger.warning("Using stale disk cache %s after fetch failure: %s", cache_name, last_err)
            return stale, f"Fallback to cached {cache_name} ({last_err})"

        return None, last_err

    # ------------------------------------------------------------------
    # Pure Offline Parsers (Unit-Testable Without Network)
    # ------------------------------------------------------------------
    @staticmethod
    def parse_fred_csv(
        csv_text: str,
        internal_series_id: str,
        fred_code: str,
        start_date: Optional[str] = None,
    ) -> List[LiquidityRawPoint]:
        points: List[LiquidityRawPoint] = []
        if not csv_text:
            return points
        reader = csv.reader(io.StringIO(csv_text.strip()))
        rows = list(reader)
        if len(rows) < 2:
            return points
        for row in rows[1:]:
            if len(row) < 2:
                continue
            obs_date = _normalize_date(row[0])
            val = _safe_float(row[1])
            if not obs_date or val is None:
                continue
            if start_date and obs_date < start_date:
                continue
            points.append(
                LiquidityRawPoint(
                    series_id=internal_series_id,
                    obs_date=obs_date,
                    value=val,
                    source=f"FRED:{fred_code}",
                )
            )
        return points

    @staticmethod
    def parse_nyfed_rde_csv(
        csv_text: str,
        start_date: Optional[str] = None,
    ) -> List[LiquidityRawPoint]:
        """
        Parses NY Fed official Reserve Demand Elasticity CSV:
        Date, Elasticity - 50th percentile (main), 2.5th, 97.5th, 16th, 84th
        """
        points: List[LiquidityRawPoint] = []
        if not csv_text:
            return points
        reader = csv.reader(io.StringIO(csv_text.strip()))
        rows = list(reader)
        if len(rows) < 2:
            return points
        header = [c.strip().lower() for c in rows[0]]

        def _find_col(tokens: Tuple[str, ...]) -> Optional[int]:
            for idx, col in enumerate(header):
                if all(t in col for t in tokens):
                    return idx
            return None

        date_idx = _find_col(("date",))
        main_idx = _find_col(("50th",)) or 1
        p025_idx = _find_col(("2.5th",))
        p975_idx = _find_col(("97.5th",))
        p16_idx = _find_col(("16th",))
        p84_idx = _find_col(("84th",))
        if date_idx is None:
            return points

        for row in rows[1:]:
            if len(row) <= main_idx:
                continue
            obs_date = _normalize_date(row[date_idx])
            val = _safe_float(row[main_idx])
            if not obs_date or val is None:
                continue
            if start_date and obs_date < start_date:
                continue
            meta: Dict[str, Any] = {}
            if p025_idx is not None and len(row) > p025_idx:
                v = _safe_float(row[p025_idx])
                if v is not None:
                    meta["p025"] = round(v, 6)
            if p975_idx is not None and len(row) > p975_idx:
                v = _safe_float(row[p975_idx])
                if v is not None:
                    meta["p975"] = round(v, 6)
            if p16_idx is not None and len(row) > p16_idx:
                v = _safe_float(row[p16_idx])
                if v is not None:
                    meta["p16"] = round(v, 6)
            if p84_idx is not None and len(row) > p84_idx:
                v = _safe_float(row[p84_idx])
                if v is not None:
                    meta["p84"] = round(v, 6)
            points.append(
                LiquidityRawPoint(
                    series_id="nyfed_rde",
                    obs_date=obs_date,
                    value=round(val, 6),
                    meta=meta,
                    source="NYFED:RDE",
                )
            )
        return points

    @staticmethod
    def parse_nyfed_srf_json(
        json_text: str,
        start_date: Optional[str] = None,
    ) -> List[LiquidityRawPoint]:
        """
        Parses NY Fed Markets API Repo operations (`repo.operations`).
        Sums daily `totalAmtAccepted` across all AM/PM Standing Repo operations on each
        `operationDate` and converts dollars -> billions USD ($B).
        """
        points: List[LiquidityRawPoint] = []
        if not json_text:
            return points
        try:
            payload = json.loads(json_text)
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            logger.debug("parse_nyfed_srf_json_failed: %s", type(e).__name__)
            return points

        ops = payload.get("repo", {}).get("operations", [])
        if not isinstance(ops, list):
            return points

        by_date: Dict[str, Dict[str, Any]] = {}
        for op in ops:
            if not isinstance(op, dict):
                continue
            op_type = str(op.get("operationType", "")).strip().lower()
            if op_type and "reverse" in op_type:
                continue
            obs_date = _normalize_date(str(op.get("operationDate", "")))
            if not obs_date:
                continue
            if start_date and obs_date < start_date:
                continue

            accepted = _safe_float(op.get("totalAmtAccepted"))
            submitted = _safe_float(op.get("totalAmtSubmitted"))
            if accepted is None:
                continue

            agg = by_date.setdefault(
                obs_date,
                {
                    "accepted_usd": 0.0,
                    "submitted_usd": 0.0,
                    "operation_count": 0,
                    "award_rates": [],
                },
            )
            agg["accepted_usd"] += accepted
            if submitted is not None:
                agg["submitted_usd"] += submitted
            agg["operation_count"] += 1

            for detail in op.get("details", []) or []:
                if isinstance(detail, dict):
                    ar = _safe_float(detail.get("awardRate") or detail.get("minimumBidRate"))
                    if ar is not None:
                        agg["award_rates"].append(ar)

        for obs_date in sorted(by_date.keys()):
            agg = by_date[obs_date]
            accepted_bn = agg["accepted_usd"] / 1e9
            submitted_bn = agg["submitted_usd"] / 1e9
            meta: Dict[str, Any] = {
                "submitted_bn": round(submitted_bn, 4),
                "operation_count": agg["operation_count"],
            }
            if agg["award_rates"]:
                meta["award_rate_pct"] = round(max(agg["award_rates"]), 3)
            points.append(
                LiquidityRawPoint(
                    series_id="nyfed_srf",
                    obs_date=obs_date,
                    value=round(accepted_bn, 6),
                    meta=meta,
                    source="NYFED:SRF_API",
                )
            )
        return points

    @staticmethod
    def parse_nyfed_pd_json(
        json_text: str,
        internal_series_id: str,
        keyid: str,
        start_date: Optional[str] = None,
        scale_millions_to_billions: bool = True,
    ) -> List[LiquidityRawPoint]:
        """
        Parses NY Fed Primary Dealer Statistics API (`pd.timeseries`).
        Values are officially reported in Millions of Dollars -> optionally scaled to Billions ($B).
        """
        points: List[LiquidityRawPoint] = []
        if not json_text:
            return points
        try:
            payload = json.loads(json_text)
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            logger.debug("parse_nyfed_pd_json_failed: %s", type(e).__name__)
            return points

        rows = payload.get("pd", {}).get("timeseries", [])
        if not isinstance(rows, list):
            return points

        divisor = 1000.0 if scale_millions_to_billions else 1.0
        for row in rows:
            if not isinstance(row, dict):
                continue
            obs_date = _normalize_date(str(row.get("asofdate", "")))
            val = _safe_float(row.get("value"))
            if not obs_date or val is None:
                continue
            if start_date and obs_date < start_date:
                continue
            points.append(
                LiquidityRawPoint(
                    series_id=internal_series_id,
                    obs_date=obs_date,
                    value=round(val / divisor, 4),
                    source=f"NYFED:PD:{keyid}",
                )
            )
        points.sort(key=lambda p: p.obs_date)
        return points

    @staticmethod
    def parse_ofr_fsi_csv(
        csv_text: str,
        start_date: Optional[str] = None,
    ) -> List[LiquidityRawPoint]:
        """
        Parses U.S. Treasury Office of Financial Research official `fsi.csv`:
        Date,OFR FSI,Credit,Equity valuation,Safe assets,Funding,Volatility,United States,Other advanced economies,Emerging markets
        """
        points: List[LiquidityRawPoint] = []
        if not csv_text:
            return points
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        for row in reader:
            obs_date = _normalize_date(row.get("Date", ""))
            fsi_val = _safe_float(row.get("OFR FSI"))
            if not obs_date or fsi_val is None:
                continue
            if start_date and obs_date < start_date:
                continue

            meta_fields = {
                "credit": _safe_float(row.get("Credit")),
                "equity_valuation": _safe_float(row.get("Equity valuation")),
                "safe_assets": _safe_float(row.get("Safe assets")),
                "funding": _safe_float(row.get("Funding")),
                "volatility": _safe_float(row.get("Volatility")),
                "united_states": _safe_float(row.get("United States")),
                "other_advanced": _safe_float(row.get("Other advanced economies")),
                "emerging_markets": _safe_float(row.get("Emerging markets")),
            }
            meta = {k: round(v, 4) for k, v in meta_fields.items() if v is not None}
            points.append(
                LiquidityRawPoint(
                    series_id="ofr_fsi",
                    obs_date=obs_date,
                    value=round(fsi_val, 4),
                    meta=meta,
                    source="OFR:FSI",
                )
            )
        return points

    @staticmethod
    def parse_fed_svensson_csv(
        csv_text: str,
        start_date: Optional[str] = None,
    ) -> List[LiquidityRawPoint]:
        """
        Parses Federal Reserve Board FEDS 2006-28 (`feds200628.csv`) Svensson smoothed
        par yields (SVENPY02, SVENPY05, SVENPY10, SVENPY20, SVENPY30) for Treasury
        yield-curve fitting noise computation.
        """
        points: List[LiquidityRawPoint] = []
        if not csv_text:
            return points
        lines = csv_text.splitlines()
        hdr_idx = None
        for idx, line in enumerate(lines[:30]):
            if line.startswith("Date,"):
                hdr_idx = idx
                break
        if hdr_idx is None:
            return points

        header = [c.strip() for c in lines[hdr_idx].split(",")]
        col_indices: Dict[str, int] = {}
        for tenor in ("02", "05", "10", "20", "30"):
            col_name = f"SVENPY{tenor}"
            if col_name in header:
                col_indices[tenor] = header.index(col_name)
        if not col_indices:
            return points

        for line in lines[hdr_idx + 1 :]:
            if not line:
                continue
            parts = line.split(",")
            if not parts:
                continue
            obs_date = parts[0].strip()
            if len(obs_date) != 10:
                obs_date = _normalize_date(obs_date) or ""
                if not obs_date:
                    continue
            if start_date and obs_date < start_date:
                continue

            tenors: Dict[str, float] = {}
            for tenor, idx in col_indices.items():
                if idx < len(parts):
                    v = _safe_float(parts[idx])
                    if v is not None:
                        tenors[tenor] = round(v, 5)

            if len(tenors) < 4:
                continue
            anchor = tenors.get("10") or next(iter(tenors.values()))
            points.append(
                LiquidityRawPoint(
                    series_id="fed_svenpy",
                    obs_date=obs_date,
                    value=anchor,
                    meta=tenors,
                    source="FED_BOARD:FEDS200628",
                )
            )
        return points

    @staticmethod
    def parse_yahoo_move_json(
        json_text: str,
        start_date: Optional[str] = None,
    ) -> List[LiquidityRawPoint]:
        """Parses Yahoo Finance chart API payload for ICE BofA MOVE Index (`^MOVE`)."""
        points: List[LiquidityRawPoint] = []
        if not json_text:
            return points
        try:
            payload = json.loads(json_text)
            results = payload.get("chart", {}).get("result", [])
            if not results:
                return points
            res = results[0]
            timestamps = res.get("timestamp") or []
            quotes = (res.get("indicators", {}).get("quote") or [{}])[0]
            closes = quotes.get("close") or []
            highs = quotes.get("high") or []
            lows = quotes.get("low") or []
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            logger.debug("parse_yahoo_move_json_failed: %s", type(e).__name__)
            return points

        by_date: Dict[str, LiquidityRawPoint] = {}
        for idx, ts in enumerate(timestamps):
            if idx >= len(closes):
                break
            close_val = _safe_float(closes[idx])
            if close_val is None or close_val <= 0:
                continue
            try:
                obs_date = datetime.datetime.fromtimestamp(int(ts), tz=datetime.timezone.utc).strftime("%Y-%m-%d")
            except (ValueError, TypeError, OSError, OverflowError) as e:
                logger.debug("parse_yahoo_move_json_failed: %s", type(e).__name__)
                continue
            if start_date and obs_date < start_date:
                continue
            meta: Dict[str, Any] = {}
            if idx < len(highs):
                hv = _safe_float(highs[idx])
                if hv is not None:
                    meta["high"] = round(hv, 2)
            if idx < len(lows):
                lv = _safe_float(lows[idx])
                if lv is not None:
                    meta["low"] = round(lv, 2)
            by_date[obs_date] = LiquidityRawPoint(
                series_id="yahoo_move",
                obs_date=obs_date,
                value=round(close_val, 3),
                meta=meta,
                source="YAHOO:^MOVE",
            )
        return [by_date[d] for d in sorted(by_date.keys())]

    @staticmethod
    def parse_nyfed_sofr_dist_json(
        json_text: str,
        start_date: Optional[str] = None,
    ) -> List[LiquidityRawPoint]:
        """
        Parses NY Fed Markets API SOFR reference rate search JSON and extracts daily
        SOFR tail dispersion = (99th percentile - 1st percentile) in bps, preserving
        1st/25th/75th/99th percentiles and volume ($B) in metadata for full auditability.
        """
        try:
            payload = json.loads(json_text)
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            logger.debug("parse_nyfed_sofr_dist_json_failed: %s", type(e).__name__)
            return []
        rates = payload.get("refRates") if isinstance(payload, dict) else None
        if not isinstance(rates, list):
            return []

        by_date: Dict[str, LiquidityRawPoint] = {}
        for row in rates:
            if not isinstance(row, dict):
                continue
            obs_date = _normalize_date(str(row.get("effectiveDate") or ""))
            if not obs_date or (start_date and obs_date < start_date):
                continue
            p1 = _safe_float(row.get("percentPercentile1"))
            p99 = _safe_float(row.get("percentPercentile99"))
            if p1 is None or p99 is None:
                continue
            dispersion_bps = round((p99 - p1) * 100.0, 2)
            meta: Dict[str, Any] = {
                "p1_pct": round(p1, 3),
                "p99_pct": round(p99, 3),
            }
            p25 = _safe_float(row.get("percentPercentile25"))
            p75 = _safe_float(row.get("percentPercentile75"))
            rate_val = _safe_float(row.get("percentRate"))
            vol_b = _safe_float(row.get("volumeInBillions"))
            if p25 is not None:
                meta["p25_pct"] = round(p25, 3)
            if p75 is not None:
                meta["p75_pct"] = round(p75, 3)
            if rate_val is not None:
                meta["rate_pct"] = round(rate_val, 3)
            if vol_b is not None:
                meta["volume_b"] = round(vol_b, 1)
            by_date[obs_date] = LiquidityRawPoint(
                series_id="nyfed_sofr_dist",
                obs_date=obs_date,
                value=dispersion_bps,
                meta=meta,
                source="NYFED:SOFR_DIST",
            )
        return [by_date[d] for d in sorted(by_date.keys())]

    # ------------------------------------------------------------------
    # End-to-End Live Fetch Orchestrator
    # ------------------------------------------------------------------
    def fetch_all_raw_series(
        self,
        lookback_days: int = 1825,
        force_refresh: bool = False,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> Tuple[List[LiquidityRawPoint], Dict[str, str]]:
        """
        Fetches all configured authoritative macro liquidity sources politely in parallel.
        Returns `(all_points, source_warnings)` where `source_warnings` maps failed source keys
        to diagnostic error strings.
        """
        today = datetime.date.today()
        # Keep sufficient extra history (at least 400 days) for 1Y percentile & 3M change calculations
        effective_days = max(int(lookback_days), 450)
        start_date = (today - datetime.timedelta(days=effective_days)).strftime("%Y-%m-%d")

        all_points: List[LiquidityRawPoint] = []
        warnings: Dict[str, str] = {}

        # Define discrete source fetch tasks
        tasks: List[Tuple[str, Callable[[httpx.Client], Tuple[List[LiquidityRawPoint], Optional[str]]]]] = []

        # 1. FRED series tasks
        for internal_id, fred_code in FRED_SERIES_MAP.items():
            def _make_fred_task(iid: str, fcode: str):
                def _run(client: httpx.Client):
                    url = FRED_CSV_URL.format(series_id=fcode, start_date=start_date)
                    text, err = self._fetch_text(
                        client,
                        url,
                        cache_name=f"fred_{fcode}.csv",
                        force_refresh=force_refresh,
                        validator=lambda t: "," in t and "\n" in t and ("observation_date" in t[:64].lower() or "date" in t[:32].lower()),
                    )
                    if not text:
                        return [], err or f"Empty FRED CSV for {fcode}"
                    pts = self.parse_fred_csv(text, iid, fcode, start_date=start_date)
                    return pts, err
                return _run
            tasks.append((f"FRED {fred_code}", _make_fred_task(internal_id, fred_code)))

        # 2. NY Fed RDE CSV
        def _fetch_rde(client: httpx.Client):
            text, err = self._fetch_text(
                client,
                NYFED_RDE_CSV_URL,
                cache_name="nyfed_rde.csv",
                force_refresh=force_refresh,
                validator=lambda t: "elasticity" in t[:200].lower(),
            )
            if not text:
                return [], err or "Empty NY Fed RDE CSV"
            return self.parse_nyfed_rde_csv(text, start_date=start_date), err
        tasks.append(("NY Fed RDE", _fetch_rde))

        # 3. NY Fed SRF Repo API (date-range search; Reverse Repo filtered in parser)
        def _fetch_srf(client: httpx.Client):
            url = NYFED_SRF_JSON_URL.format(start_date=start_date, end_date=today.strftime("%Y-%m-%d"))
            text, err = self._fetch_text(
                client,
                url,
                cache_name="nyfed_srf.json",
                force_refresh=force_refresh,
                validator=lambda t: '"operations"' in t,
            )
            if not text:
                return [], err or "Empty NY Fed SRF JSON"
            return self.parse_nyfed_srf_json(text, start_date=start_date), err
        tasks.append(("NY Fed SRF", _fetch_srf))

        # 4. NY Fed Primary Dealer Treasury microstructure series
        for internal_id, keyid in NYFED_PD_SERIES_MAP.items():
            def _make_pd_task(iid: str, kid: str):
                def _run(client: httpx.Client):
                    url = NYFED_PD_JSON_URL.format(keyid=kid)
                    text, err = self._fetch_text(
                        client,
                        url,
                        cache_name=f"nyfed_pd_{kid}.json",
                        force_refresh=force_refresh,
                        validator=lambda t: '"timeseries"' in t,
                    )
                    if not text:
                        return [], err or f"Empty NY Fed PD JSON for {kid}"
                    return self.parse_nyfed_pd_json(text, iid, kid, start_date=start_date), err
                return _run
            tasks.append((f"NY Fed PD {keyid}", _make_pd_task(internal_id, keyid)))

        # 5. U.S. Treasury OFR FSI CSV
        def _fetch_ofr(client: httpx.Client):
            text, err = self._fetch_text(
                client,
                OFR_FSI_CSV_URL,
                cache_name="ofr_fsi.csv",
                force_refresh=force_refresh,
                validator=lambda t: "ofr fsi" in t[:200].lower(),
            )
            if not text:
                return [], err or "Empty OFR FSI CSV"
            return self.parse_ofr_fsi_csv(text, start_date=start_date), err
        tasks.append(("OFR FSI", _fetch_ofr))

        # 6. Federal Reserve Board Svensson Curve CSV (for Treasury curve-fitting noise)
        def _fetch_svensson(client: httpx.Client):
            text, err = self._fetch_text(
                client,
                FED_SVENSSON_CSV_URL,
                cache_name="fed_feds200628.csv",
                force_refresh=force_refresh,
                validator=lambda t: "SVENPY10" in t[:2000],
            )
            if not text:
                return [], err or "Empty Fed Svensson CSV"
            return self.parse_fed_svensson_csv(text, start_date=start_date), err
        tasks.append(("Fed Svensson Curve", _fetch_svensson))

        # 7. ICE BofA MOVE Index via Yahoo Finance
        def _fetch_move(client: httpx.Client):
            text, err = self._fetch_text(
                client,
                YAHOO_MOVE_JSON_URL,
                cache_name="yahoo_move.json",
                force_refresh=force_refresh,
                validator=lambda t: '"timestamp"' in t and '"chart"' in t,
            )
            if not text:
                return [], err or "Empty Yahoo ^MOVE JSON"
            return self.parse_yahoo_move_json(text, start_date=start_date), err
        tasks.append(("ICE BofA ^MOVE", _fetch_move))

        # 8. NY Fed SOFR Distribution Percentiles (99th - 1st Tail Dispersion)
        def _fetch_sofr_dist(client: httpx.Client):
            url = NYFED_SOFR_DIST_JSON_URL.format(start_date=start_date, end_date=today.strftime("%Y-%m-%d"))
            text, err = self._fetch_text(
                client,
                url,
                cache_name="nyfed_sofr_dist.json",
                force_refresh=force_refresh,
                validator=lambda t: '"refRates"' in t,
            )
            if not text:
                return [], err or "Empty NY Fed SOFR Distribution JSON"
            return self.parse_nyfed_sofr_dist_json(text, start_date=start_date), err
        tasks.append(("NY Fed SOFR Tail Dispersion", _fetch_sofr_dist))

        total = len(tasks)
        completed = 0

        # Polite concurrency (max 4 workers so FRED never throttles concurrent requests)
        with httpx.Client(headers=self.DEFAULT_HEADERS, timeout=self.timeout_seconds) as client:
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
                future_map = {executor.submit(fn, client): label for label, fn in tasks}
                for fut in concurrent.futures.as_completed(future_map):
                    label = future_map[fut]
                    completed += 1
                    try:
                        pts, err = fut.result()
                        if pts:
                            all_points.extend(pts)
                        if err:
                            warnings[label] = err
                    except Exception as e:
                        logger.warning("Liquidity fetch task '%s' crashed: %s", label, type(e).__name__)
                        warnings[label] = "liquidity_fetch_failed"
                    if progress_cb:
                        progress_cb(completed, total, f"Synced {label} ({completed}/{total})")

        return all_points, warnings
