"""Public diagnostics. Never serialize an upstream message or an exception."""

from typing import Literal
from pydantic import BaseModel

ERRORS = {
    "INVALID_INPUT": (False, "Invalid tool arguments.", "Check the tool schema, dates and ranges."),
    "INVALID_CONFIG": (
        False,
        "Invalid connection settings.",
        "Set one local port or one absolute discovery file.",
    ),
    "BACKEND_UNAVAILABLE": (True, "Terminal unavailable.", "Start the local backend and retry."),
    "BACKEND_MISMATCH": (
        False,
        "Unexpected service or version.",
        "Check the port and use a compatible terminal.",
    ),
    "INSTANCE_EXPIRED": (
        True,
        "Desktop record missing, invalid or stale.",
        "Reopen the desktop and check its discovery file.",
    ),
    "TIMEOUT": (True, "Terminal timed out.", "Check backend health or reduce the lookback."),
    "SOURCE_MISMATCH": (
        False,
        "Conflicting source, identity or date.",
        "Check provider mode and snapshot selection.",
    ),
    "INVALID_RESPONSE": (
        False,
        "Unexpected terminal response.",
        "Check terminal version and cached data quality.",
    ),
    "RESPONSE_TOO_LARGE": (
        False,
        "Response exceeds safety limits.",
        "Reduce the window or result limit and check cache size.",
    ),
    "STRATEGY_UNAVAILABLE": (
        False,
        "Strict pricing unavailable.",
        "Check snapshot, expirations, quotes and carry.",
    ),
}


class StrategyDetail(BaseModel):
    http_status: Literal[404, 422]
    code: str
    leg: str | int | None = None
    reason: str | None = None
    option_type: Literal["put", "call"] | None = None


class Failure(BaseModel):
    code: str
    reason: str
    retryable: bool
    suggestion: str
    detail: StrategyDetail | None = None


class Fault(Exception):
    def __init__(self, code: str, detail: StrategyDetail | None = None):
        super().__init__(code)
        retry, reason, action = ERRORS[code]
        self.error = Failure(code=code, reason=reason, retryable=retry, suggestion=action, detail=detail)


def require(condition, code="INVALID_RESPONSE"):
    if not condition:
        raise Fault(code)
