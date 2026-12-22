from __future__ import annotations
import datetime
from typing import Any, Dict, List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..services.calendar_service import (
    delete_calendar_event,
    list_calendar_events,
    earnings_service,
    upsert_calendar_event,
)
from ..services.workspace_service import (
    compute_portfolio_risk_summary,
    create_alert_rule,
    create_portfolio_position,
    delete_alert_rule,
    delete_portfolio_position,
    evaluate_alert_rules,
    list_alert_history,
    list_alert_rules,
    list_portfolio_positions,
    list_watchlist_groups,
    save_watchlist_groups,
    toggle_alert_rule,
)

router = APIRouter(tags=["Workspace & Portfolio"])

DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"


# --- Watchlist Groups (SQLite Persisted) ---
class WatchlistGroupItem(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=80)
    symbols: List[str] = Field(default_factory=list)


class WatchlistsSaveRequest(BaseModel):
    groups: List[WatchlistGroupItem]


@router.get("/watchlists")
def get_watchlists(db: Session = Depends(get_db)):
    return {"groups": list_watchlist_groups(db)}


@router.put("/watchlists")
def put_watchlists(req: WatchlistsSaveRequest, db: Session = Depends(get_db)):
    saved = save_watchlist_groups(db, [g.model_dump() for g in req.groups])
    return {"groups": saved}


# --- Custom Alert Rules & History ---
class AlertRuleCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    scope: Literal["universe", "watchlist", "symbol", "cds", "liquidity"] = "universe"
    target: Optional[str] = Field(default=None, max_length=64)
    metric: str = Field(..., min_length=1, max_length=48)
    operator: Literal[">=", ">", "<=", "<"] = ">="
    threshold: float
    secondary_metric: Optional[str] = Field(default=None, max_length=48)
    secondary_operator: Optional[Literal[">=", ">", "<=", "<"]] = None
    secondary_threshold: Optional[float] = None
    severity: Literal["info", "warning", "critical"] = "warning"
    enabled: bool = True


class AlertRuleToggleRequest(BaseModel):
    enabled: bool


@router.get("/alerts/rules")
def get_alert_rules(db: Session = Depends(get_db)):
    return {"items": list_alert_rules(db)}


@router.post("/alerts/rules")
def post_alert_rule(req: AlertRuleCreateRequest, db: Session = Depends(get_db)):
    return create_alert_rule(db, req.model_dump())


@router.put("/alerts/rules/{rule_id}/toggle")
def put_alert_rule_toggle(rule_id: int, req: AlertRuleToggleRequest, db: Session = Depends(get_db)):
    updated = toggle_alert_rule(db, rule_id, req.enabled)
    if not updated:
        raise HTTPException(status_code=404, detail="Alert rule not found.")
    return updated


@router.delete("/alerts/rules/{rule_id}")
def remove_alert_rule(rule_id: int, db: Session = Depends(get_db)):
    if not delete_alert_rule(db, rule_id):
        raise HTTPException(status_code=404, detail="Alert rule not found.")
    return {"deleted": True, "id": rule_id}


@router.post("/alerts/evaluate")
def run_alert_evaluation(persist: bool = Query(True), db: Session = Depends(get_db)):
    hits = evaluate_alert_rules(db, persist_history=persist)
    return {"count": len(hits), "hits": hits}


@router.get("/alerts/history")
def get_alerts_history(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    return {"items": list_alert_history(db, limit=limit)}


# --- Local Portfolio Holdings & Cross-Asset Risk Overlay ---
class PortfolioPositionCreateRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=16)
    asset_type: Literal["stock", "option"] = "stock"
    option_type: Optional[Literal["call", "put"]] = None
    strike: Optional[float] = Field(default=None, gt=0)
    expiration: Optional[str] = Field(default=None, pattern=DATE_PATTERN)
    quantity: float = Field(..., description="Shares for stock, contracts (+/-) for option")
    avg_cost: Optional[float] = Field(default=None, ge=0)
    notes: Optional[str] = Field(default=None, max_length=240)


