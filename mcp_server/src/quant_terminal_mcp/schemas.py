"""Shared output contract. Domain models discard unlisted fields at every depth."""

from datetime import UTC, datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict

from . import inputs as i
from .client import DELAY, DEMO, Response
from .errors import Failure


class Record(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False, extra="ignore", hide_input_in_errors=True)


class Provenance(Record):
    data_mode: Literal["demo", "observed", "cache"]
    source: str
    endpoint: str
    backend_version: str
    queried_at_utc: datetime
    time_basis: str
    dates: dict[str, i.Day | None]
    method_version: str | None
    estimates: str | None


Request = TypeVar("Request", bound=i.Input)
Data = TypeVar("Data", bound=Record)
Method = Literal["52w_rank", "cross_sectional_percentile"]
Range = Literal["db_rolling_52w", "config_baseline"]
Status = Literal["ok", "partial", "no_data"]


class Envelope(Record, Generic[Request, Data]):
    schema_version: Literal["1.0"] = "1.0"
    tool: str
    status: Status
    request: Request
    data: Data | None
    provenance: Provenance
    units: dict[str, str]
    coverage: dict[str, int | float | bool | None]
    warnings: list[str]
    truncated: bool
    returned_count: int
    total_count: int


class ToolError(Record):
    schema_version: Literal["1.0"] = "1.0"
    status: Literal["error"] = "error"
    error: Failure


REVISION = "Current cache and settings only. Replaced historical revisions cannot be recovered."
MODEL = "Local BSM IV and Delta estimates with put-call parity carry."
BASELINE = "config_baseline uses a configured range. db_rolling_52w uses observed min/max. Cross-sectional scores use same-day peers."


def result(
    request,
    response: Response,
    data,
    *,
    time,
    dates,
    units,
    coverage,
    warnings,
    count=1,
    total=None,
    status="ok",
    source="",
    version=None,
):
    demo = isinstance(request, i.Snapshot) and request.data_mode == "demo"
    cache = isinstance(request, (i.Health, i.Position, i.Valuation))
    if not isinstance(request, (i.Position, i.Valuation)):
        source = ("Synthetic · " + DEMO if demo else DELAY) + source
        estimates = MODEL
    else:
        estimates = None
    if not demo:
        warnings = [*warnings, REVISION]
    prov = Provenance(
        data_mode="demo" if demo else "cache" if cache else "observed",
        source=source,
        endpoint=response.endpoint,
        backend_version=response.version,
        queried_at_utc=datetime.now(UTC),
        time_basis=time,
        dates=dates,
        method_version=version,
        estimates=estimates,
    )
    return dict(
        request=request,
        status=status,
        data=data,
        provenance=prov,
        units=units,
        coverage=coverage,
        warnings=warnings,
        truncated=total is not None and total > count,
        returned_count=count,
        total_count=total if total is not None else count,
    )
