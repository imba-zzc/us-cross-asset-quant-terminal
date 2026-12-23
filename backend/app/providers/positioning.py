from __future__ import annotations
import concurrent.futures
import datetime
import io
import json
import logging
import re
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
import httpx

from ..models.positioning import (
    BENCHMARK_CTA_ETFS,
    CONTRACT_BY_CFTC_CODE,
    CONTRACT_BY_SYMBOL,
    CTA_CONTRACTS,
    CftcReportMode,
    POSITIONING_CONTRACTS,
    PositioningContractSpec,
    RawCftcObservation,
    RawFuturesBar,
    RawFuturesHistory,
    SimplifyCtaBook,
    SimplifyCtaHolding,
)

logger = logging.getLogger(__name__)


# Official U.S. CFTC Public Reporting Socrata API (Zero API Key Required)
CFTC_SOCRATA_BASE = "https://publicreporting.cftc.gov/resource/{dataset_id}.json"
CFTC_DATASETS: Dict[Tuple[str, CftcReportMode], str] = {
    ("tff", "futures_only"): "gpe5-46if",
    ("tff", "combined"): "yw9f-hn96",
    ("disaggregated", "futures_only"): "72hh-3qpy",
    ("disaggregated", "combined"): "kh3c-gbw2",
}

# Yahoo Finance v8 Chart Endpoint (Live Intraday + 5Y Daily OHLCV Futures & ETFs)
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range={range_str}&interval=1d"

# Simplify Asset Management Official CTA ETF Page & EOD Holdings Workbook
SIMPLIFY_CTA_PAGE_URL = "https://www.simplify.us/etfs/cta-simplify-managed-futures-strategy-etf"


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip().replace(",", "")
    if not s or s.upper() in ("NA", "N/A", "ND", ".", "NULL", "NONE", "NAN"):
        return None
    try:
        num = float(s)
        if num != num:
            return None
        return num
    except (TypeError, ValueError):
        return None


def _safe_int(val: Any) -> Optional[int]:
    num = _safe_float(val)
    if num is None:
        return None
    try:
        return int(round(num))
    except (ValueError, TypeError, OverflowError) as e:
        logger.debug("safe_int_failed: %s", type(e).__name__)
        return None