@router.get("/portfolio/positions")
def get_portfolio_positions(db: Session = Depends(get_db)):
    return {"items": list_portfolio_positions(db)}


@router.post("/portfolio/positions")
def post_portfolio_position(req: PortfolioPositionCreateRequest, db: Session = Depends(get_db)):
    if req.quantity == 0:
        raise HTTPException(status_code=400, detail="Quantity cannot be zero.")
    if req.asset_type == "option" and (not req.option_type or req.strike is None):
        raise HTTPException(status_code=400, detail="Option positions require option_type and strike.")
    if req.asset_type == "option":
        try:
            datetime.date.fromisoformat(req.expiration or "")
        except ValueError as exc:
            raise HTTPException(422, "Option positions require a valid expiration date.") from exc
    return create_portfolio_position(db, req.model_dump())


@router.delete("/portfolio/positions/{position_id}")
def remove_portfolio_position(position_id: int, db: Session = Depends(get_db)):
    if not delete_portfolio_position(db, position_id):
        raise HTTPException(status_code=404, detail="Position not found.")
    return {"deleted": True, "id": position_id}


@router.get("/portfolio/risk")
def get_portfolio_risk(
    hedge_benchmark: Literal["SPY", "QQQ"] = Query("SPY", description="SPY | QQQ"),
    strict: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
):
    return compute_portfolio_risk_summary(db, hedge_benchmark=hedge_benchmark, strict=strict)


# --- Macro & Earnings Event Calendar ---
class CalendarEventCreateRequest(BaseModel):
    event_date: str = Field(..., pattern=DATE_PATTERN)
    event_type: Literal["fomc", "cpi", "nfp", "tax", "qra", "earnings"] = "earnings"
    symbol: Optional[str] = Field(default=None, max_length=16)
    title: str = Field(..., min_length=1, max_length=160)
    title_zh: Optional[str] = Field(default=None, max_length=160)
    timing: Optional[str] = Field(default=None, max_length=24)
    importance: Literal["high", "medium"] = "high"


@router.get("/calendar")
def get_calendar(
    days_ahead: int = Query(60, ge=1, le=365),
    days_back: int = Query(7, ge=0, le=90),
    event_type: Optional[str] = Query(None),
    symbol: Optional[str] = Query(None, max_length=16),
    db: Session = Depends(get_db),
):
    return list_calendar_events(
        db,
        days_ahead=days_ahead,
        days_back=days_back,
        event_type=event_type,
        symbol=symbol,
    )


@router.post("/calendar/events")
def post_calendar_event(req: CalendarEventCreateRequest, db: Session = Depends(get_db)):
    try:
        datetime.date.fromisoformat(req.event_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid event_date.")
    return upsert_calendar_event(
        db,
        event_date=req.event_date,
        event_type=req.event_type,
        title=req.title,
        symbol=req.symbol,
        title_zh=req.title_zh,
        timing=req.timing,
        importance=req.importance,
        source="user_manual",
    )


@router.delete("/calendar/events/{event_id}")
def remove_calendar_event(event_id: int, db: Session = Depends(get_db)):
    if not delete_calendar_event(db, event_id):
        raise HTTPException(status_code=404, detail="Calendar event not found.")
    return {"deleted": True, "id": event_id}


@router.post("/calendar/sync-earnings")
def trigger_earnings_sync(
    days_ahead: int = Query(45, ge=7, le=60),
    db: Session = Depends(get_db),
):
    result = earnings_service.refresh_manual(db, days_ahead)
    if result is None:
        raise HTTPException(status_code=409, detail="Earnings refresh already running.")
    return result


@router.get("/calendar/sync-earnings/status")
def get_earnings_refresh_status():
    return earnings_service.get_refresh_status()
