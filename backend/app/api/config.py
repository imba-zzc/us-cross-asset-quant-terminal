from __future__ import annotations
import json
import os
import tempfile
from pathlib import Path
from threading import Lock
from typing import Literal, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from ..config import CONFIG_DIR, MAC_DESKTOP, settings
from ..providers.factory import get_market_data_provider
from ..services.scheduler_service import scheduler_service

router = APIRouter(tags=["Config"])


def _mask_webhook_url(url: Optional[str]) -> Optional[str]:
    return "***" if url else None


class RuntimeConfigUpdateRequest(BaseModel):
    skew_score_method: Optional[Literal["52w_rank", "cross_sectional_percentile"]] = None
    score_low_max: Optional[float] = Field(default=None, ge=0, le=49)
    score_high_min: Optional[float] = Field(default=None, ge=50, le=100)
    iv_rank_low_max: Optional[float] = Field(default=None, ge=0, le=49)
    iv_rank_high_min: Optional[float] = Field(default=None, ge=50, le=100)
    alert_skew_high: Optional[float] = Field(default=None, ge=50, le=100)
    alert_skew_low: Optional[float] = Field(default=None, ge=0, le=50)
    alert_iv_high: Optional[float] = Field(default=None, ge=50, le=100)
    alert_cds_widening_bps: Optional[float] = Field(default=None, ge=1, le=500)
    alert_liquidity_stress: Optional[float] = Field(default=None, ge=20, le=100)
    alert_sofr_iorb_bps: Optional[float] = Field(default=None, ge=0, le=100)
    alert_srf_billions: Optional[float] = Field(default=None, ge=0, le=500)
    notification_webhook_url: Optional[str] = Field(default=None, max_length=500)
    clear_webhook_url: bool = False
    notification_webhook_format: Optional[Literal["auto", "discord", "slack", "feishu", "dingtalk", "generic"]] = None
    notification_desktop_enabled: Optional[bool] = None
    notification_on_auto_sync: Optional[bool] = None


@router.get("/config")
def get_public_config():
    provider = get_market_data_provider()
    return {
        "provider": provider.get_provider_metadata().model_dump(),
        "is_configured": provider.is_configured(),
        "target_dte": settings.TARGET_DTE,
        "min_dte": settings.MIN_DTE,
        "max_dte": settings.MAX_DTE,
        "term_dte": {
            "enabled": settings.ENABLE_TERM_STRUCTURE,
            "target": settings.TERM_TARGET_DTE,
            "min": settings.TERM_MIN_DTE,
            "max": settings.TERM_MAX_DTE,
        },
        "target_put_delta": settings.TARGET_PUT_DELTA,
        "target_call_delta": settings.TARGET_CALL_DELTA,
        "max_delta_distance": settings.MAX_DELTA_DISTANCE,
        "max_delta_bracket_width": settings.MAX_DELTA_BRACKET_WIDTH,
        "skew_score_method": settings.SKEW_SCORE_METHOD,
        "score_thresholds": {
            "low_max": settings.SCORE_LOW_MAX,
            "high_min": settings.SCORE_HIGH_MIN,
        },
        "iv_rank_thresholds": {
            "low_max": settings.IV_RANK_LOW_MAX,
            "high_min": settings.IV_RANK_HIGH_MIN,
        },
        "alerts": {
            "skew_high": settings.ALERT_SKEW_HIGH,
            "skew_low": settings.ALERT_SKEW_LOW,
            "iv_high": settings.ALERT_IV_HIGH,
            "cds_widening_bps": settings.ALERT_CDS_WIDENING_BPS,
            "liquidity_stress": settings.ALERT_LIQUIDITY_STRESS,
            "sofr_iorb_bps": settings.ALERT_SOFR_IORB_BPS,
            "srf_billions": settings.ALERT_SRF_BILLIONS,
        },
        "llm_configured": bool(
            (settings.LLM_API_KEY and settings.LLM_API_KEY.strip())
            or ("localhost" in (settings.LLM_BASE_URL or "") or "127.0.0.1" in (settings.LLM_BASE_URL or ""))
        ),
        "notifications": {
            "webhook_configured": bool(settings.NOTIFICATION_WEBHOOK_URL),
            "webhook_masked": _mask_webhook_url(settings.NOTIFICATION_WEBHOOK_URL),
            "webhook_format": settings.NOTIFICATION_WEBHOOK_FORMAT,
            "desktop_enabled": settings.NOTIFICATION_DESKTOP_ENABLED,
            "on_auto_sync": settings.NOTIFICATION_ON_AUTO_SYNC,
        },
        "quote_filters": {
            "min_option_mid": settings.MIN_OPTION_MID,
            "max_relative_spread": settings.MAX_RELATIVE_SPREAD,
        },
        "auto_sync": scheduler_service.get_status(),
        "tickers": settings.tickers,
        "ticker_metadata": settings.ticker_metadata,
    }