def _normalize_cftc_date(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    s = str(raw).strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            return datetime.datetime.strptime(s[:10], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def parse_simplify_cta_xlsx(raw_bytes: bytes, source_url: Optional[str] = None) -> Optional[SimplifyCtaBook]:
    """
    Pure-stdlib parser for Simplify Asset Management's official daily EOD Portfolio Tracker XLSX.
    Extracts actual live futures contracts held by Simplify Managed Futures Strategy ETF (`CTA`),
    along with estimated volatility contribution from the `CTA Est. Risk Profile` sheet.
    """
    if not raw_bytes:
        return None
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except (OSError, zipfile.BadZipFile, ET.ParseError, KeyError, ValueError) as e:
        logger.warning("Failed to open Simplify XLSX archive: %s", type(e).__name__)
        return None

    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    sst: List[str] = []
    if "xl/sharedStrings.xml" in zf.namelist():
        try:
            root_s = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root_s.findall("m:si", ns):
                sst.append("".join(t.text or "" for t in si.findall(".//m:t", ns)))
        except (OSError, zipfile.BadZipFile, ET.ParseError, KeyError, ValueError) as e:
            logger.warning("parse_simplify_cta_xlsx_failed: %s", type(e).__name__)
            return None

    def _read_sheet(sheet_path: str) -> List[List[str]]:
        if sheet_path not in zf.namelist():
            return []
        root = ET.fromstring(zf.read(sheet_path))
        rows_out: List[List[str]] = []
        for row in root.findall(".//m:sheetData/m:row", ns):
            vals: List[str] = []
            for c in row.findall("m:c", ns):
                t = c.attrib.get("t", "")
                if t == "inlineStr":
                    vals.append("".join(x.text or "" for x in c.findall(".//m:t", ns)).strip())
                elif t == "s":
                    v = c.find("m:v", ns)
                    idx = int(v.text) if v is not None and v.text and v.text.isdigit() else -1
                    vals.append(sst[idx].strip() if 0 <= idx < len(sst) else "")
                else:
                    v = c.find("m:v", ns)
                    vals.append(v.text.strip() if v is not None and v.text else "")
            if any(vals):
                rows_out.append(vals)
        return rows_out

    # Map sheet names to target paths via workbook + rels
    sheet_map: Dict[str, str] = {}
    try:
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rid_to_target: Dict[str, str] = {}
        for rel in rels_root:
            rid = rel.attrib.get("Id")
            target = rel.attrib.get("Target", "").lstrip("/")
            if rid and target:
                rid_to_target[rid] = target if target.startswith("xl/") else f"xl/{target}"
        for sh in wb.findall(".//m:sheet", ns):
            name = (sh.attrib.get("name") or "").strip()
            rid = sh.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
            if name and rid and rid in rid_to_target:
                sheet_map[name.lower()] = rid_to_target[rid]
    except (OSError, zipfile.BadZipFile, ET.ParseError, KeyError, ValueError) as e:
        logger.warning("invalid_workbook_relationships: %s", type(e).__name__)
        return None

    tracker_path = sheet_map.get("simplify portfolio tracker", "xl/worksheets/sheet1.xml")
    risk_path = sheet_map.get("cta est. risk profile", "xl/worksheets/sheet3.xml")

    tracker_rows = _read_sheet(tracker_path)
    risk_rows = _read_sheet(risk_path)

    # Extract as-of date from row 0 (e.g., "12/17/2026") or filename
    as_of_date: Optional[str] = None
    if tracker_rows:
        for cell in tracker_rows[0]:
            m_dt = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", cell)
            if m_dt:
                mm, dd, yyyy = int(m_dt.group(1)), int(m_dt.group(2)), int(m_dt.group(3))
                as_of_date = f"{yyyy:04d}-{mm:02d}-{dd:02d}"
                break
    if not as_of_date and source_url:
        m_url = re.search(r"(20\d{2})_(\d{2})_(\d{2})", source_url)
        if m_url:
            as_of_date = f"{m_url.group(1)}-{m_url.group(2)}-{m_url.group(3)}"
    if not as_of_date:
        as_of_date = datetime.date.today().isoformat()

    # Map category -> vol contribution from CTA Est. Risk Profile
    vol_contrib_by_cat: Dict[str, float] = {}
    for rr in risk_rows:
        if len(rr) >= 4:
            cat = rr[0].strip().upper()
            vc = _safe_float(rr[3])
            if cat and cat not in ("CATEGORY", "TOTAL") and vc is not None and 0.0 <= vc <= 1.0:
                vol_contrib_by_cat[cat] = round(vc * 100.0, 2)

    # Locate header row and CTA rows in tracker sheet
    holdings: List[SimplifyCtaHolding] = []
    aum_usd_m: Optional[float] = None
    nav: Optional[float] = None

    def _classify_bucket(desc: str, ticker: str) -> str:
        d_up = desc.upper()
        t_up = ticker.upper().strip()
        if any(k in d_up for k in ("NOTE", "BOND", "TREASURY", "SOFR", "FED FUND", "CAN 10", "BUND", "GILT", "UST ", "10YR", "2YR", "5YR", "30YR")) or t_up.startswith(("TY", "TU", "FV", "WN", "ZN", "ZT", "ZF", "ZB", "SR3")):
            return "rates"
        if any(k in d_up for k in ("CRUDE", "OIL", "GASOIL", "GASOLINE", "RBOB", "NAT GAS", "HEATING", "BRENT", "WTI")):
            return "energy"
        if any(k in d_up for k in ("GOLD", "SILVER", "COPPER", "PLATINUM", "PALLADIUM", "ALUM")):
            return "metals"
        if any(k in d_up for k in ("COTTON", "SUGAR", "CORN", "SOY", "WHEAT", "COFFEE", "COCOA", "CATTLE", "HOG", "BEAN")):
            return "ags"
        return "other"

    for row in tracker_rows[1:]:
        if not row or row[0].strip().upper() != "CTA":
            continue
        desc = row[1].strip() if len(row) > 1 else ""
        ticker = row[2].strip() if len(row) > 2 else ""
        desc_upper = desc.upper()
        # Exclude T-bill collateral, money market ETFs, and pure cash — keep actual futures/derivatives!
        if (
            not desc
            or desc_upper == "CASH"
            or "MONEY MKT" in desc_upper
            or "GOVT" in desc_upper
            or ticker.upper() in ("SBIL", "CASH")
            or ticker.upper().endswith("GOVT")
        ):
            continue

        # Futures rows in Simplify tracker omit SEDOL/ISIN/CUSIP XML cells, so numeric fields are compactly packed:
        # [0]=FUND, [1]=DESC, [2]=TICKER, [3]=DESC_OR_ID, [4]=Qty, [5]=Price, [6]=MV, [7]=Weight, [8]=TotalMV, [9]=Shares, [10]=NAV
        # Extract numeric cells strictly after index 2 for resilience against blank optional columns.
        nums: List[float] = []
        for cell in row[3:]:
            val = _safe_float(cell)
            if val is not None:
                nums.append(val)
        if len(nums) < 4:
            continue

        qty = nums[0]
        price = nums[1]
        notional = nums[2]
        weight_dec = nums[3]
        if len(nums) >= 5 and aum_usd_m is None and nums[4] > 1e6:
            aum_usd_m = round(nums[4] / 1e6, 2)
        if len(nums) >= 7 and nav is None and 1.0 < nums[6] < 1000.0:
            nav = round(nums[6], 4)

        # Match vol contribution by prefix overlap with Risk Profile sheet
        vol_c: Optional[float] = None
        for cat_key, vc_val in vol_contrib_by_cat.items():
            if cat_key in desc_upper or desc_upper.startswith(cat_key[:10]):
                vol_c = vc_val
                break

        holdings.append(
            SimplifyCtaHolding(
                contract_name=desc,
                ticker=ticker,
                direction="long" if notional >= 0 else "short",
                quantity=qty,
                price=round(price, 4),
                notional_usd=round(notional, 2),
                weight_pct=round(weight_dec * 100.0, 2),
                vol_contrib_pct=vol_c,
                asset_bucket=_classify_bucket(desc, ticker),
            )
        )

    holdings.sort(key=lambda h: abs(h.weight_pct), reverse=True)
    return SimplifyCtaBook(
        as_of_date=as_of_date,
        aum_usd_m=aum_usd_m,
        nav=nav,
        holdings=holdings,
        source_url=source_url,
    )


class PositioningDataProvider:
    """
    Encapsulates all external HTTP fetching, disk caching, and parsing for the
    Market Positioning & Systematic Flows pillar:
      1. U.S. CFTC Official Socrata Public Reporting API:
         - TFF Futures Only (`gpe5-46if`) & TFF Combined (`yw9f-hn96`) -> Leveraged Funds / Asset Mgrs / Dealers
         - Disaggregated Futures Only (`72hh-3qpy`) & Combined (`kh3c-gbw2`) -> Managed Money (CTAs / Commodity Hedge Funds)
      2. Yahoo Finance Live & 5-Year Historical Daily Futures OHLCV + Benchmark CTA ETFs (`DBMF`, `KMLM`, `CTA`)
      3. Simplify Asset Management Official Daily EOD Portfolio Tracker (`CTA` live institutional futures book)

    Strict zero-fabrication policy: missing or failed upstream feeds return None/empty lists with warnings.
    """

    DEFAULT_HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Accept": "*/*",
    }

    def __init__(
        self,
        cache_dir: Optional[Path] = None,
        cftc_cache_ttl_hours: int = 6,
        cta_cache_ttl_minutes: int = 10,
        simplify_cache_ttl_hours: int = 6,
        timeout_seconds: int = 25,
        max_workers: int = 6,
    ) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cftc_ttl_sec = max(0, int(cftc_cache_ttl_hours) * 3600)
        self.cta_ttl_sec = max(0, int(cta_cache_ttl_minutes) * 60)
        self.simplify_ttl_sec = max(0, int(simplify_cache_ttl_hours) * 3600)
        self.timeout_seconds = max(5, int(timeout_seconds))
        self.max_workers = max(1, min(12, int(max_workers)))

    # ------------------------------------------------------------------
    # Disk Cache Helpers
    # ------------------------------------------------------------------
    def _read_cache_text(self, name: str, ttl_sec: int, force_refresh: bool = False) -> Optional[str]:
        if force_refresh or not self.cache_dir:
            return None
        path = self.cache_dir / name
        if not path.exists():
            return None
        try:
            if (time.time() - path.stat().st_mtime) <= ttl_sec:
                return path.read_text(encoding="utf-8", errors="replace")
        except (OSError, UnicodeError) as e:
            logger.debug("read_cache_text_failed: %s", type(e).__name__)
            return None
        return None

    def _read_stale_cache_text(self, name: str) -> Optional[str]:
        if not self.cache_dir:
            return None
        path = self.cache_dir / name
        if path.exists():
            try:
                return path.read_text(encoding="utf-8", errors="replace")
            except (OSError, UnicodeError) as e:
                logger.debug("read_stale_cache_text_failed: %s", type(e).__name__)
                return None
        return None

    def _write_cache_text(self, name: str, content: str) -> None:
        if not self.cache_dir or not content:
            return
        try:
            (self.cache_dir / name).write_text(content, encoding="utf-8")
        except (OSError, UnicodeError) as e:
            logger.debug("Cache write failed for %s: %s", name, type(e).__name__)

    def _read_cache_bytes(self, name: str, ttl_sec: int, force_refresh: bool = False) -> Optional[bytes]:
        if force_refresh or not self.cache_dir:
            return None
        path = self.cache_dir / name
        if not path.exists():
            return None
        try:
            if (time.time() - path.stat().st_mtime) <= ttl_sec:
                return path.read_bytes()
        except (OSError, UnicodeError) as e:
            logger.debug("read_cache_bytes_failed: %s", type(e).__name__)
            return None
        return None

    def _write_cache_bytes(self, name: str, data: bytes) -> None:
        if not self.cache_dir or not data:
            return
        try:
            (self.cache_dir / name).write_bytes(data)
        except (OSError, UnicodeError) as e:
            logger.debug("Binary cache write failed for %s: %s", name, type(e).__name__)

    # ------------------------------------------------------------------
    # 1. CFTC Official Socrata Public Reporting API
    # ------------------------------------------------------------------
    def fetch_cftc_history(
        self,
        report_mode: CftcReportMode = "futures_only",
        years: int = 5,
        force_refresh: bool = False,
    ) -> Tuple[List[RawCftcObservation], List[str]]:
        """
        Fetch multi-year weekly official CFTC COT positioning across all configured
        TFF (Leveraged Funds) and Disaggregated (Managed Money) contracts.
        """
        warnings: List[str] = []
        observations: List[RawCftcObservation] = []
        start_dt = (datetime.date.today() - datetime.timedelta(days=int(max(1, years) * 366))).isoformat()

        tff_codes = [c.cftc_code for c in POSITIONING_CONTRACTS if c.report_type == "tff"]
        disagg_codes = [c.cftc_code for c in POSITIONING_CONTRACTS if c.report_type == "disaggregated"]

        for report_type, codes in (("tff", tff_codes), ("disaggregated", disagg_codes)):
            dataset_id = CFTC_DATASETS[(report_type, report_mode)]
            cache_name = f"cftc_{report_type}_{report_mode}_{years}y.json"
            raw_json = self._read_cache_text(cache_name, self.cftc_ttl_sec, force_refresh=force_refresh)

            if raw_json is None:
                try:
                    rows = self._query_cftc_socrata(dataset_id, codes, start_dt)
                    if rows:
                        raw_json = json.dumps(rows)
                        self._write_cache_text(cache_name, raw_json)
                    else:
                        warnings.append(f"CFTC {report_type}/{report_mode} ({dataset_id}) returned 0 rows.")
                except (httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError) as e:
                    logger.warning("CFTC fetch error (%s/%s): %s", report_type, report_mode, type(e).__name__)
                    warnings.append(f"CFTC {report_type}/{report_mode} ({dataset_id}) fetch failed: {type(e).__name__}")
                    raw_json = self._read_stale_cache_text(cache_name)
                    if raw_json:
                        warnings.append(f"Used cached CFTC {report_type}/{report_mode} snapshot due to network error.")

            if not raw_json:
                continue

            try:
                rows = json.loads(raw_json)
            except (ValueError, TypeError, KeyError, AttributeError) as e:
                logger.debug("fetch_cftc_history_failed: %s", type(e).__name__)
                warnings.append(f"CFTC {report_type}/{report_mode} JSON decode error: {type(e).__name__}")
                continue

            for row in rows:
                obs = self._parse_cftc_row(row, report_type=report_type, report_mode=report_mode, dataset_id=dataset_id)
                if obs is not None:
                    observations.append(obs)

        return observations, warnings

    def _query_cftc_socrata(
        self,
        dataset_id: str,
        cftc_codes: Sequence[str],
        start_date: str,
    ) -> List[Dict[str, Any]]:
        url = CFTC_SOCRATA_BASE.format(dataset_id=dataset_id)
        code_list = ",".join(f"'{c}'" for c in cftc_codes)
        where_clause = f"cftc_contract_market_code in ({code_list}) AND report_date_as_yyyy_mm_dd >= '{start_date}T00:00:00'"

        all_rows: List[Dict[str, Any]] = []
        offset = 0
        page_limit = 10000
        with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True, headers=self.DEFAULT_HEADERS) as client:
            while True:
                params = {
                    "$where": where_clause,
                    "$order": "report_date_as_yyyy_mm_dd ASC",
                    "$limit": page_limit,
                    "$offset": offset,
                }
                resp = client.get(url, params=params)
                resp.raise_for_status()
                batch = resp.json()
                if not isinstance(batch, list) or not batch:
                    break
                all_rows.extend(batch)
                if len(batch) < page_limit:
                    break
                offset += page_limit
        return all_rows

    def _parse_cftc_row(
        self,
        row: Dict[str, Any],
        report_type: str,
        report_mode: CftcReportMode,
        dataset_id: str,
    ) -> Optional[RawCftcObservation]:
        code = str(row.get("cftc_contract_market_code") or "").strip()
        spec = CONTRACT_BY_CFTC_CODE.get(code)
        if spec is None:
            return None
        report_date = _normalize_cftc_date(row.get("report_date_as_yyyy_mm_dd"))
        if not report_date:
            return None

        oi = _safe_float(row.get("open_interest_all"))
        market_name = str(row.get("market_and_exchange_names") or spec.name_en).strip()

        if report_type == "tff":
            f_long = _safe_float(row.get("lev_money_positions_long"))
            f_short = _safe_float(row.get("lev_money_positions_short"))
            f_spread = _safe_float(row.get("lev_money_positions_spread"))
            f_net = (f_long - f_short) if (f_long is not None and f_short is not None) else None
            pct_l = _safe_float(row.get("pct_of_oi_lev_money_long"))
            pct_s = _safe_float(row.get("pct_of_oi_lev_money_short"))
            pct_net: Optional[float] = None
            if f_net is not None and oi is not None and oi > 0:
                pct_net = round((f_net / oi) * 100.0, 4)
            elif pct_l is not None and pct_s is not None:
                pct_net = round(pct_l - pct_s, 4)

            chg_l = _safe_float(row.get("change_in_lev_money_long"))
            chg_s = _safe_float(row.get("change_in_lev_money_short"))
            chg_net = (chg_l - chg_s) if (chg_l is not None and chg_s is not None) else None
            tr_l = _safe_int(row.get("traders_lev_money_long_all"))
            tr_s = _safe_int(row.get("traders_lev_money_short_all"))

            am_l = _safe_float(row.get("asset_mgr_positions_long"))
            am_s = _safe_float(row.get("asset_mgr_positions_short"))
            am_net = (am_l - am_s) if (am_l is not None and am_s is not None) else None

            dl_l = _safe_float(row.get("dealer_positions_long_all"))
            dl_s = _safe_float(row.get("dealer_positions_short_all"))
            dl_net = (dl_l - dl_s) if (dl_l is not None and dl_s is not None) else None

            ot_l = _safe_float(row.get("other_rept_positions_long"))
            ot_s = _safe_float(row.get("other_rept_positions_short"))
            ot_net = (ot_l - ot_s) if (ot_l is not None and ot_s is not None) else None

            return RawCftcObservation(
                symbol=spec.symbol,
                cftc_code=code,
                report_type="tff",
                report_mode=report_mode,
                report_date=report_date,
                market_name=market_name,
                asset_class=spec.asset_class,  # type: ignore[arg-type]
                open_interest=oi,
                focus_group="leveraged_funds",
                focus_long=f_long,
                focus_short=f_short,
                focus_spread=f_spread,
                focus_net=f_net,
                focus_pct_oi_long=pct_l,
                focus_pct_oi_short=pct_s,
                focus_pct_oi_net=pct_net,
                focus_change_long=chg_l,
                focus_change_short=chg_s,
                focus_change_net=chg_net,
                traders_focus_long=tr_l,
                traders_focus_short=tr_s,
                asset_mgr_long=am_l,
                asset_mgr_short=am_s,
                asset_mgr_net=am_net,
                dealer_long=dl_l,
                dealer_short=dl_s,
                dealer_net=dl_net,
                other_long=ot_l,
                other_short=ot_s,
                other_net=ot_net,
                source_dataset=dataset_id,
            )

        # Disaggregated Commodities (Managed Money = CTAs, CPOs & Commodity Hedge Funds)
        f_long = _safe_float(row.get("m_money_positions_long_all"))
        f_short = _safe_float(row.get("m_money_positions_short_all"))
        f_spread = _safe_float(row.get("m_money_positions_spread"))
        f_net = (f_long - f_short) if (f_long is not None and f_short is not None) else None
        pct_l = _safe_float(row.get("pct_of_oi_m_money_long_all"))
        pct_s = _safe_float(row.get("pct_of_oi_m_money_short_all"))
        pct_net = None
        if f_net is not None and oi is not None and oi > 0:
            pct_net = round((f_net / oi) * 100.0, 4)
        elif pct_l is not None and pct_s is not None:
            pct_net = round(pct_l - pct_s, 4)

        chg_l = _safe_float(row.get("change_in_m_money_long_all"))
        chg_s = _safe_float(row.get("change_in_m_money_short_all"))
        chg_net = (chg_l - chg_s) if (chg_l is not None and chg_s is not None) else None
        tr_l = _safe_int(row.get("traders_m_money_long_all"))
        tr_s = _safe_int(row.get("traders_m_money_short_all"))

        # Map Producer/Merchant into asset_mgr slot and Swap Dealer into dealer slot for uniform counterparty storage
        prod_l = _safe_float(row.get("prod_merc_positions_long"))
        prod_s = _safe_float(row.get("prod_merc_positions_short"))
        prod_net = (prod_l - prod_s) if (prod_l is not None and prod_s is not None) else None

        swap_l = _safe_float(row.get("swap_positions_long_all"))
        swap_s = _safe_float(row.get("swap__positions_short_all"))
        if swap_s is None:
            swap_s = _safe_float(row.get("swap_positions_short_all"))
        swap_net = (swap_l - swap_s) if (swap_l is not None and swap_s is not None) else None

        ot_l = _safe_float(row.get("other_rept_positions_long"))
        ot_s = _safe_float(row.get("other_rept_positions_short"))
        ot_net = (ot_l - ot_s) if (ot_l is not None and ot_s is not None) else None

        return RawCftcObservation(
            symbol=spec.symbol,
            cftc_code=code,
            report_type="disaggregated",
            report_mode=report_mode,
            report_date=report_date,
            market_name=market_name,
            asset_class=spec.asset_class,  # type: ignore[arg-type]
            open_interest=oi,
            focus_group="managed_money",
            focus_long=f_long,
            focus_short=f_short,
            focus_spread=f_spread,
            focus_net=f_net,
            focus_pct_oi_long=pct_l,
            focus_pct_oi_short=pct_s,
            focus_pct_oi_net=pct_net,
            focus_change_long=chg_l,
            focus_change_short=chg_s,
            focus_change_net=chg_net,
            traders_focus_long=tr_l,
            traders_focus_short=tr_s,
            asset_mgr_long=prod_l,
            asset_mgr_short=prod_s,
            asset_mgr_net=prod_net,
            dealer_long=swap_l,
            dealer_short=swap_s,
            dealer_net=swap_net,
            other_long=ot_l,
            other_short=ot_s,
            other_net=ot_net,
            source_dataset=dataset_id,
        )

    # ------------------------------------------------------------------
    # 2. Yahoo Finance Live & 5-Year Daily Futures / Benchmark ETFs
    # ------------------------------------------------------------------
    def fetch_yahoo_history(
        self,
        internal_symbol: str,
        yahoo_symbol: str,
        years: int = 5,
        force_refresh: bool = False,
    ) -> Optional[RawFuturesHistory]:
        range_str = f"{max(1, min(10, int(years)))}y"
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", yahoo_symbol)
        cache_name = f"yahoo_{safe_name}_{range_str}.json"
        raw_text = self._read_cache_text(cache_name, self.cta_ttl_sec, force_refresh=force_refresh)

        if raw_text is None:
            encoded_sym = yahoo_symbol.replace("^", "%5E")
            url = YAHOO_CHART_URL.format(symbol=encoded_sym, range_str=range_str)
            try:
                with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True, headers=self.DEFAULT_HEADERS) as client:
                    resp = client.get(url)
                    resp.raise_for_status()
                    raw_text = resp.text
                    self._write_cache_text(cache_name, raw_text)
            except (httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError) as e:
                logger.warning("Yahoo chart fetch failed for %s (%s): %s", internal_symbol, yahoo_symbol, type(e).__name__)
                raw_text = self._read_stale_cache_text(cache_name)
                if not raw_text:
                    return None

        try:
            payload = json.loads(raw_text)
            result = payload["chart"]["result"][0]
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            logger.warning("Yahoo payload parse failed for %s: %s", yahoo_symbol, type(e).__name__)
            return None

        meta = result.get("meta") or {}
        timestamps = result.get("timestamp") or []
        quote_list = (result.get("indicators") or {}).get("quote") or []
        quote = quote_list[0] if quote_list else {}
        opens = quote.get("open") or []
        highs = quote.get("high") or []
        lows = quote.get("low") or []
        closes = quote.get("close") or []
        volumes = quote.get("volume") or []

        # Deduplicate by UTC/US trading date (keep last valid close for each date)
        bars_by_date: Dict[str, RawFuturesBar] = {}
        for idx, ts in enumerate(timestamps):
            c_val = _safe_float(closes[idx]) if idx < len(closes) else None
            if c_val is None or c_val <= 0:
                continue
            # Use US Eastern offset approximation (UTC-5) so overnight futures settle date aligns with US trade date
            dt_utc = datetime.datetime.fromtimestamp(int(ts), tz=datetime.timezone.utc)
            obs_date = (dt_utc - datetime.timedelta(hours=5)).strftime("%Y-%m-%d")
            bars_by_date[obs_date] = RawFuturesBar(
                obs_date=obs_date,
                open=_safe_float(opens[idx]) if idx < len(opens) else None,
                high=_safe_float(highs[idx]) if idx < len(highs) else None,
                low=_safe_float(lows[idx]) if idx < len(lows) else None,
                close=c_val,
                volume=_safe_float(volumes[idx]) if idx < len(volumes) else None,
            )

        bars = [bars_by_date[d] for d in sorted(bars_by_date.keys())]

        live_price = _safe_float(meta.get("regularMarketPrice"))
        live_prev = _safe_float(meta.get("chartPreviousClose") or meta.get("previousClose"))
        live_ts_raw = meta.get("regularMarketTime")
        live_ts_utc: Optional[str] = None
        if live_ts_raw:
            try:
                live_dt = datetime.datetime.fromtimestamp(int(live_ts_raw), tz=datetime.timezone.utc)
                live_ts_utc = live_dt.isoformat()
                # If live quote is fresher than last daily bar (or updates today's bar), merge into final bar
                live_date = (live_dt - datetime.timedelta(hours=5)).strftime("%Y-%m-%d")
                if live_price is not None and live_price > 0:
                    if not bars or live_date > bars[-1].obs_date:
                        bars.append(RawFuturesBar(obs_date=live_date, close=live_price))
                    elif live_date == bars[-1].obs_date:
                        bars[-1].close = live_price
            except (ValueError, TypeError, OSError, OverflowError) as e:
                logger.debug("fetch_yahoo_history_failed: %s", type(e).__name__)
                live_ts_utc = None

        live_chg: Optional[float] = None
        if len(bars) >= 2 and bars[-2].close > 0:
            live_chg = round(((bars[-1].close / bars[-2].close) - 1.0) * 100.0, 3)
        elif live_price is not None and live_prev is not None and live_prev > 0:
            live_chg = round(((live_price / live_prev) - 1.0) * 100.0, 3)

        return RawFuturesHistory(
            symbol=internal_symbol,
            yahoo_symbol=yahoo_symbol,
            bars=bars,
            live_price=live_price if live_price and live_price > 0 else (bars[-1].close if bars else None),
            live_prev_close=live_prev,
            live_change_pct=live_chg,
            live_timestamp_utc=live_ts_utc,
            market_state=str(meta.get("marketState") or "") or None,
            currency=str(meta.get("currency") or "USD"),
        )

    def fetch_all_market_histories(
        self,
        years: int = 5,
        force_refresh: bool = False,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> Tuple[Dict[str, RawFuturesHistory], List[str]]:
        """Parallel fetch all configured futures + CTA benchmark ETFs from Yahoo Finance."""
        tasks: List[Tuple[str, str]] = []
        seen: set[str] = set()
        for spec in POSITIONING_CONTRACTS:
            if spec.yahoo_symbol and spec.symbol not in seen:
                tasks.append((spec.symbol, spec.yahoo_symbol))
                seen.add(spec.symbol)
        # Benchmark CTA ETFs & SPX spot reference
        for etf in BENCHMARK_CTA_ETFS:
            tk = etf["ticker"]
            if tk not in seen:
                tasks.append((tk, tk))
                seen.add(tk)
        if "SPX_SPOT" not in seen:
            tasks.append(("SPX_SPOT", "^GSPC"))

        results: Dict[str, RawFuturesHistory] = {}
        warnings: List[str] = []
        total = len(tasks)
        completed = 0

        def _worker(item: Tuple[str, str]) -> Tuple[str, Optional[RawFuturesHistory]]:
            return item[0], self.fetch_yahoo_history(item[0], item[1], years=years, force_refresh=force_refresh)

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            futs = [pool.submit(_worker, t) for t in tasks]
            for fut in concurrent.futures.as_completed(futs):
                completed += 1
                try:
                    sym, hist = fut.result()
                    if hist and hist.bars:
                        results[sym] = hist
                    else:
                        warnings.append(f"Yahoo market history unavailable for {sym}.")
                    if progress_cb:
                        progress_cb(completed, total, sym)
                except Exception as e:
                    logger.warning("fetch_all_market_histories_failed: %s", type(e).__name__)
                    warnings.append("yahoo_worker_failed")

        return results, warnings

    # ------------------------------------------------------------------
    # 3. Simplify Managed Futures Strategy ETF (`CTA`) Daily Official Book
    # ------------------------------------------------------------------
    def fetch_simplify_cta_book(
        self,
        force_refresh: bool = False,
    ) -> Tuple[Optional[SimplifyCtaBook], List[str]]:
        warnings: List[str] = []
        cache_bin = "simplify_cta_eod_tracker.xlsx"
        cache_meta = "simplify_cta_eod_meta.json"

        raw_bytes = self._read_cache_bytes(cache_bin, self.simplify_ttl_sec, force_refresh=force_refresh)
        source_url: Optional[str] = None
        if raw_bytes is not None:
            meta_txt = self._read_stale_cache_text(cache_meta)
            if meta_txt:
                try:
                    source_url = json.loads(meta_txt).get("source_url")
                except (ValueError, TypeError, KeyError, AttributeError) as e:
                    logger.debug("fetch_simplify_cta_book_failed: %s", type(e).__name__)
                    source_url = None
        else:
            try:
                with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True, headers=self.DEFAULT_HEADERS) as client:
                    page_resp = client.get(SIMPLIFY_CTA_PAGE_URL)
                    page_resp.raise_for_status()
                    m = re.search(
                        r"https?://[^\s\"'<>]+Simplify_Portfolio_EOD_Tracker\.xlsx",
                        page_resp.text,
                        re.I,
                    )
                    if not m:
                        warnings.append("Could not locate Simplify CTA EOD Excel link on official page.")
                    else:
                        source_url = m.group(0)
                        xlsx_resp = client.get(source_url)
                        xlsx_resp.raise_for_status()
                        raw_bytes = xlsx_resp.content
                        self._write_cache_bytes(cache_bin, raw_bytes)
                        self._write_cache_text(cache_meta, json.dumps({"source_url": source_url}))
            except (httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError) as e:
                logger.warning("Simplify CTA official holdings fetch failed: %s", type(e).__name__)
                warnings.append(f"Simplify CTA official book fetch failed: {type(e).__name__}")
                # Fallback to stale cache if present
                if self.cache_dir and (self.cache_dir / cache_bin).exists():
                    try:
                        raw_bytes = (self.cache_dir / cache_bin).read_bytes()
                        meta_txt = self._read_stale_cache_text(cache_meta)
                        if meta_txt:
                            source_url = json.loads(meta_txt).get("source_url")
                    except (OSError, ValueError, AttributeError) as e:
                        logger.debug("fetch_simplify_cta_book_failed: %s", type(e).__name__)
                        raw_bytes = None

        if not raw_bytes:
            return None, warnings

        book = parse_simplify_cta_xlsx(raw_bytes, source_url=source_url)
        if book is None:
            warnings.append("invalid_cta_workbook")
            return None, warnings
        if not book.holdings:
            warnings.append("Simplify CTA EOD workbook parsed with 0 futures holdings.")
            return book, warnings
        return book, warnings
