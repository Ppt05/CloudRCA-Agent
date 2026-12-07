"""Normalized local metric samples and Kubernetes events, with explicit units."""

import json
from pathlib import Path
from typing import Literal, Self
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field, model_validator

from shared.json_input import reject_constant, unique_object
from shared.telemetry import NonBlank


class MetricSample(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    query_key: NonBlank
    service: NonBlank
    resource: Literal["cpu", "memory"]
    unit: Literal["cores", "bytes"]
    timestamp_us: int = Field(ge=0)
    value: float = Field(ge=0)

    @model_validator(mode="after")
    def validate_unit(self) -> Self:
        if self.unit != {"cpu": "cores", "memory": "bytes"}[self.resource]:
            raise ValueError("Metric resource and unit disagree")
        return self

    @property
    def evidence_id(self) -> str:
        return f"ev:metric:{quote(self.query_key, safe='')}@{self.timestamp_us}-{self.timestamp_us + 1}"


class KubernetesEvent(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    uid: NonBlank
    service: NonBlank
    timestamp_us: int = Field(ge=0)
    event_type: Literal["Normal", "Warning"]
    reason: NonBlank

    @property
    def evidence_id(self) -> str:
        return f"ev:k8s:{quote(self.uid, safe='')}"


class SignalSnapshot(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    metrics: list[MetricSample] | None = None
    events: list[KubernetesEvent] | None = None

    @model_validator(mode="after")
    def validate_ids(self) -> Self:
        for records in (self.metrics or [], self.events or []):
            ids = [record.evidence_id for record in records]
            if len(ids) != len(set(ids)):
                raise ValueError("Duplicate signal evidence ID")
        return self


def load_signal_snapshot(path: str | Path) -> SignalSnapshot:
    with Path(path).open(encoding="utf-8-sig") as source:
        return SignalSnapshot.model_validate(json.load(
            source, object_pairs_hook=unique_object, parse_constant=reject_constant,
        ))
