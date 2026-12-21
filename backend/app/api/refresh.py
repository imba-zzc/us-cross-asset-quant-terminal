from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from ..db.database import get_db
from ..services.open_sync import sync_on_open
from ..services.refresh_service import refresh_service

router = APIRouter(prefix="/refresh", tags=["Refresh"])


class RefreshTriggerRequest(BaseModel):
    valuation_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    force_mock: bool = False


@router.post("/on-open")
def refresh_on_open(db: Session = Depends(get_db)):
    return sync_on_open(db)


@router.post("")
def trigger_refresh(req: Optional[RefreshTriggerRequest] = None):
    val_date = req.valuation_date if req else None
    force_mock = req.force_mock if req else False

    started = refresh_service.trigger_refresh_async(valuation_date=val_date, force_mock=force_mock)
    if not started:
        return {
            "status": "already_running",
            "message": "A refresh job is already currently in progress.",
            "progress": refresh_service.get_status(),
        }

    return {
        "status": "started",
        "message": "EOD refresh started in background.",
        "progress": refresh_service.get_status(),
    }


@router.get("/status")
def get_refresh_status():
    return refresh_service.get_status()
