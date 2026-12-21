from __future__ import annotations
import datetime
from ..analytics.quality import rate_available, carry_available
import json
import re
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from ..analytics.advanced_vol import build_strategy_template, evaluate_option_strategy
from ..config import CONFIG_DIR, settings
from ..db.database import get_db
from ..db.repository import (
    MOCK_PROVIDER_PREFIX,
    get_record_for_symbol_date,
    get_latest_valuation_date,
    upsert_records,
)
from ..models.dashboard import TickerSkewRecord, TickerHistoryResponse
from ..models.market_data import InterestRateObservation
from ..providers.factory import get_market_data_provider
from ..services.dashboard_service import _enrich_records_from_history
from ..services.history_service import get_ticker_history_data
from ..services.refresh_service import apply_universe_scoring, refresh_service
from ..services.workspace_service import (
    fetch_multi_tenor_term_structure,
    symbol_backfill_manager,
)

router = APIRouter(prefix="/ticker", tags=["Ticker"])

DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
SYMBOL_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,9}$")


class AdHocAnalyzeRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=12)
    valuation_date: Optional[str] = Field(default=None, pattern=DATE_PATTERN)
    add_to_universe: bool = False
    sector: Optional[str] = Field(default=None, max_length=32)
    force_mock: bool = False


@router.post("/analyze")
def analyze_custom_ticker(req: AdHocAnalyzeRequest, db: Session = Depends(get_db)):
    sym = req.symbol.strip().upper()
    if not SYMBOL_PATTERN.match(sym):
        raise HTTPException(status_code=400, detail=f"Invalid US ticker symbol format: '{req.symbol}'.")

    use_mock = req.force_mock or settings.DATA_PROVIDER.lower() == "mock"
    provider = get_market_data_provider(force_mock=use_mock)
    is_mock = use_mock or provider.get_provider_metadata().name.startswith(MOCK_PROVIDER_PREFIX)

    if not is_mock and not provider.is_configured():
        raise HTTPException(
            status_code=400,
            detail="ThetaData credentials not configured. Configure THETADATA_API_KEY in .env or enable Demo Mock mode.",
        )

    target_date = req.valuation_date
    if not target_date:
        target_date = get_latest_valuation_date(db, exclude_mock=True) if not is_mock else None
        if not target_date:
            target_date = provider.get_latest_available_date()

    rate_obs = provider.get_risk_free_rate(target_date)
    if rate_obs is None:
        if settings.RATE_FALLBACK_ENABLED:
            rate_obs = InterestRateObservation(
                valuation_date=target_date, rate=settings.RATE_FALLBACK_VALUE, source="FALLBACK_RATE"
            )
        else:
            rate_obs = InterestRateObservation(valuation_date=target_date, rate=0.0, source="MISSING_RATE")

    record = refresh_service.process_symbol(provider, sym, target_date, rate_obs)
    if req.sector:
        record.sector = req.sector

    apply_universe_scoring(
        db=None if is_mock else db,
        records=[record],
        valuation_date=target_date,
        is_mock=is_mock,
        merge_existing_for_cross_sectional=True,
    )

    added_to_universe = False
    if req.add_to_universe and not is_mock:
        if sym not in settings.tickers:
            updated_tickers = sorted(set(settings.tickers + [sym]))
            tickers_file = CONFIG_DIR / "tickers.local.json"
            with open(tickers_file, "w", encoding="utf-8") as f:
                json.dump(updated_tickers, f, indent=2)
            settings.tickers = updated_tickers
            added_to_universe = True

            if req.sector:
                meta_file = CONFIG_DIR / "ticker_metadata.local.json"
                settings.ticker_metadata[sym] = {
                    "sector": req.sector,
                    "label": req.sector.replace("_", " ").title(),
                }
                with open(meta_file, "w", encoding="utf-8") as f:
                    json.dump(settings.ticker_metadata, f, indent=2)

        if record.status == "valid":
            upsert_records(db, [record])
            _enrich_records_from_history(db, [record], target_date)

    return {
        "record": record,
        "added_to_universe": added_to_universe,
        "universe_size": len(settings.tickers),
    }


@router.delete("/universe/{symbol}")
def remove_from_universe(symbol: str):
    sym = symbol.strip().upper()
    if sym not in settings.tickers:
        raise HTTPException(status_code=404, detail=f"Ticker '{sym}' is not in the configured universe.")
    updated = [t for t in settings.tickers if t != sym]
    tickers_file = CONFIG_DIR / "tickers.local.json"
    with open(tickers_file, "w", encoding="utf-8") as f:
        json.dump(updated, f, indent=2)
    settings.tickers = updated
    return {"removed": sym, "universe_size": len(settings.tickers)}


class SectorUpdateRequest(BaseModel):
    sector: str = Field(..., min_length=1, max_length=32)


@router.put("/universe/{symbol}/sector")
def update_ticker_sector(symbol: str, req: SectorUpdateRequest):
    sym = symbol.strip().upper()
    if sym not in settings.tickers:
        raise HTTPException(status_code=404, detail=f"Ticker '{sym}' is not in the configured universe.")
    sector_labels = {
        "mag7": "Mag 7",
        "ai_semis": "AI & Semis",
        "cloud_tech": "Cloud & Tech",
        "crypto_fintech": "Crypto & Fintech",
        "space_defense": "Space & Defense",
        "broad_etf": "ETFs & Macro",
        "value_health": "Financials & Health",
    }
    sec = req.sector.strip().lower()
    settings.ticker_metadata[sym] = {
        "sector": sec,
        "label": sector_labels.get(sec, sec.replace("_", " ").title()),
    }
    meta_file = CONFIG_DIR / "ticker_metadata.local.json"
    with open(meta_file, "w", encoding="utf-8") as f:
        json.dump(settings.ticker_metadata, f, indent=2)
    return {"symbol": sym, "sector": sec, "label": settings.ticker_metadata[sym]["label"]}


