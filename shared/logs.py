"""Read normalized local log NDJSON; this is not a live OpenSearch adapter."""

import json
from pathlib import Path
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field

from shared.json_input import reject_constant, unique_object
from shared.telemetry import NonBlank, SpanId, TraceId


class LogRecord(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")

    index: NonBlank
    doc_id: NonBlank
    timestamp_us: int = Field(ge=0)
    service: NonBlank
    body: str
    pod: NonBlank | None = None
    trace_id: TraceId | None = None
    span_id: SpanId | None = None
    severity: NonBlank | None = None
    exception_type: NonBlank | None = None

    @property
    def evidence_id(self) -> str:
        return f"ev:log:{quote(self.index, safe='')}/{quote(self.doc_id, safe='')}"


def load_log_snapshot(path: str | Path) -> list[LogRecord]:
    records = []
    seen = set()
    with Path(path).open(encoding="utf-8-sig") as source:
        for line in source:
            if not line.strip():
                continue
            record = LogRecord.model_validate(json.loads(
                line, object_pairs_hook=unique_object, parse_constant=reject_constant,
            ))
            if record.evidence_id in seen:
                raise ValueError("Duplicate log index/doc_id in snapshot")
            seen.add(record.evidence_id)
            records.append(record)
    return records
