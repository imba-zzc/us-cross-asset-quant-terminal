from __future__ import annotations
import concurrent.futures
import csv
import datetime
import io
import json
import logging
import re
import threading
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
import httpx

from .. import __version__
from ..models.valuation import (
    CompanyFundamentals,
    FundamentalObservation,
    IndexConstituentHolding,
    PricePoint,
    ShareObservation,
    StockPriceHistory,
)

logger = logging.getLogger(__name__)


# Official Public Endpoints (Zero API Key Required)
SEC_COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_COMPANY_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

SSGA_SPY_XLSX_URL = (
    "https://www.ssga.com/us/en/intermediary/etfs/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx"
)
SSGA_DIA_XLSX_URL = (
    "https://www.ssga.com/us/en/intermediary/etfs/library-content/products/fund-data/etfs/us/holdings-daily-us-en-dia.xlsx"
)
BLACKROCK_XQQ_CSV_URL = (
    "https://www.blackrock.com/ca/investors/en/products/239698/ishares-nasdaq-100-index-etf-cadhedged-fund/"
    "1464253357814.ajax?fileType=csv&fileName=XQQ_holdings&dataType=fund"
)

YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range={range_str}&interval={interval}&events=splits"

INDEX_BENCHMARK_TICKERS: Dict[str, str] = {
    "NDX": "^NDX",
    "SPX": "^GSPC",
    "DJI": "^DJI",
}

FX_YAHOO_SYMBOLS: Dict[str, str] = {
    "EUR": "EURUSD=X",
    "GBP": "GBPUSD=X",
    "CAD": "CADUSD=X",
    "CNY": "CNYUSD=X",
}

VALID_SEC_FORMS = {"10-K", "10-Q", "10-K/A", "10-Q/A", "20-F", "20-F/A", "40-F", "40-F/A", "6-K"}

# Priority-ordered XBRL concept tags per accounting metric.
# Note: `Revenues` MUST precede `RevenueFromContractWithCustomerExcludingAssessedTax` so
# conglomerates/insurers/tech firms with both contract & non-contract revenue report TOTAL revenue.
REVENUE_TAGS: List[Tuple[str, str]] = [
    ("us-gaap", "Revenues"),
    ("us-gaap", "RevenuesNetOfInterestExpense"),
    ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"),
    ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"),
    ("us-gaap", "SalesRevenueNet"),
    ("us-gaap", "SalesRevenueGoodsNet"),
    ("us-gaap", "SalesRevenueServicesNet"),
    ("us-gaap", "RegulatedAndUnregulatedOperatingRevenue"),
    ("us-gaap", "ElectricUtilityRevenue"),
    ("us-gaap", "RealEstateRevenueNet"),
    ("us-gaap", "OilAndGasRevenue"),
    ("us-gaap", "HealthCareOrganizationRevenue"),
    ("ifrs-full", "Revenue"),
]

NET_INCOME_TAGS: List[Tuple[str, str]] = [
    ("us-gaap", "NetIncomeLoss"),
    ("us-gaap", "NetIncomeLossAvailableToCommonStockholdersBasic"),
    ("us-gaap", "ProfitLoss"),
    ("ifrs-full", "ProfitLossAttributableToOwnersOfParent"),
    ("ifrs-full", "ProfitLoss"),
]

