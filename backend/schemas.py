"""API input validation independent of FastAPI and database connectivity."""

import json
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, model_validator

from shared.logs import LogRecord
from shared.signals import SignalSnapshot
from shared.telemetry import JaegerSnapshot, NonBlank
from shared.trace_stats import _validate_window


class IncidentInput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    description: NonBlank = Field(max_length=2000)
    service: NonBlank | None = None


class SnapshotAnalysisInput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    data_origin: Literal["synthetic", "user_provided_snapshot", "gke_capture"]
    window: list[int] = Field(min_length=2, max_length=2)
    baseline: list[int] | None = Field(default=None, min_length=2, max_length=2)
    snapshot: JaegerSnapshot
    logs: list[LogRecord] | None = None
    signals: SignalSnapshot | None = None
    mode: Literal["snapshot", "record", "replay"] = "snapshot"
    replay_of: str | None = None
    # full_routed (the method): an LLM router picks each step. full (fixed agent order) is kept only so that
    # replays of older recorded Full investigations still work; the UI never sends it. Replay reuses the
    # method of the recorded investigation, whatever is sent here.
    method: Literal["full", "full_routed"] = "full_routed"

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        if self.mode == "replay":
            from uuid import UUID
            if self.replay_of is None:
                raise ValueError("Replay requires a recorded investigation")
            UUID(self.replay_of)
        elif self.replay_of is not None:
            raise ValueError("replay_of is only supported in replay mode")
        _validate_window(tuple(self.window))
        if self.baseline is not None:
            _validate_window(tuple(self.baseline))
            if self.baseline[1] > self.window[0]:
                raise ValueError("Baseline must end before or at W")
        ids = [log.evidence_id for log in self.logs or []]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate log evidence ID")
        try:
            json.dumps(self.model_dump(), allow_nan=False)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("Snapshot input must contain finite JSON data") from None
        return self


class LiveAnalysisInput(BaseModel):
    """Capture W/B from the configured GKE stores at run time; the capture is then frozen as the input."""
    model_config = ConfigDict(strict=True, extra="forbid")

    source: Literal["gke_live"]
    window: list[int] = Field(min_length=2, max_length=2)
    baseline: list[int] | None = Field(default=None, min_length=2, max_length=2)
    mode: Literal["snapshot", "record", "replay"] = "snapshot"
    replay_of: str | None = None
    # full_routed (the method): an LLM router picks each step. full (fixed agent order) is kept only so that
    # replays of older recorded Full investigations still work; the UI never sends it. Replay reuses the
    # method of the recorded investigation, whatever is sent here.
    method: Literal["full", "full_routed"] = "full_routed"

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        if self.mode == "replay":
            from uuid import UUID
            if self.replay_of is None:
                raise ValueError("Replay requires a recorded investigation")
            UUID(self.replay_of)
        elif self.replay_of is not None:
            raise ValueError("replay_of is only supported in replay mode")
        _validate_window(tuple(self.window))
        if self.window[1] - self.window[0] > 7_200_000_000:
            raise ValueError("W must not exceed two hours")
        if self.baseline is not None:
            _validate_window(tuple(self.baseline))
            if self.baseline[1] > self.window[0]:
                raise ValueError("Baseline must end before or at W")
        return self


class ExperimentCaseInput(BaseModel):
    """Re-run a frozen experiment snapshot (datasets/snapshots/<case>/request.json) from the UI. The worker loads
    the label-redacted snapshot server-side; the answer label never goes into the input or to the agents."""
    model_config = ConfigDict(strict=True, extra="forbid")

    source: Literal["experiment_case"]
    case: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    mode: Literal["snapshot", "record", "replay"] = "snapshot"
    replay_of: str | None = None
    method: Literal["full", "full_routed"] = "full_routed"

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        if self.mode == "replay":
            from uuid import UUID
            if self.replay_of is None:
                raise ValueError("Replay requires a recorded investigation")
            UUID(self.replay_of)
        elif self.replay_of is not None:
            raise ValueError("replay_of is only supported in replay mode")
        return self


def _request_kind(value) -> str:
    if isinstance(value, ExperimentCaseInput) or isinstance(value, dict) and value.get("source") == "experiment_case":
        return "case"
    return "live" if isinstance(value, dict) and "source" in value or isinstance(value, LiveAnalysisInput) else "snapshot"


# A body with "source" is a live or experiment-case request; otherwise it is a snapshot. Errors then name one model only.
AnalysisRequest = Annotated[
    Annotated[SnapshotAnalysisInput, Tag("snapshot")] | Annotated[LiveAnalysisInput, Tag("live")]
    | Annotated[ExperimentCaseInput, Tag("case")],
    Discriminator(_request_kind),
]
