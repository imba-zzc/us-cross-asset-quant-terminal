from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..services.overview_service import get_command_center

router = APIRouter(tags=["Overview"])


@router.get("/overview/command-center")
def command_center(
    lookback_days: int = Query(180, ge=1, le=730, description="Equity–credit divergence history"),
    pillar: Optional[Literal["liquidity", "options", "credit", "valuation", "positioning"]] = None,
    severity: Optional[Literal["critical", "warning", "info"]] = None,
    limit: int = Query(18, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return get_command_center(db, lookback_days=lookback_days, pillar=pillar, severity=severity, limit=limit)