BOOK_EQUITY_TAGS: List[Tuple[str, str]] = [
    ("us-gaap", "StockholdersEquity"),
    ("us-gaap", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"),
    ("us-gaap", "CommonStockholdersEquity"),
    ("us-gaap", "PartnersCapital"),
    ("ifrs-full", "EquityAttributableToOwnersOfParent"),
    ("ifrs-full", "Equity"),
]

OCF_TAGS: List[Tuple[str, str]] = [
    ("us-gaap", "NetCashProvidedByUsedInOperatingActivities"),
    ("us-gaap", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"),
    ("ifrs-full", "CashFlowsFromUsedInOperatingActivities"),
]

CAPEX_TAGS: List[Tuple[str, str]] = [
    ("us-gaap", "PaymentsToAcquirePropertyPlantAndEquipment"),
    ("us-gaap", "PaymentsToAcquireProductiveAssets"),
    ("us-gaap", "PaymentsToAcquirePropertyPlantAndEquipmentAndIntangibleAssets"),
    ("us-gaap", "PaymentsForCapitalImprovements"),
    ("us-gaap", "PaymentsToAcquireRealEstate"),
    ("us-gaap", "PaymentsToAcquireOilAndGasPropertyAndEquipment"),
    ("ifrs-full", "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"),
]

SHARES_TAGS: List[Tuple[str, str]] = [
    ("dei", "EntityCommonStockSharesOutstanding"),
    ("us-gaap", "CommonStockSharesOutstanding"),
    ("us-gaap", "WeightedAverageNumberOfDilutedSharesOutstanding"),
    ("us-gaap", "WeightedAverageNumberOfSharesOutstandingBasic"),
    ("ifrs-full", "WeightedAverageShares"),
]

# XBRL tags exclusively filed by depository banks, broker-dealers, and insurers whose
# GAAP Operating Cash Flow is distorted by trading inventory, client deposits, and underwriting float.
# Explicitly excludes `InterestIncomeExpenseNet`, generic `Deposits`, and vendor financing
# `LoansAndLeasesReceivableNetReportedAmount` which appear in non-financial tech/industrial filings.
FINANCIAL_INSTITUTION_XBRL_TAGS = (
    "RevenuesNetOfInterestExpense",
    "InterestIncomeExpenseAfterProvisionForLoanLoss",
    "NoninterestIncome",
    "DepositsDomestic",
    "FederalFundsSoldAndSecuritiesPurchasedUnderAgreementsToResell",
    "PremiumsEarnedNet",
    "PolicyholderBenefitsAndClaimsIncurredNet",
    "LiabilityForClaimsAndClaimsAdjustmentExpense",
)

SUPPORTED_CURRENCIES = ("USD", "EUR", "GBP", "CAD", "CNY")


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip().replace(",", "").replace("%", "")
    if not s or s.upper() in ("NA", "N/A", "-", "--", "NULL", "NONE", "NAN"):
        return None
    try:
        num = float(s)
        if num != num:  # NaN
            return None
        return num
    except (TypeError, ValueError):
        return None


def _normalize_ticker(raw: str) -> str:
    t = (raw or "").strip().upper()
    if t in ("BRK.B", "BRKB", "BRK/B"):
        return "BRK-B"
    if t in ("BF.B", "BFB", "BF/B"):
        return "BF-B"
    return t


def _parse_date_flexible(raw: str) -> Optional[str]:
    s = (raw or "").strip().strip('"')
    if not s:
        return None
    s = re.sub(r"^As of\s+", "", s, flags=re.IGNORECASE).strip()
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%b %d, %Y", "%B %d, %Y", "%m/%d/%Y"):
        try:
            return datetime.datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _xlsx_col_index(cell_ref: str) -> int:
    col_letters = "".join(ch for ch in cell_ref if ch.isalpha()).upper()
    idx = 0
    for ch in col_letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def _parse_xlsx_rows(content: bytes) -> List[List[str]]:
    """Pure stdlib XLSX parser (zero openpyxl dependency)."""
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        shared: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            for si in root.findall("s:si", ns):
                shared.append("".join(t.text or "" for t in si.findall(".//s:t", ns)))

        sheet_name = "xl/worksheets/sheet1.xml"
        if sheet_name not in zf.namelist():
            sheet_candidates = [n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")]
            if not sheet_candidates:
                return []
            sheet_name = sorted(sheet_candidates)[0]

        root = ET.fromstring(zf.read(sheet_name))
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        rows: List[List[str]] = []
        for row in root.findall(".//s:sheetData/s:row", ns):
            cells = row.findall("s:c", ns)
            if not cells:
                continue
            row_dict: Dict[int, str] = {}
            max_col = 0
            for idx_fallback, c in enumerate(cells):
                ref = c.attrib.get("r", "")
                col_idx = _xlsx_col_index(ref) if ref else idx_fallback
                max_col = max(max_col, col_idx)
                t = c.attrib.get("t")
                v_el = c.find("s:v", ns)
                if v_el is None:
                    is_el = c.find("s:is/s:t", ns)
                    val = is_el.text if is_el is not None and is_el.text is not None else ""
                elif t == "s":
                    s_idx = int(v_el.text or 0)
                    val = shared[s_idx] if 0 <= s_idx < len(shared) else ""
                else:
                    val = v_el.text or ""
                row_dict[col_idx] = val
            rows.append([row_dict.get(i, "") for i in range(max_col + 1)])
        return rows


class _TokenRateLimiter:
    """Thread-safe minimum-interval rate limiter for SEC EDGAR fair access compliance."""

    def __init__(self, requests_per_second: float) -> None:
        self._min_interval = 1.0 / max(1.0, float(requests_per_second))
        self._lock = threading.Lock()
        self._next_allowed = 0.0

    def acquire(self) -> None:
        with self._lock:
            now = time.monotonic()
            if now < self._next_allowed:
                sleep_s = self._next_allowed - now
                self._next_allowed += self._min_interval
            else:
                sleep_s = 0.0
                self._next_allowed = now + self._min_interval
        if sleep_s > 0:
            time.sleep(sleep_s)


class IndexValuationProvider:
    """
    Fetches and parses 100% real, authoritative data for Nasdaq 100 (NDX), S&P 500 (SPX),
    and Dow Jones 30 (DJI) valuation trend analysis:
      - Constituents & Official Weights: State Street SPDR (SPY, DIA) & BlackRock iShares (XQQ)
      - Financial Statements: U.S. SEC EDGAR XBRL CompanyFacts API (10-K / 10-Q / 20-F / 40-F)
      - Historical Weekly Prices, Index Benchmarks, Stock Splits & FX Rates: Yahoo Finance Chart API

    Strict zero-fabrication policy: missing upstream feeds produce diagnostic warnings and N/A.
    """

    def __init__(
        self,
        cache_dir: Optional[Path] = None,
        sec_cache_ttl_hours: int = 168,
        price_cache_ttl_hours: int = 12,
        holdings_cache_ttl_hours: int = 24,
        timeout_seconds: int = 25,
        sec_user_agent: str = f"USQuantTerminal/{__version__} (research@example.com)",
        sec_requests_per_second: float = 8.0,
        max_workers: int = 8,
    ) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else None
        if self.cache_dir:
            (self.cache_dir / "sec").mkdir(parents=True, exist_ok=True)
            (self.cache_dir / "prices").mkdir(parents=True, exist_ok=True)
            (self.cache_dir / "holdings").mkdir(parents=True, exist_ok=True)

        self.sec_ttl_s = max(0, int(sec_cache_ttl_hours) * 3600)
        self.price_ttl_s = max(0, int(price_cache_ttl_hours) * 3600)
        self.holdings_ttl_s = max(0, int(holdings_cache_ttl_hours) * 3600)
        self.timeout_seconds = max(5, int(timeout_seconds))
        self.max_workers = max(1, min(int(max_workers), 12))
        self.sec_headers = {
            "User-Agent": sec_user_agent,
            "Accept-Encoding": "gzip",
            "Accept": "application/json",
        }
        self.web_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            "Accept": "*/*",
        }
        self._sec_limiter = _TokenRateLimiter(sec_requests_per_second)

    # ------------------------------------------------------------------
    # Pure Offline Parsers (Unit-Testable Without Network)
    # ------------------------------------------------------------------
    @staticmethod
    def parse_ssga_xlsx_holdings(
        content: bytes,
        index_id: str,
        holdings_source: str = "SSGA_SPDR",
    ) -> Tuple[List[Dict[str, Any]], Optional[str]]:
        """Parses State Street SPDR daily XLSX holdings (SPY / DIA)."""
        rows = _parse_xlsx_rows(content)
        as_of: Optional[str] = None
        hdr_idx: Optional[int] = None
        for idx, row in enumerate(rows[:25]):
            joined = " ".join(c.strip() for c in row if c and c.strip())
            if "as of" in joined.lower() and not as_of:
                m = re.search(r"as of\s+([A-Za-z0-9\-,\s]+)", joined, flags=re.IGNORECASE)
                if m:
                    as_of = _parse_date_flexible(m.group(1).strip())
            if row and row[0].strip().lower() == "name" and any(c.strip().lower() == "ticker" for c in row):
                hdr_idx = idx
                break

        if hdr_idx is None:
            return [], as_of

        header = [c.strip().lower() for c in rows[hdr_idx]]
        col_name = header.index("name")
        col_ticker = header.index("ticker")
        col_weight = next((i for i, h in enumerate(header) if "weight" in h), None)
        col_sector = next((i for i, h in enumerate(header) if "sector" in h), None)
        if col_weight is None:
            return [], as_of

        parsed: List[Dict[str, Any]] = []
        for row in rows[hdr_idx + 1 :]:
            if len(row) <= max(col_name, col_ticker, col_weight):
                continue
            name = (row[col_name] or "").strip()
            ticker_raw = (row[col_ticker] or "").strip().upper()
            weight = _safe_float(row[col_weight])
            if not name or not ticker_raw or weight is None or weight <= 0:
                continue
            if ticker_raw in ("-", "USD", "CASH", "SSI_US_GOV") or "CASH" in name.upper() or "US DOLLAR" in name.upper():
                continue
            if "FUTURE" in name.upper() or "SWAP" in name.upper():
                continue
            sector = None
            if col_sector is not None and col_sector < len(row):
                sec_val = (row[col_sector] or "").strip()
                if sec_val and sec_val not in ("-", "--", "Unassigned"):
                    sector = sec_val
            parsed.append(
                {
                    "index_id": index_id.upper(),
                    "ticker": _normalize_ticker(ticker_raw),
                    "company_name": name,
                    "etf_weight_pct": weight,
                    "sector": sector,
                    "holdings_source": holdings_source,
                    "holdings_as_of": as_of,
                }
            )
        return parsed, as_of

    @staticmethod
    def parse_ishares_csv_holdings(
        csv_text: str,
        index_id: str,
        holdings_source: str = "BLACKROCK_ISHARES",
    ) -> Tuple[List[Dict[str, Any]], Optional[str]]:
        """Parses BlackRock iShares official daily holdings CSV (e.g., XQQ for Nasdaq 100)."""
        lines = (csv_text or "").lstrip("\ufeff").splitlines()
        as_of: Optional[str] = None
        hdr_idx: Optional[int] = None
        for idx, line in enumerate(lines[:25]):
            if "holdings as of" in line.lower() and not as_of:
                parts = list(csv.reader([line]))[0]
                if len(parts) >= 2:
                    as_of = _parse_date_flexible(parts[1])
            if line.startswith("Ticker,") or line.startswith('"Ticker",'):
                hdr_idx = idx
                break

        if hdr_idx is None:
            return [], as_of

        reader = csv.DictReader(lines[hdr_idx:])
        parsed: List[Dict[str, Any]] = []
        for row in reader:
            asset_class = (row.get("Asset Class") or "").strip().lower()
            if asset_class and asset_class != "equity":
                continue
            ticker_raw = (row.get("Ticker") or "").strip().upper()
            name = (row.get("Name") or "").strip()
            weight = _safe_float(row.get("Weight (%)") or row.get("Weight"))
            if not ticker_raw or ticker_raw in ("-", "USD", "CAD") or not name or weight is None or weight <= 0:
                continue
            sector = (row.get("Sector") or "").strip() or None
            if sector in ("-", "--", "Cash and/or Derivatives"):
                sector = None
            parsed.append(
                {
                    "index_id": index_id.upper(),
                    "ticker": _normalize_ticker(ticker_raw),
                    "company_name": name,
                    "etf_weight_pct": weight,
                    "sector": sector,
                    "holdings_source": holdings_source,
                    "holdings_as_of": as_of,
                }
            )
        return parsed, as_of

    @staticmethod
    def group_holdings_by_cik(
        raw_rows: Sequence[Dict[str, Any]],
        ticker_to_cik: Dict[str, str],
        index_id: str,
    ) -> Tuple[List[IndexConstituentHolding], List[str]]:
        """
        Maps ETF holdings to official SEC CIKs and deduplicates multi-class share issuers
        (e.g., GOOGL + GOOG, FOXA + FOX, NWSA + NWS) so corporate fundamentals are NEVER double-counted.
        """
        grouped: Dict[str, Dict[str, Any]] = {}
        unmatched: List[str] = []

        for row in raw_rows:
            ticker = _normalize_ticker(str(row.get("ticker", "")))
            if not ticker:
                continue
            cik = (
                ticker_to_cik.get(ticker)
                or ticker_to_cik.get(ticker.replace("-", "."))
                or ticker_to_cik.get(ticker.replace(".", "-"))
                or ticker_to_cik.get(ticker.replace("-", ""))
            )
            if not cik:
                unmatched.append(ticker)
                continue

            wt = float(row.get("etf_weight_pct") or 0.0)
            entry = grouped.get(cik)
            if entry is None:
                grouped[cik] = {
                    "index_id": index_id.upper(),
                    "cik": cik,
                    "primary_ticker": ticker,
                    "primary_weight": wt,
                    "total_weight": wt,
                    "company_name": str(row.get("company_name") or ticker),
                    "sector": row.get("sector"),
                    "all_tickers": [ticker],
                    "holdings_source": str(row.get("holdings_source") or "official_etf"),
                    "holdings_as_of": row.get("holdings_as_of"),
                }
            else:
                entry["total_weight"] += wt
                if ticker not in entry["all_tickers"]:
                    entry["all_tickers"].append(ticker)
                if wt > entry["primary_weight"]:
                    entry["primary_ticker"] = ticker
                    entry["primary_weight"] = wt
                    entry["company_name"] = str(row.get("company_name") or entry["company_name"])
                if not entry["sector"] and row.get("sector"):
                    entry["sector"] = row.get("sector")

        holdings = [
            IndexConstituentHolding(
                index_id=v["index_id"],
                ticker=v["primary_ticker"],
                cik=v["cik"],
                company_name=v["company_name"],
                etf_weight_pct=round(v["total_weight"], 6),
                sector=v["sector"],
                all_tickers=v["all_tickers"],
                holdings_source=v["holdings_source"],
                holdings_as_of=v["holdings_as_of"],
            )
            for v in grouped.values()
        ]
        holdings.sort(key=lambda h: h.etf_weight_pct, reverse=True)
        return holdings, unmatched

    @staticmethod
    def _extract_duration_ttm(
        facts: Dict[str, Any],
        tag_list: Sequence[Tuple[str, str]],
    ) -> List[FundamentalObservation]:
        """
        Extracts quarterly Trailing 12-Month (TTM) flow series from SEC XBRL companyfacts:
          1. Stitches tag transitions seamlessly per (start, end) period using tag priority.
          2. Exact 12-month spans (330–385d) map directly to TTM.
          3. Exact YTD-to-TTM accounting identity for Q1/Q2/Q3:
                 TTM(Q_k, FY_y) = YTD(Q_k, FY_y) + Annual(FY_{y-1}) - YTD(Q_k, FY_{y-1})
          4. 4-consecutive-quarter sum fallback when prior-year YTD is unavailable.
        """
        obs_by_span: Dict[Tuple[str, str], Tuple[int, str, float, str]] = {}
        for prio, (tax, tag) in enumerate(tag_list):
            units = facts.get(tax, {}).get(tag, {}).get("units", {})
            if not units:
                continue
            ccy = "USD" if "USD" in units else next((c for c in SUPPORTED_CURRENCIES if c in units), None)
            if not ccy:
                continue
            for item in units[ccy]:
                if item.get("form", "") not in VALID_SEC_FORMS:
                    continue
                s = item.get("start")
                e = item.get("end")
                v = item.get("val")
                filed = str(item.get("filed") or "")
                if not s or not e or v is None:
                    continue
                val_f = _safe_float(v)
                if val_f is None:
                    continue
                key = (str(s), str(e))
                prev = obs_by_span.get(key)
                # Prefer higher-priority tag; within same tag, latest amended/comparative filing wins
                if prev is None or prio < prev[0] or (prio == prev[0] and filed > prev[1]):
                    obs_by_span[key] = (prio, filed, val_f, ccy)

        if not obs_by_span:
            return []

        annuals: List[Tuple[datetime.date, datetime.date, float, str, str]] = []
        ytds: List[Tuple[datetime.date, datetime.date, int, float, str, str]] = []
        quarters: List[Tuple[datetime.date, datetime.date, float, str, str]] = []

        for (s, e), (_prio, filed, val, ccy) in obs_by_span.items():
            try:
                ds = datetime.date.fromisoformat(s)
                de = datetime.date.fromisoformat(e)
            except ValueError:
                continue
            days = (de - ds).days
            if 330 <= days <= 385:
                annuals.append((de, ds, val, filed, ccy))
            elif 70 <= days <= 105:
                quarters.append((de, ds, val, filed, ccy))
                ytds.append((de, ds, days, val, filed, ccy))
            elif 160 <= days <= 295:
                ytds.append((de, ds, days, val, filed, ccy))

        annuals.sort(key=lambda x: x[0])
        ytds.sort(key=lambda x: x[0])
        quarters.sort(key=lambda x: x[0])

        ttm_by_end: Dict[str, Tuple[float, str, str]] = {}

        # 1. Exact 12-month spans (10-K FY or direct TTM disclosures like AMZN 10-Q)
        for de, _ds, val, filed, ccy in annuals:
            end_str = de.isoformat()
            prev = ttm_by_end.get(end_str)
            if prev is None or filed > prev[1]:
                ttm_by_end[end_str] = (val, filed, ccy)

        # 2. Exact YTD-to-TTM identity
        for de, ds, days, val, filed, ccy in ytds:
            end_str = de.isoformat()
            if end_str in ttm_by_end:
                continue
            prior_fy = None
            for a_de, a_ds, a_val, a_filed, a_ccy in annuals:
                if a_ccy != ccy:
                    continue
                gap = (ds - a_de).days
                if -5 <= gap <= 15:
                    prior_fy = (a_de, a_ds, a_val, a_filed, a_ccy)
                    break
            if prior_fy is None:
                continue
            prior_ytd = None
            for p_de, p_ds, p_days, p_val, p_filed, p_ccy in ytds:
                if p_ccy != ccy:
                    continue
                if (
                    abs((p_ds - prior_fy[1]).days) <= 10
                    and abs(p_days - days) <= 15
                    and abs((de - p_de).days - 365) <= 20
                ):
                    prior_ytd = (p_de, p_ds, p_days, p_val, p_filed, p_ccy)
                    break
            if prior_ytd is not None:
                ttm_val = val + prior_fy[2] - prior_ytd[3]
                ttm_by_end[end_str] = (ttm_val, filed, ccy)

        # 3. 4-consecutive-quarter sum fallback
        q_unique: Dict[datetime.date, Tuple[datetime.date, datetime.date, float, str, str]] = {}
        for item in quarters:
            q_unique[item[0]] = item
        q_list = sorted(q_unique.values(), key=lambda x: x[0])
        for i in range(3, len(q_list)):
            window = q_list[i - 3 : i + 1]
            end_str = window[-1][0].isoformat()
            if end_str in ttm_by_end:
                continue
            span = (window[-1][0] - window[0][1]).days
            ccys = {w[4] for w in window}
            # Ensure consecutive quarters with no multi-quarter gaps
            gaps_ok = all(
                -5 <= (window[j + 1][1] - window[j][0]).days <= 15
                for j in range(3)
            )
            if 330 <= span <= 385 and len(ccys) == 1 and gaps_ok:
                ttm_by_end[end_str] = (sum(w[2] for w in window), window[-1][3], window[-1][4])

        return [
            FundamentalObservation(
                end_date=end_str,
                value=vals[0],
                filed_date=vals[1] or None,
                currency=vals[2],
            )
            for end_str, vals in sorted(ttm_by_end.items())
        ]

    @staticmethod
    def _extract_instant_series(
        facts: Dict[str, Any],
        tag_list: Sequence[Tuple[str, str]],
    ) -> List[FundamentalObservation]:
        """Extracts point-in-time balance sheet series (e.g., Stockholders' Equity)."""
        obs: Dict[str, Tuple[int, str, float, str]] = {}
        for prio, (tax, tag) in enumerate(tag_list):
            units = facts.get(tax, {}).get(tag, {}).get("units", {})
            if not units:
                continue
            ccy = "USD" if "USD" in units else next((c for c in SUPPORTED_CURRENCIES if c in units), None)
            if not ccy:
                continue
            for item in units[ccy]:
                if item.get("form", "") not in VALID_SEC_FORMS:
                    continue
                e = item.get("end")
                v = _safe_float(item.get("val"))
                filed = str(item.get("filed") or "")
                if not e or v is None:
                    continue
                end_str = str(e)
                prev = obs.get(end_str)
                if prev is None or prio < prev[0] or (prio == prev[0] and filed > prev[1]):
                    obs[end_str] = (prio, filed, v, ccy)
        return [
            FundamentalObservation(
                end_date=end_str,
                value=vals[2],
                filed_date=vals[1] or None,
                currency=vals[3],
            )
            for end_str, vals in sorted(obs.items())
        ]

    @staticmethod
    def _extract_as_filed_shares(facts: Dict[str, Any]) -> List[ShareObservation]:
        """
        Extracts contemporaneous point-in-time (earliest filing within 180d of period end)
        share counts so shares match the ACTUAL unadjusted nominal stock price basis at that
        date before any later stock splits restate comparative years.
        """
        obs: Dict[str, Tuple[int, str, float]] = {}
        for prio, (tax, tag) in enumerate(SHARES_TAGS):
            units = facts.get(tax, {}).get(tag, {}).get("units", {}).get("shares", [])
            if not units:
                continue
            for item in units:
                if item.get("form", "") not in VALID_SEC_FORMS:
                    continue
                e = item.get("end")
                v = _safe_float(item.get("val"))
                filed = str(item.get("filed") or "")
                if not e or v is None or v <= 0:
                    continue
                try:
                    de = datetime.date.fromisoformat(str(e))
                    df = datetime.date.fromisoformat(filed) if filed else de
                    # Keep contemporaneous filings only (avoid 2-3yr later split-restated comparatives)
                    if (df - de).days > 210 or (df - de).days < -20:
                        continue
                except ValueError:
                    continue
                end_str = str(e)
                prev = obs.get(end_str)
                if prev is None or prio < prev[0] or (prio == prev[0] and filed < prev[1]):
                    obs[end_str] = (prio, filed, v)
        return [
            ShareObservation(end_date=end_str, shares=vals[2], filed_date=vals[1] or None)
            for end_str, vals in sorted(obs.items())
        ]

    @staticmethod
    def _detect_financial_institution(facts: Dict[str, Any]) -> bool:
        """Detects banks, broker-dealers, and insurers directly from recent SEC XBRL concepts."""
        usg = facts.get("us-gaap", {})
        for tag in FINANCIAL_INSTITUTION_XBRL_TAGS:
            units = usg.get(tag, {}).get("units", {}).get("USD", [])
            if any(str(x.get("end", "")) >= "2020-01-01" for x in units):
                return True
        return False

    @classmethod
    def parse_sec_companyfacts(cls, payload: Dict[str, Any], cik: str) -> CompanyFundamentals:
        facts = payload.get("facts", {}) if isinstance(payload, dict) else {}
        entity_name = str(payload.get("entityName") or "") if isinstance(payload, dict) else ""

        rev_ttm = cls._extract_duration_ttm(facts, REVENUE_TAGS)
        # Bank fallback: if Revenues / RevenuesNetOfInterestExpense missing for a period, sum NetInterestIncome + NoninterestIncome
        if not rev_ttm:
            nii = {o.end_date: o for o in cls._extract_duration_ttm(facts, [("us-gaap", "InterestIncomeExpenseNet")])}
            nonint = {o.end_date: o for o in cls._extract_duration_ttm(facts, [("us-gaap", "NoninterestIncome")])}
            combined: List[FundamentalObservation] = []
            for d in sorted(set(nii.keys()) & set(nonint.keys())):
                if nii[d].currency == nonint[d].currency:
                    combined.append(
                        FundamentalObservation(
                            end_date=d,
                            value=nii[d].value + nonint[d].value,
                            filed_date=nii[d].filed_date or nonint[d].filed_date,
                            currency=nii[d].currency,
                        )
                    )
            rev_ttm = combined

        return CompanyFundamentals(
            cik=str(cik).zfill(10),
            entity_name=entity_name,
            is_financial_xbrl=cls._detect_financial_institution(facts),
            revenue_ttm=rev_ttm,
            net_income_ttm=cls._extract_duration_ttm(facts, NET_INCOME_TAGS),
            book_equity=cls._extract_instant_series(facts, BOOK_EQUITY_TAGS),
            ocf_ttm=cls._extract_duration_ttm(facts, OCF_TAGS),
            capex_ttm=cls._extract_duration_ttm(facts, CAPEX_TAGS),
            shares=cls._extract_as_filed_shares(facts),
        )

    @staticmethod
    def parse_yahoo_chart_json(payload: Dict[str, Any], ticker: str) -> StockPriceHistory:
        """Parses Yahoo Finance v8/finance/chart JSON into weekly/daily closes and stock splits."""
        results = payload.get("chart", {}).get("result") if isinstance(payload, dict) else None
        if not results:
            return StockPriceHistory(ticker=ticker)

        data = results[0]
        timestamps = data.get("timestamp") or []
        quotes = (data.get("indicators") or {}).get("quote") or []
        closes = quotes[0].get("close") if quotes else []

        by_date: Dict[str, float] = {}
        for ts, c in zip(timestamps, closes):
            if ts is None or c is None:
                continue
            cf = _safe_float(c)
            if cf is None or cf <= 0:
                continue
            d_str = datetime.datetime.fromtimestamp(int(ts), tz=datetime.timezone.utc).strftime("%Y-%m-%d")
            by_date[d_str] = cf

        # Also incorporate meta.regularMarketPrice on regularMarketTime if newer
        meta = data.get("meta") or {}
        rmp = _safe_float(meta.get("regularMarketPrice"))
        rmt = meta.get("regularMarketTime")
        if rmp is not None and rmp > 0 and rmt:
            try:
                rm_date = datetime.datetime.fromtimestamp(int(rmt), tz=datetime.timezone.utc).strftime("%Y-%m-%d")
                by_date[rm_date] = rmp
            except Exception:
                pass

        splits_raw = (data.get("events") or {}).get("splits") or {}
        splits: List[Tuple[str, float]] = []
        for sp in splits_raw.values():
            if not isinstance(sp, dict):
                continue
            num = _safe_float(sp.get("numerator"))
            den = _safe_float(sp.get("denominator"))
            ts_sp = sp.get("date")
            if num and den and num > 0 and den > 0 and ts_sp:
                sp_date = datetime.datetime.fromtimestamp(int(ts_sp), tz=datetime.timezone.utc).strftime("%Y-%m-%d")
                splits.append((sp_date, num / den))
        splits.sort(key=lambda x: x[0])

        prices = [PricePoint(date=d, close=v) for d, v in sorted(by_date.items())]
        return StockPriceHistory(ticker=ticker, prices=prices, splits=splits)

    # ------------------------------------------------------------------
    # Disk Cache Helpers
    # ------------------------------------------------------------------
    def _read_cache_bytes(self, rel_path: str, ttl_s: int, force_refresh: bool = False) -> Optional[bytes]:
        if force_refresh or not self.cache_dir:
            return None
        path = self.cache_dir / rel_path
        if not path.exists():
            return None
        try:
            if time.time() - path.stat().st_mtime <= ttl_s:
                return path.read_bytes()
        except Exception:
            return None
        return None

    def _read_stale_cache_bytes(self, rel_path: str) -> Optional[bytes]:
        if not self.cache_dir:
            return None
        path = self.cache_dir / rel_path
        if path.exists():
            try:
                return path.read_bytes()
            except Exception:
                return None
        return None

    def _write_cache_bytes(self, rel_path: str, data: bytes) -> None:
        if not self.cache_dir or not data:
            return
        try:
            path = self.cache_dir / rel_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        except Exception as e:
            logger.debug("Failed writing valuation cache %s: %s", rel_path, e)

    def _http_get_cached(
        self,
        client: httpx.Client,
        url: str,
        headers: Dict[str, str],
        cache_rel_path: str,
        ttl_s: int,
        force_refresh: bool = False,
        rate_limit_sec: bool = False,
        min_bytes: int = 32,
    ) -> Tuple[Optional[bytes], Optional[str]]:
        cached = self._read_cache_bytes(cache_rel_path, ttl_s, force_refresh=force_refresh)
        if cached is not None and len(cached) >= min_bytes:
            return cached, None

        last_err: Optional[str] = None
        for attempt in range(2):
            try:
                if rate_limit_sec:
                    self._sec_limiter.acquire()
                resp = client.get(url, headers=headers, timeout=self.timeout_seconds, follow_redirects=True)
                if resp.status_code == 200 and len(resp.content) >= min_bytes:
                    self._write_cache_bytes(cache_rel_path, resp.content)
                    return resp.content, None
                if resp.status_code == 429:
                    time.sleep(1.5 * (attempt + 1))
                last_err = f"HTTP {resp.status_code} from {url}"
            except Exception as e:
                last_err = f"{type(e).__name__}: {e}"
            if attempt == 0:
                time.sleep(0.5)

        stale = self._read_stale_cache_bytes(cache_rel_path)
        if stale is not None and len(stale) >= min_bytes:
            return stale, f"Fallback to cached {cache_rel_path} ({last_err})"
        return None, last_err

    # ------------------------------------------------------------------
    # Live Fetch Orchestration
    # ------------------------------------------------------------------
    def fetch_sec_ticker_map(
        self,
        client: httpx.Client,
        force_refresh: bool = False,
    ) -> Tuple[Dict[str, str], Optional[str]]:
        raw, err = self._http_get_cached(
            client,
            SEC_COMPANY_TICKERS_URL,
            self.sec_headers,
            "holdings/sec_company_tickers.json",
            self.holdings_ttl_s,
            force_refresh=force_refresh,
            rate_limit_sec=True,
        )
        if raw is None:
            return {}, f"SEC company_tickers failed: {err}"
        try:
            data = json.loads(raw.decode("utf-8"))
            mapping: Dict[str, str] = {}
            for entry in data.values():
                t = str(entry.get("ticker", "")).upper().strip()
                cik = str(entry.get("cik_str", "")).zfill(10)
                if t and cik:
                    mapping[t] = cik
                    mapping[_normalize_ticker(t)] = cik
            return mapping, err
        except Exception as e:
            return {}, f"SEC company_tickers parse error: {e}"

    def fetch_all_index_holdings(
        self,
        client: httpx.Client,
        ticker_to_cik: Dict[str, str],
        force_refresh: bool = False,
    ) -> Tuple[Dict[str, List[IndexConstituentHolding]], List[str]]:
        warnings: List[str] = []
        result: Dict[str, List[IndexConstituentHolding]] = {}

        # 1. S&P 500 via State Street SPDR SPY
        spy_bytes, err = self._http_get_cached(
            client, SSGA_SPY_XLSX_URL, self.web_headers, "holdings/ssga_spy.xlsx", self.holdings_ttl_s, force_refresh=force_refresh, min_bytes=2000
        )
        if err:
            warnings.append(f"SPX/SPY holdings: {err}")
        if spy_bytes:
            raw_spy, _ = self.parse_ssga_xlsx_holdings(spy_bytes, "SPX", "SSGA_SPDR_SPY")
            spx_h, unmatched = self.group_holdings_by_cik(raw_spy, ticker_to_cik, "SPX")
            result["SPX"] = spx_h
            if unmatched:
                logger.debug("SPX unmatched non-CIK entries (%d): %s", len(unmatched), unmatched[:5])
        else:
            result["SPX"] = []

        # 2. Dow Jones 30 via State Street SPDR DIA
        dia_bytes, err = self._http_get_cached(
            client, SSGA_DIA_XLSX_URL, self.web_headers, "holdings/ssga_dia.xlsx", self.holdings_ttl_s, force_refresh=force_refresh, min_bytes=2000
        )
        if err:
            warnings.append(f"DJI/DIA holdings: {err}")
        if dia_bytes:
            raw_dia, _ = self.parse_ssga_xlsx_holdings(dia_bytes, "DJI", "SSGA_SPDR_DIA")
            dji_h, unmatched = self.group_holdings_by_cik(raw_dia, ticker_to_cik, "DJI")
            result["DJI"] = dji_h
            if unmatched:
                warnings.append(f"DJI unmatched tickers: {', '.join(unmatched)}")
        else:
            result["DJI"] = []

        # 3. Nasdaq 100 via BlackRock iShares XQQ
        xqq_bytes, err = self._http_get_cached(
            client, BLACKROCK_XQQ_CSV_URL, self.web_headers, "holdings/ishares_xqq.csv", self.holdings_ttl_s, force_refresh=force_refresh, min_bytes=2000
        )
        if err:
            warnings.append(f"NDX/XQQ holdings: {err}")
        if xqq_bytes:
            raw_xqq, _ = self.parse_ishares_csv_holdings(
                xqq_bytes.decode("utf-8", errors="replace"), "NDX", "BLACKROCK_ISHARES_XQQ"
            )
            ndx_h, unmatched = self.group_holdings_by_cik(raw_xqq, ticker_to_cik, "NDX")
            result["NDX"] = ndx_h
            if unmatched:
                warnings.append(f"NDX unmatched tickers: {', '.join(unmatched)}")
        else:
            result["NDX"] = []

        return result, warnings

    def fetch_company_fundamentals_cached(
        self,
        client: httpx.Client,
        cik: str,
        force_refresh: bool = False,
    ) -> Tuple[Optional[CompanyFundamentals], Optional[str]]:
        """
        Fetches SEC EDGAR CompanyFacts and caches ONLY the compact parsed CompanyFundamentals JSON
        (~5-10 KB per issuer instead of 2-10 MB raw XBRL JSON).
        """
        cik_pad = str(cik).zfill(10)
        cache_rel = f"sec/CIK{cik_pad}.parsed.json"

        cached = self._read_cache_bytes(cache_rel, self.sec_ttl_s, force_refresh=force_refresh)
        if cached is not None:
            try:
                return CompanyFundamentals.model_validate_json(cached.decode("utf-8")), None
            except Exception:
                pass

        url = SEC_COMPANY_FACTS_URL.format(cik=cik_pad)
        last_err: Optional[str] = None
        for attempt in range(2):
            try:
                self._sec_limiter.acquire()
                resp = client.get(url, headers=self.sec_headers, timeout=self.timeout_seconds, follow_redirects=True)
                if resp.status_code == 200:
                    parsed = self.parse_sec_companyfacts(resp.json(), cik_pad)
                    self._write_cache_bytes(cache_rel, parsed.model_dump_json().encode("utf-8"))
                    return parsed, None
                if resp.status_code == 429:
                    time.sleep(1.5 * (attempt + 1))
                last_err = f"HTTP {resp.status_code}"
            except Exception as e:
                last_err = f"{type(e).__name__}: {e}"
            if attempt == 0:
                time.sleep(0.5)

        stale = self._read_stale_cache_bytes(cache_rel)
        if stale is not None:
            try:
                return CompanyFundamentals.model_validate_json(stale.decode("utf-8")), f"CIK{cik_pad} cached fallback ({last_err})"
            except Exception:
                pass
        return None, f"CIK{cik_pad}: {last_err}"

    def fetch_price_history_cached(
        self,
        client: httpx.Client,
        ticker: str,
        range_str: str = "10y",
        interval: str = "1wk",
        force_refresh: bool = False,
    ) -> Tuple[StockPriceHistory, Optional[str]]:
        safe_key = re.sub(r"[^A-Za-z0-9_\-]", "_", ticker)
        cache_rel = f"prices/{safe_key}_{range_str}_{interval}.json"

        cached = self._read_cache_bytes(cache_rel, self.price_ttl_s, force_refresh=force_refresh)
        if cached is not None:
            try:
                return StockPriceHistory.model_validate_json(cached.decode("utf-8")), None
            except Exception:
                pass

        yf_sym = ticker.replace(".", "-") if not ticker.startswith("^") and "=" not in ticker else ticker
        url = YAHOO_CHART_URL.format(symbol=yf_sym.replace("^", "%5E"), range_str=range_str, interval=interval)

        last_err: Optional[str] = None
        for attempt in range(2):
            try:
                resp = client.get(url, headers=self.web_headers, timeout=self.timeout_seconds, follow_redirects=True)
                if resp.status_code == 200:
                    parsed = self.parse_yahoo_chart_json(resp.json(), ticker)
                    if parsed.prices:
                        self._write_cache_bytes(cache_rel, parsed.model_dump_json().encode("utf-8"))
                        return parsed, None
                    last_err = "Empty price series"
                elif resp.status_code == 429:
                    time.sleep(1.2 * (attempt + 1))
                    last_err = "HTTP 429"
                else:
                    last_err = f"HTTP {resp.status_code}"
            except Exception as e:
                last_err = f"{type(e).__name__}: {e}"
            if attempt == 0:
                time.sleep(0.4)

        stale = self._read_stale_cache_bytes(cache_rel)
        if stale is not None:
            try:
                return StockPriceHistory.model_validate_json(stale.decode("utf-8")), f"{ticker} cached fallback ({last_err})"
            except Exception:
                pass
        return StockPriceHistory(ticker=ticker), f"{ticker}: {last_err}"

    def fetch_full_universe_bundle(
        self,
        force_sec: bool = False,
        force_prices: bool = True,
        force_holdings: bool = False,
        years: int = 10,
        progress_cb: Optional[Callable[[str, int, int, str, str], None]] = None,
    ) -> Dict[str, Any]:
        """
        End-to-end real-data fetch for all unique constituents across NDX, SPX, and DJI:
          1. SEC CIK registry + Official SPY / DIA / XQQ holdings
          2. Benchmark indices (^NDX, ^GSPC, ^DJI) + FX pairs (EURUSD, GBPUSD, CADUSD, CNYUSD)
          3. Concurrent SEC EDGAR XBRL CompanyFacts + Yahoo Finance 10Y weekly prices/splits
        """
        warnings: List[str] = []
        range_str = "10y" if years >= 6 else "5y"

        with httpx.Client(
            timeout=self.timeout_seconds,
            follow_redirects=True,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=12),
        ) as client:
            if progress_cb:
                progress_cb(
                    "holdings",
                    0,
                    4,
                    "正在拉取 SEC CIK 映射及官方 SPY / DIA / XQQ 指数成分股...",
                    "Fetching SEC CIK registry and official SPY / DIA / XQQ index constituents...",
                )

            ticker_to_cik, err = self.fetch_sec_ticker_map(client, force_refresh=force_holdings)
            if err:
                warnings.append(err)
            if not ticker_to_cik:
                raise RuntimeError(f"Unable to load official SEC CIK registry: {err}")

            holdings_by_index, h_warns = self.fetch_all_index_holdings(
                client, ticker_to_cik, force_refresh=force_holdings
            )
            warnings.extend(h_warns)

            # Deduplicate unique (cik -> primary_ticker) across SPX, NDX, DJI
            unique_ciks: Dict[str, str] = {}
            for idx_id in ("SPX", "NDX", "DJI"):
                for h in holdings_by_index.get(idx_id, []):
                    if h.cik not in unique_ciks:
                        unique_ciks[h.cik] = h.ticker

            # Also track all unique tickers to price
            unique_tickers = sorted({h.ticker for hs in holdings_by_index.values() for h in hs})

            if progress_cb:
                progress_cb(
                    "benchmarks",
                    1,
                    4,
                    f"已识别 {len(unique_ciks)} 家独立成分公司，正在同步指数点位与汇率...",
                    f"Mapped {len(unique_ciks)} unique issuers; fetching benchmark indices & FX rates...",
                )

            # Fetch benchmark index series + FX series
            benchmarks: Dict[str, StockPriceHistory] = {}
            for idx_id, ysym in INDEX_BENCHMARK_TICKERS.items():
                hist, b_err = self.fetch_price_history_cached(
                    client, ysym, range_str=range_str, interval="1wk", force_refresh=force_prices
                )
                benchmarks[idx_id] = hist
                if b_err:
                    warnings.append(f"Benchmark {idx_id}: {b_err}")

            fx_rates: Dict[str, StockPriceHistory] = {}
            for ccy, fx_sym in FX_YAHOO_SYMBOLS.items():
                hist, f_err = self.fetch_price_history_cached(
                    client, fx_sym, range_str=range_str, interval="1wk", force_refresh=force_prices
                )
                fx_rates[ccy] = hist
                if f_err:
                    logger.debug("FX %s warning: %s", ccy, f_err)

            # Concurrent fetch of SEC CompanyFacts + Yahoo weekly prices
            total_tasks = len(unique_ciks) + len(unique_tickers)
            done_count = 0
            progress_lock = threading.Lock()
            fundamentals_by_cik: Dict[str, CompanyFundamentals] = {}
            prices_by_ticker: Dict[str, StockPriceHistory] = {}
            sec_fail_count = 0
            price_fail_count = 0

            def _bump(kind: str, label: str) -> None:
                nonlocal done_count
                with progress_lock:
                    done_count += 1
                    cur = done_count
                if progress_cb and (cur % 10 == 0 or cur == total_tasks):
                    progress_cb(
                        "syncing",
                        cur,
                        total_tasks,
                        f"正在同步 SEC EDGAR 财报与历史行情 ({cur}/{total_tasks} · {kind}: {label})...",
                        f"Syncing SEC EDGAR XBRL & historical prices ({cur}/{total_tasks} · {kind}: {label})...",
                    )

            def _do_sec(cik_ticker: Tuple[str, str]) -> None:
                nonlocal sec_fail_count
                cik, ticker = cik_ticker
                comp, s_err = self.fetch_company_fundamentals_cached(client, cik, force_refresh=force_sec)
                if comp is not None:
                    fundamentals_by_cik[cik] = comp
                else:
                    with progress_lock:
                        sec_fail_count += 1
                    logger.debug("SEC fetch skipped %s (%s): %s", ticker, cik, s_err)
                _bump("SEC", ticker)

            def _do_price(ticker: str) -> None:
                nonlocal price_fail_count
                hist, p_err = self.fetch_price_history_cached(
                    client, ticker, range_str=range_str, interval="1wk", force_refresh=force_prices
                )
                if hist.prices:
                    prices_by_ticker[ticker] = hist
                else:
                    with progress_lock:
                        price_fail_count += 1
                    logger.debug("Price fetch skipped %s: %s", ticker, p_err)
                _bump("PX", ticker)

            with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as pool:
                futures = [pool.submit(_do_sec, item) for item in unique_ciks.items()]
                futures.extend(pool.submit(_do_price, t) for t in unique_tickers)
                for fut in concurrent.futures.as_completed(futures):
                    try:
                        fut.result()
                    except Exception as exc:
                        logger.warning("Valuation worker error: %s", exc)

            if sec_fail_count > 0:
                warnings.append(f"{sec_fail_count} issuers had unavailable SEC XBRL facts")
            if price_fail_count > 0:
                warnings.append(f"{price_fail_count} tickers had unavailable market prices")

            return {
                "holdings_by_index": holdings_by_index,
                "benchmarks": benchmarks,
                "fx_rates": fx_rates,
                "fundamentals_by_cik": fundamentals_by_cik,
                "prices_by_ticker": prices_by_ticker,
                "warnings": warnings,
            }
