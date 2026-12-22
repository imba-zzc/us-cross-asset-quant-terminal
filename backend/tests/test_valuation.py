from __future__ import annotations
import datetime
import io
import zipfile
import pytest

from app.analytics.index_valuation import (
    align_as_filed_shares,
    build_valuation_dashboard,
    clean_share_series,
    compute_all_indices_from_bundle,
    unadjust_split_price,
)
from app.db.valuation_repository import (
    get_index_constituent_snapshots,
    get_index_valuation_series_map,
    replace_index_constituent_snapshots,
    upsert_index_valuation_series,
)
from app.models.valuation import (
    CompanyFundamentals,
    FundamentalObservation,
    IndexConstituentHolding,
    PricePoint,
    ShareObservation,
    StockPriceHistory,
)
from app.providers.index_valuation import IndexValuationProvider


# ------------------------------------------------------------------
# 1. Offline Parser Unit Tests (Zero Network Required)
# ------------------------------------------------------------------

def _make_minimal_ssga_xlsx(rows: list[list[str]]) -> bytes:
    """Creates a minimal valid XLSX archive in memory for pure offline testing."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        row_xml_parts = []
        for r_idx, row in enumerate(rows, start=1):
            cells = []
            for c_idx, val in enumerate(row):
                col = chr(ord("A") + c_idx)
                esc = str(val).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                cells.append(f'<c r="{col}{r_idx}" t="inlineStr"><is><t>{esc}</t></is></c>')
            row_xml_parts.append(f'<row r="{r_idx}">{"".join(cells)}</row>')
        sheet = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'<sheetData>{"".join(row_xml_parts)}</sheetData></worksheet>'
        )
        zf.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


def test_parse_ssga_xlsx_holdings_and_cik_deduplication():
    xlsx_bytes = _make_minimal_ssga_xlsx([
        ["Fund Name:", "SPDR S&P 500 ETF Trust"],
        ["Holdings:", "As of 09-Dec-2026"],
        ["Name", "Ticker", "Identifier", "SEDOL", "Weight", "Sector"],
        ["APPLE INC", "AAPL", "037833100", "2046251", "8.20", "-"],
        ["ALPHABET INC CL A", "GOOGL", "02079K305", "BYVY8G0", "2.60", "-"],
        ["ALPHABET INC CL C", "GOOG", "02079K107", "BYY88Y7", "2.10", "-"],
        ["BERKSHIRE HATHAWAY CL B", "BRK.B", "084670702", "2073390", "1.65", "-"],
        ["US DOLLAR", "USD", "-", "-", "0.12", "-"],
    ])
    raw, as_of = IndexValuationProvider.parse_ssga_xlsx_holdings(xlsx_bytes, "SPX", "SSGA_SPDR_SPY")
    assert as_of == "2026-12-09"
    # Cash/USD row must be excluded
    assert len(raw) == 4
    assert any(r["ticker"] == "BRK-B" for r in raw)

    t2c = {
        "AAPL": "0000320193",
        "GOOGL": "0001652044",
        "GOOG": "0001652044",
        "BRK-B": "0001067983",
    }
    grouped, unmatched = IndexValuationProvider.group_holdings_by_cik(raw, t2c, "SPX")
    assert unmatched == []
    # Dual-class GOOGL + GOOG must merge into 1 issuer with combined weight 4.70%
    assert len(grouped) == 3
    goog = next(h for h in grouped if h.cik == "0001652044")
    assert goog.ticker == "GOOGL"
    assert goog.etf_weight_pct == pytest.approx(4.70)
    assert set(goog.all_tickers) == {"GOOGL", "GOOG"}


def test_parse_ishares_csv_holdings_skips_cash_and_parses_weights():
    csv_text = (
        '\ufeffFund Holdings as of,"Dec 9, 2026"\n'
        "\n"
        "Ticker,Name,Sector,Asset Class,Market Value,Weight (%)\n"
        '"AAPL","APPLE","Information Technology","Equity","505,222,492.40","8.85"\n'
        '"USD","US DOLLAR CASH","Cash and/or Derivatives","Cash","1,200,000.00","0.20"\n'
        '"MSFT","MICROSOFT","Information Technology","Equity","334,131,434.34","5.85"\n'
    )
    raw, as_of = IndexValuationProvider.parse_ishares_csv_holdings(csv_text, "NDX")
    assert as_of == "2026-12-09"
    assert len(raw) == 2
    assert raw[0]["ticker"] == "AAPL"
    assert raw[0]["sector"] == "Information Technology"
    assert raw[1]["etf_weight_pct"] == pytest.approx(5.85)


def test_parse_sec_companyfacts_ytd_to_ttm_and_tag_transition():
    """
    Verifies exact YTD-to-TTM accounting identity:
      TTM(Q3 2026) = YTD_Q3(2026) + FY(2025) - YTD_Q3(2025)
    and verifies seamless tag transition from ASC-606 contract revenue to `Revenues`,
    plus higher priority of `Revenues` when both exist for the same period.
    """
    payload = {
        "entityName": "Test Tech Corp",
        "facts": {
            "us-gaap": {
                "RevenueFromContractWithCustomerExcludingAssessedTax": {
                    "units": {
                        "USD": [
                            {"start": "2024-01-01", "end": "2024-12-31", "val": 100e9, "form": "10-K", "filed": "2025-02-01"},
                            # Lower-priority subset tag in 2025 (must be overridden by `Revenues` = 120B)
                            {"start": "2025-01-01", "end": "2025-12-31", "val": 90e9, "form": "10-K", "filed": "2026-02-01"},
                        ]
                    }
                },
                "Revenues": {
                    "units": {
                        "USD": [
                            {"start": "2025-01-01", "end": "2025-09-30", "val": 85e9, "form": "10-Q", "filed": "2025-10-30"},
                            {"start": "2025-01-01", "end": "2025-12-31", "val": 120e9, "form": "10-K", "filed": "2026-02-01"},
                            {"start": "2026-01-01", "end": "2026-09-30", "val": 105e9, "form": "10-Q", "filed": "2026-10-30"},
                        ]
                    }
                },
                "NetIncomeLoss": {
                    "units": {
                        "USD": [
                            {"start": "2025-01-01", "end": "2025-09-30", "val": 20e9, "form": "10-Q", "filed": "2025-10-30"},
                            {"start": "2025-01-01", "end": "2025-12-31", "val": 30e9, "form": "10-K", "filed": "2026-02-01"},
                            {"start": "2026-01-01", "end": "2026-09-30", "val": 26e9, "form": "10-Q", "filed": "2026-10-30"},
                        ]
                    }
                },
                "NetCashProvidedByUsedInOperatingActivities": {
                    "units": {
                        "USD": [
                            {"start": "2025-01-01", "end": "2025-09-30", "val": 30e9, "form": "10-Q", "filed": "2025-10-30"},
                            {"start": "2025-01-01", "end": "2025-12-31", "val": 42e9, "form": "10-K", "filed": "2026-02-01"},
                            {"start": "2026-01-01", "end": "2026-09-30", "val": 38e9, "form": "10-Q", "filed": "2026-10-30"},
                        ]
                    }
                },
                "PaymentsToAcquireProductiveAssets": {
                    "units": {
                        "USD": [
                            {"start": "2025-01-01", "end": "2025-09-30", "val": 10e9, "form": "10-Q", "filed": "2025-10-30"},
                            {"start": "2025-01-01", "end": "2025-12-31", "val": 15e9, "form": "10-K", "filed": "2026-02-01"},
                            {"start": "2026-01-01", "end": "2026-09-30", "val": 18e9, "form": "10-Q", "filed": "2026-10-30"},
                        ]
                    }
                },
                "StockholdersEquity": {
                    "units": {
                        "USD": [
                            {"end": "2026-09-30", "val": 80e9, "form": "10-Q", "filed": "2026-10-30"},
                        ]
                    }
                },
                # Non-financial firms frequently report net corporate cash interest; must NOT trigger is_financial_xbrl
                "InterestIncomeExpenseNet": {
                    "units": {
                        "USD": [
                            {"start": "2026-01-01", "end": "2026-09-30", "val": 0.5e9, "form": "10-Q", "filed": "2026-10-30"},
                        ]
                    }
                },
            },
            "dei": {
                "EntityCommonStockSharesOutstanding": {
                    "units": {
                        "shares": [
                            {"end": "2026-10-15", "val": 2e9, "form": "10-Q", "filed": "2026-10-30"},
                        ]
                    }
                }
            },
        },
    }
    comp = IndexValuationProvider.parse_sec_companyfacts(payload, "320193")
    assert comp.cik == "0000320193"
    assert comp.is_financial_xbrl is False

    rev_map = {o.end_date: o.value for o in comp.revenue_ttm}
    assert rev_map["2024-12-31"] == pytest.approx(100e9)
    assert rev_map["2025-12-31"] == pytest.approx(120e9)  # `Revenues` prioritized over subset
    assert rev_map["2026-09-30"] == pytest.approx(105e9 + 120e9 - 85e9)  # 140B exact TTM

    ni_map = {o.end_date: o.value for o in comp.net_income_ttm}
    assert ni_map["2026-09-30"] == pytest.approx(26e9 + 30e9 - 20e9)  # 36B exact TTM

    ocf_map = {o.end_date: o.value for o in comp.ocf_ttm}
    assert ocf_map["2026-09-30"] == pytest.approx(38e9 + 42e9 - 30e9)  # 50B exact TTM

    cap_map = {o.end_date: o.value for o in comp.capex_ttm}
    assert cap_map["2026-09-30"] == pytest.approx(18e9 + 15e9 - 10e9)  # 23B exact TTM


def test_split_unadjustment_and_share_alignment():
    # Stock had a 4:1 split on 2020-08-31. Split-adjusted price on 2020-06-01 is $80 -> nominal was $320.
    splits = [("2020-08-31", 4.0)]
    assert unadjust_split_price("2020-06-01", 80.0, splits) == pytest.approx(320.0)
    assert unadjust_split_price("2020-09-15", 110.0, splits) == pytest.approx(110.0)

    # Pre-split filing (4B shares filed 2020-07-31) queried after split (2020-09-15) -> 16B shares!
    sh = ShareObservation(end_date="2020-06-30", shares=4e9, filed_date="2020-07-31")
    assert align_as_filed_shares(sh, "2020-08-01", splits) == pytest.approx(4e9)
    assert align_as_filed_shares(sh, "2020-09-15", splits) == pytest.approx(16e9)


def test_clean_share_series_filters_sec_xbrl_scale_typos():
    """Ensures 1,000x / 1,000,000x SEC XBRL share scale typos are dropped while preserving real counts."""
    obs = [
        ShareObservation(end_date="2024-03-31", shares=500e6, filed_date="2024-05-01"),
        ShareObservation(end_date="2024-06-30", shares=505e6, filed_date="2024-08-01"),
        ShareObservation(end_date="2024-09-30", shares=510e12, filed_date="2024-11-01"),  # scale=6 typo!
        ShareObservation(end_date="2024-12-31", shares=512e6, filed_date="2025-02-01"),
        ShareObservation(end_date="2025-03-31", shares=515e3, filed_date="2025-05-01"),  # 1/1000x typo!
        ShareObservation(end_date="2025-06-30", shares=518e6, filed_date="2025-08-01"),
    ]
    cleaned = clean_share_series(obs, splits=[], reference_date="2026-12-01")
    assert [c.end_date for c in cleaned] == ["2024-03-31", "2024-06-30", "2024-12-31", "2025-06-30"]


# ------------------------------------------------------------------
# 2. Analytics Engine Math Tests (Cap-Weighted vs Price-Weighted & Ex-Financials)
# ------------------------------------------------------------------

def test_index_valuation_cap_weighted_vs_dji_price_weighted_and_ex_financials():
    """
    Constructs a deterministic 12-company synthetic universe (10 non-financials + 2 banks with negative OCF)
    to verify exact algebraic formulas for:
      - SPX/NDX cap-weighted PE, PS, PB, PCF, P/FCF, FCF Yield, Aggregate FCF
      - DJI price-weighted PE, PS, PB, PCF, P/FCF, FCF Yield
      - Ex-Financials vs All-Constituents separation (banks included in PE/PS/PB, excluded from Ex-Fin PCF/FCF)
    """
    dates = ["2025-12-01", "2026-06-01", "2026-12-01"]
    holdings_spx = []
    holdings_dji = []
    fundamentals = {}
    prices = {}

    # 10 identical industrial/tech companies: Price=$100, Shares=1B -> MktCap=$100B each
    # Rev=$20B, NI=$5B, Eq=$25B, OCF=$8B, CapEx=$3B -> FCF=$5B
    for i in range(10):
        cik = f"{100000 + i:010d}"
        ticker = f"IND{i}"
        holdings_spx.append(IndexConstituentHolding(index_id="SPX", ticker=ticker, cik=cik, company_name=ticker, etf_weight_pct=8.0))
        holdings_dji.append(IndexConstituentHolding(index_id="DJI", ticker=ticker, cik=cik, company_name=ticker, etf_weight_pct=8.0))
        fundamentals[cik] = CompanyFundamentals(
            cik=cik,
            entity_name=ticker,
            is_financial_xbrl=False,
            revenue_ttm=[FundamentalObservation(end_date="2025-09-30", filed_date="2025-10-30", value=20e9), FundamentalObservation(end_date="2026-09-30", filed_date="2026-10-30", value=20e9)],
            net_income_ttm=[FundamentalObservation(end_date="2025-09-30", filed_date="2025-10-30", value=5e9), FundamentalObservation(end_date="2026-09-30", filed_date="2026-10-30", value=5e9)],
            book_equity=[FundamentalObservation(end_date="2025-09-30", filed_date="2025-10-30", value=25e9), FundamentalObservation(end_date="2026-09-30", filed_date="2026-10-30", value=25e9)],
            ocf_ttm=[FundamentalObservation(end_date="2025-09-30", filed_date="2025-10-30", value=8e9), FundamentalObservation(end_date="2026-09-30", filed_date="2026-10-30", value=8e9)],
            capex_ttm=[FundamentalObservation(end_date="2025-09-30", filed_date="2025-10-30", value=3e9), FundamentalObservation(end_date="2026-09-30", filed_date="2026-10-30", value=3e9)],
            shares=[ShareObservation(end_date="2025-09-30", shares=1e9, filed_date="2025-10-30"), ShareObservation(end_date="2026-09-30", shares=1e9, filed_date="2026-10-30")],
        )
        prices[ticker] = StockPriceHistory(ticker=ticker, prices=[PricePoint(date=d, close=100.0) for d in dates])

    # 2 identical banks: Price=$200, Shares=0.5B -> MktCap=$100B each, but higher price weight in DJI!
    # Rev=$50B, NI=$10B, Eq=$50B, OCF=-$15B (bank deposit outflow), CapEx=absent
    for i in range(2):
        cik = f"{200000 + i:010d}"
        ticker = f"BNK{i}"
        holdings_spx.append(IndexConstituentHolding(index_id="SPX", ticker=ticker, cik=cik, company_name=ticker, etf_weight_pct=10.0))
        holdings_dji.append(IndexConstituentHolding(index_id="DJI", ticker=ticker, cik=cik, company_name=ticker, etf_weight_pct=10.0))
        fundamentals[cik] = CompanyFundamentals(
            cik=cik,
            entity_name=ticker,
            is_financial_xbrl=True,
            revenue_ttm=[FundamentalObservation(end_date="2025-09-30", filed_date="2025-10-30", value=50e9), FundamentalObservation(end_date="2026-09-30", filed_date="2026-10-30", value=50e9)],
            net_income_ttm=[FundamentalObservation(end_date="2025-09-30", filed_date="2025-10-30", value=10e9), FundamentalObservation(end_date="2026-09-30", filed_date="2026-10-30", value=10e9)],
            book_equity=[FundamentalObservation(end_date="2025-09-30", filed_date="2025-10-30", value=50e9), FundamentalObservation(end_date="2026-09-30", filed_date="2026-10-30", value=50e9)],
            ocf_ttm=[FundamentalObservation(end_date="2025-09-30", filed_date="2025-10-30", value=-15e9), FundamentalObservation(end_date="2026-09-30", filed_date="2026-10-30", value=-15e9)],
            capex_ttm=[FundamentalObservation(end_date="2026-09-30", filed_date="2026-10-30", value=0)],
            shares=[ShareObservation(end_date="2025-09-30", shares=0.5e9, filed_date="2025-10-30"), ShareObservation(end_date="2026-09-30", shares=0.5e9, filed_date="2026-10-30")],
        )
        prices[ticker] = StockPriceHistory(ticker=ticker, prices=[PricePoint(date=d, close=200.0) for d in dates])

    bundle = {
        "holdings_by_index": {"NDX": holdings_spx[:10], "SPX": holdings_spx, "DJI": holdings_dji},
        "benchmarks": {
            "NDX": StockPriceHistory(ticker="^NDX", prices=[PricePoint(date=d, close=20000.0) for d in dates]),
            "SPX": StockPriceHistory(ticker="^GSPC", prices=[PricePoint(date=d, close=6000.0) for d in dates]),
            "DJI": StockPriceHistory(ticker="^DJI", prices=[PricePoint(date=d, close=45000.0) for d in dates]),
        },
        "fx_rates": {},
        "fundamentals_by_cik": fundamentals,
        "prices_by_ticker": prices,
    }

    pts, snaps = compute_all_indices_from_bundle(bundle, max_years=5)

    # Check SPX Ex-Financials on 2026-12-01:
    # Total MktCap = 12 * 100B = $1200B; Total NI = 10*5 + 2*10 = $70B -> PE = 1200/70 = 17.143
    # Ex-Fin OCF = 10*8 = $80B on $1000B non-fin MktCap -> PCF = 1000/80 = 12.50
    # Ex-Fin FCF = 10*5 = $50B on $1000B -> P/FCF = 20.00, FCF Yield = 5.00%
    spx_ex = next(p for p in pts if p.index_id == "SPX" and p.basis == "ex_financials" and p.obs_date == "2026-12-01")
    assert spx_ex.pe == pytest.approx(1200.0 / 70.0, abs=1e-2)
    assert spx_ex.ps == pytest.approx(1200.0 / 300.0, abs=1e-2)
    assert spx_ex.pb == pytest.approx(1200.0 / 350.0, abs=1e-2)
    assert spx_ex.pcf == pytest.approx(12.5, abs=1e-2)
    assert spx_ex.p_fcf == pytest.approx(20.0, abs=1e-2)
    assert spx_ex.fcf_yield_pct == pytest.approx(5.0, abs=1e-2)
    assert spx_ex.ttm_fcf_b == pytest.approx(50.0, abs=1e-2)

    # Check SPX All-Constituents on 2026-12-01:
    # All OCF = 80 - 30 = $50B on $1200B -> PCF = 24.00
    # All FCF = 50 - 30 = $20B on $1200B -> P/FCF = 60.00
    spx_all = next(p for p in pts if p.index_id == "SPX" and p.basis == "all" and p.obs_date == "2026-12-01")
    assert spx_all.pcf == pytest.approx(24.0, abs=1e-2)
    assert spx_all.p_fcf == pytest.approx(60.0, abs=1e-2)

    # Check DJI Price-Weighted PE on 2026-12-01:
    # Sum(Price) = 10*100 + 2*200 = 1400
    # Sum(EPS) = 10*(5/1) + 2*(10/0.5) = 50 + 40 = 90 -> DJI PE = 1400/90 = 15.556 (distinct from cap-weighted 17.143!)
    dji_ex = next(p for p in pts if p.index_id == "DJI" and p.basis == "ex_financials" and p.obs_date == "2026-12-01")
    assert dji_ex.pe == pytest.approx(1400.0 / 90.0, abs=1e-2)
    assert dji_ex.weighting_method == "price_weighted"

    assert len(snaps["SPX"]) == 12


# ------------------------------------------------------------------
# 3. Database Repository & FastAPI Endpoint Tests
# ------------------------------------------------------------------

def test_valuation_repository_and_api_endpoints(db_session, api_client):
    # Empty DB must return graceful N/A payload with status prompt (never fabricated zeros)
    resp_empty = api_client.get("/api/valuation/dashboard?years=5&basis=ex_financials")
    assert resp_empty.status_code == 200
    empty_body = resp_empty.json()
    assert empty_body["as_of_date"] is None
    assert len(empty_body["indices"]) == 3
    assert empty_body["indices"][0]["pe"]["latest"] is None
    assert empty_body["indices"][0]["pe"]["regime"] == "unavailable"
    assert empty_body["status_message"] is not None

    # Persist real-shaped series points and verify dashboard + constituents + CSV export
    from app.models.valuation import ConstituentSnapshot, IndexValuationPoint

    pts = []
    for idx_id, base_pe in (("NDX", 30.0), ("SPX", 24.0), ("DJI", 20.0)):
        for k, d in enumerate(["2025-12-01", "2026-06-01", "2026-12-01"]):
            pts.append(
                IndexValuationPoint(
                    index_id=idx_id,
                    basis="ex_financials",
                    obs_date=d,
                    index_price=1000.0 * (1.0 + 0.1 * k),
                    pe=base_pe + k,
                    ps=3.0 + 0.2 * k,
                    pb=4.5 + 0.3 * k,
                    pcf=16.0 + k,
                    p_fcf=25.0 + k,
                    fcf_yield_pct=4.0 - 0.1 * k,
                    total_market_cap_t=50.0,
                    ttm_ocf_b=2000.0,
                    ttm_capex_b=500.0,
                    ttm_fcf_b=1500.0,
                    constituent_count=100,
                    covered_pe=99,
                    covered_ps=99,
                    covered_pb=99,
                    covered_pcf=95,
                    covered_fcf=95,
                    weighting_method="price_weighted" if idx_id == "DJI" else "market_cap",
                )
            )

    saved = upsert_index_valuation_series(db_session, pts)
    assert saved == 9

    replace_index_constituent_snapshots(
        db_session,
        "NDX",
        [
            ConstituentSnapshot(
                index_id="NDX",
                cik="0000320193",
                ticker="AAPL",
                company_name="APPLE INC",
                etf_weight_pct=8.85,
                market_cap_b=4900.0,
                pe=35.0,
                ps=10.2,
                pb=42.0,
                pcf=32.0,
                p_fcf=35.5,
                fcf_yield_pct=2.82,
                ttm_fcf_b=138.0,
                latest_period_end="2026-09-26",
            )
        ],
    )

    loaded = get_index_valuation_series_map(db_session, basis="ex_financials")
    assert set(loaded.keys()) == {"NDX", "SPX", "DJI"}
    assert len(get_index_constituent_snapshots(db_session, "NDX")) == 1

    # Verify API endpoints
    dash_resp = api_client.get("/api/valuation/dashboard?years=5&basis=ex_financials")
    assert dash_resp.status_code == 200
    body = dash_resp.json()
    assert body["as_of_date"] == "2026-12-01"
    ndx_card = next(c for c in body["indices"] if c["index_id"] == "NDX")
    assert ndx_card["pe"]["latest"] == pytest.approx(32.0)
    assert len(body["charts"]["pe"]) == 3
    assert body["charts"]["spreads"][-1]["ndx_minus_spx_pe"] == pytest.approx(6.0)

    const_resp = api_client.get("/api/valuation/index/NDX/constituents")
    assert const_resp.status_code == 200
    assert const_resp.json()["constituents"][0]["ticker"] == "AAPL"

    bad_resp = api_client.get("/api/valuation/index/INVALID/constituents")
    assert bad_resp.status_code == 404

    csv_resp = api_client.get("/api/valuation/export?years=5&basis=ex_financials&index_id=ALL")
    assert csv_resp.status_code == 200
    assert "pe_ttm,ps_ttm,pb_mrq,pcf_ttm,p_fcf_ttm" in csv_resp.text
