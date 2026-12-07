"""Validated subset of Jaeger query JSON; unmodelled fields are preserved."""

from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    model_validator,
)


def _nonzero_id(value: str) -> str:
    if int(value, 16) == 0:
        raise ValueError("Telemetry IDs must not be all zero")
    return value


TraceId = Annotated[
    str,
    StringConstraints(pattern=r"^(?:[0-9a-f]{16}|[0-9a-f]{32})$"),
    AfterValidator(_nonzero_id),
]
SpanId = Annotated[
    str,
    StringConstraints(pattern=r"^[0-9a-f]{16}$"),
    AfterValidator(_nonzero_id),
]
NonBlank = Annotated[str, StringConstraints(pattern=r"\S")]


def span_tags_have_error(tags) -> bool:
    if tags is None:
        return False
    if not isinstance(tags, list):
        raise ValueError("Span tags must be a list or null")
    error = False
    for tag in tags:
        if not isinstance(tag, dict) or not isinstance(tag.get("key"), str):
            raise ValueError("Span tags must contain objects with string keys")
        if tag["key"] == "error":
            if tag.get("type") != "bool" or type(tag.get("value")) is not bool:
                raise ValueError("Jaeger error tags require type bool and a boolean value")
            error |= tag["value"]
        elif tag["key"] == "otel.status_code":
            if (tag.get("type") != "string"
                    or tag.get("value") not in ("UNSET", "OK", "ERROR")):
                raise ValueError("otel.status_code tags require string UNSET, OK or ERROR")
            error |= tag["value"] == "ERROR"
    return error


class JaegerProcess(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")

    service_name: NonBlank = Field(alias="serviceName")


class JaegerReference(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")

    ref_type: NonBlank = Field(alias="refType")
    trace_id: TraceId = Field(alias="traceID")
    span_id: SpanId = Field(alias="spanID")


class JaegerSpan(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")

    trace_id: TraceId = Field(alias="traceID")
    span_id: SpanId = Field(alias="spanID")
    operation_name: NonBlank = Field(alias="operationName")
    process_id: NonBlank = Field(alias="processID")
    start_time: int = Field(alias="startTime", ge=0)
    duration: int = Field(ge=0)
    references: list[JaegerReference] | None = None

    @model_validator(mode="after")
    def validate_calculation_tags(self) -> Self:
        span_tags_have_error(self.model_extra.get("tags"))
        return self


class JaegerTrace(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")

    trace_id: TraceId = Field(alias="traceID")
    spans: list[JaegerSpan] = Field(min_length=1)
    processes: dict[str, JaegerProcess]

    @model_validator(mode="after")
    def validate_spans(self) -> Self:
        span_ids = set()
        for span in self.spans:
            if span.trace_id != self.trace_id:
                raise ValueError("Span traceID does not match its containing trace")
            if span.span_id in span_ids:
                raise ValueError("Duplicate spanID within a trace")
            if span.process_id not in self.processes:
                raise ValueError("Span processID has no matching process")
            span_ids.add(span.span_id)
        return self


class JaegerSnapshot(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")

    data: list[JaegerTrace]
    errors: list[JsonValue] | None = None

    @model_validator(mode="after")
    def validate_response(self) -> Self:
        if self.errors:
            raise ValueError("Jaeger response contains errors; completeness is unknown")
        trace_ids = [trace.trace_id for trace in self.data]
        if len(trace_ids) != len(set(trace_ids)):
            raise ValueError("Duplicate traceID in snapshot")
        return self