_config_lock = Lock()


@router.put("/config/runtime")
def update_runtime_config(req: RuntimeConfigUpdateRequest):
    """
    Updates local thresholds, scoring mode, and private notification settings
    both in-memory and persisted into config/thresholds.local.json. Never exposes or modifies API keys.
    """
    with _config_lock:
        return _save_runtime_config(req)


def _save_runtime_config(req: RuntimeConfigUpdateRequest):
    # Stage validated fields. A failed disk write must not change the active ranking.
    changes = {name.upper(): value for name, value in req.model_dump(exclude_none=True).items()
               if name not in ("clear_webhook_url", "notification_webhook_url")}
    if req.clear_webhook_url:
        changes["NOTIFICATION_WEBHOOK_URL"] = None
    elif req.notification_webhook_url and req.notification_webhook_url.strip():
        changes["NOTIFICATION_WEBHOOK_URL"] = req.notification_webhook_url.strip()
    pending = settings.model_copy(update=changes)

    # Persist to config/thresholds.local.json
    thresholds_file = CONFIG_DIR / "thresholds.local.json"
    t_data = {}
    if thresholds_file.exists():
        try:
            with open(thresholds_file, "r", encoding="utf-8") as f:
                t_data = json.load(f)
        except (OSError, ValueError) as exc:
            raise HTTPException(500, "Cannot read thresholds.local.json. Settings unchanged.") from exc

    # Preserve untouched bundled defaults on upgrades, including when the UI posts the full form.
    previous = {k: dict(v) for k, v in t_data.items()} if MAC_DESKTOP else {}
    t_data.setdefault("score", {})
    t_data["score"]["low_max"] = pending.SCORE_LOW_MAX
    t_data["score"]["high_min"] = pending.SCORE_HIGH_MIN

    t_data.setdefault("iv_rank", {})
    t_data["iv_rank"]["low_max"] = pending.IV_RANK_LOW_MAX
    t_data["iv_rank"]["high_min"] = pending.IV_RANK_HIGH_MIN

    t_data.setdefault("alerts", {})
    t_data["alerts"]["skew_high"] = pending.ALERT_SKEW_HIGH
    t_data["alerts"]["skew_low"] = pending.ALERT_SKEW_LOW
    t_data["alerts"]["iv_high"] = pending.ALERT_IV_HIGH
    t_data["alerts"]["cds_widening_bps"] = pending.ALERT_CDS_WIDENING_BPS
    t_data["alerts"]["liquidity_stress"] = pending.ALERT_LIQUIDITY_STRESS
    t_data["alerts"]["sofr_iorb_bps"] = pending.ALERT_SOFR_IORB_BPS
    t_data["alerts"]["srf_billions"] = pending.ALERT_SRF_BILLIONS

    t_data["scoring"] = {"method": pending.SKEW_SCORE_METHOD}
    t_data["notifications"] = {
        # A preference change must never copy an environment credential to disk.
        "webhook_url": changes.get("NOTIFICATION_WEBHOOK_URL", t_data.get("notifications", {}).get("webhook_url")) or "",
        "webhook_format": pending.NOTIFICATION_WEBHOOK_FORMAT,
        "desktop_enabled": pending.NOTIFICATION_DESKTOP_ENABLED,
        "on_auto_sync": pending.NOTIFICATION_ON_AUTO_SYNC,
    }

    if MAC_DESKTOP:
        prefixes = {"score": "SCORE_", "iv_rank": "IV_RANK_", "alerts": "ALERT_",
                    "scoring": "SKEW_SCORE_", "notifications": "NOTIFICATION_"}
        for section, prefix in prefixes.items():
            for key, value in t_data[section].items():
                field = prefix + key.upper()
                if field in changes and (changes[field] != getattr(settings, field)
                                         or field == "NOTIFICATION_WEBHOOK_URL"):
                    previous.setdefault(section, {})[key] = value
        t_data = previous

    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CONFIG_DIR,
                                         prefix=".thresholds-", delete=False) as f:
            tmp = Path(f.name)
            json.dump(t_data, f, indent=2)
        os.replace(tmp, thresholds_file)
    except OSError as exc:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
        raise HTTPException(500, "Cannot save thresholds.local.json. Settings unchanged.") from exc

    # Publish the matching values together while keeping existing settings references.
    settings.__dict__.update(changes)
    settings.model_fields_set.update(changes)
    return {"updated": True, "config": get_public_config()}