@router.post("/backfill/{symbol}")
def trigger_targeted_backfill(
    symbol: str,
    days: int = Query(180, ge=10, le=365),
):
    sym = symbol.strip().upper()
    if not SYMBOL_PATTERN.match(sym):
        raise HTTPException(status_code=400, detail=f"Invalid ticker symbol: '{symbol}'.")
    return symbol_backfill_manager.trigger(sym, days=days)


@router.get("/backfill/status")
def get_targeted_backfill_status(symbol: Optional[str] = Query(None, max_length=16)):
    return symbol_backfill_manager.get_status(symbol)


class StrategyEvaluateRequest(BaseModel):
    template_id: Optional[str] = Field(default="put_spread", max_length=32)
    legs: Optional[List[Dict[str, Any]]] = None
    days_elapsed: int = Field(default=0, ge=0, le=180)
    valuation_date: Optional[str] = Field(default=None, pattern=DATE_PATTERN)
    force_mock: bool = False


@router.post("/{symbol}/strategy/evaluate")
def evaluate_ticker_strategy(
    symbol: str,
    req: StrategyEvaluateRequest,
    db: Session = Depends(get_db),
):
    sym = symbol.strip().upper()
    if req.force_mock:
        _, records = refresh_service.get_or_build_mock_snapshot(valuation_date=req.valuation_date)
        record = next((r for r in records if r.symbol.upper() == sym), None)
    else:
        target_date = req.valuation_date or get_latest_valuation_date(db, exclude_mock=True)
        record = get_record_for_symbol_date(db, sym, target_date, exclude_mock=True) if target_date else None
        if record and target_date:
            _enrich_records_from_history(db, [record], target_date)

    if not record or record.underlying_price is None or record.atm_iv is None:
        raise HTTPException(status_code=404, detail=f"Valid EOD option snapshot not available for {sym}.")

    spot = float(record.underlying_price)
    if (record.status != "valid" or not rate_available(record) or not carry_available(record)
            or not record.dte or record.dte <= 0):
        raise HTTPException(422, "Pricing inputs unavailable. Check rate, carry and expiry.")
    rf, q, dte = record.risk_free_rate, record.implied_carry, record.dte

    p25_strike = (
        record.put_contract_details.source_contracts[0].strike
        if (record.put_contract_details and record.put_contract_details.source_contracts)
        else None
    )
    c25_strike = (
        record.call_contract_details.source_contracts[0].strike
        if (record.call_contract_details and record.call_contract_details.source_contracts)
        else None
    )

    legs = req.legs
    if not legs:
        legs = build_strategy_template(
            template_id=req.template_id or "put_spread",
            spot=spot,
            r=rf,
            q=q,
            dte=dte,
            atm_iv=float(record.atm_iv),
            put_25d_iv=record.put_25d_iv,
            call_25d_iv=record.call_25d_iv,
            put_25d_strike=p25_strike,
            call_25d_strike=c25_strike,
            iv_90d=record.iv_90d,
            term_dte=record.term_dte,
        )

    result = evaluate_option_strategy(
        spot=spot,
        r=rf,
        q=q,
        legs=legs,
        days_elapsed=req.days_elapsed,
    )
    return {
        "symbol": sym,
        "valuation_date": record.valuation_date,
        "template_id": req.template_id,
        "regime_key": record.regime_key,
        **result,
    }


@router.get("/{symbol}/term-structure")
def get_ticker_multi_tenor_term_structure(
    symbol: str,
    valuation_date: Optional[str] = Query(None, pattern=DATE_PATTERN),
    force_mock: bool = Query(False),
    db: Session = Depends(get_db),
):
    return fetch_multi_tenor_term_structure(
        db,
        symbol=symbol,
        valuation_date=valuation_date,
        force_mock=force_mock,
    )


@router.get("/{symbol}", response_model=TickerSkewRecord)
def get_ticker_detail(
    symbol: str,
    valuation_date: Optional[str] = Query(
        None,
        pattern=DATE_PATTERN,
        description="Valuation date in YYYY-MM-DD format",
    ),
    force_mock: bool = Query(False),
    db: Session = Depends(get_db),
):
    if force_mock:
        from ..services.refresh_service import refresh_service
        _, records = refresh_service.get_or_build_mock_snapshot(valuation_date=valuation_date)
        record = next((r for r in records if r.symbol.upper() == symbol.upper()), None)
        if not record:
            raise HTTPException(status_code=404, detail=f"Ticker {symbol} not found in demo snapshot.")
        return record

    target_date = valuation_date or get_latest_valuation_date(db, exclude_mock=True)
    if not target_date:
        raise HTTPException(status_code=404, detail="No valuation data available in database.")

    record = get_record_for_symbol_date(db, symbol.upper(), target_date, exclude_mock=True)
    if not record:
        raise HTTPException(status_code=404, detail=f"Ticker {symbol} not found for valuation date {target_date}.")

    _enrich_records_from_history(db, [record], target_date, include_tail_pdf=True)
    return record


@router.get("/{symbol}/history", response_model=TickerHistoryResponse)
def get_ticker_history(
    symbol: str,
    limit: int = Query(365, ge=1, le=1000),
    as_of_date: Optional[datetime.date] = Query(None),
    db: Session = Depends(get_db),
):
    return get_ticker_history_data(db, symbol.upper(), limit=limit, as_of_date=as_of_date.isoformat() if as_of_date else None)
