"""Capture a read-only telemetry snapshot from the cluster's stores.

Jaeger, OpenSearch, Prometheus and Kubernetes events are normalized into the
existing SnapshotAnalysisInput shape. A store that cannot be reached becomes a
null source plus a gap; it never aborts the capture. Store URLs and queries
come only from the capture config file, never from API callers.
"""

import json
import math
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from shared.telemetry import span_tags_have_error

REDACTED_LABEL = "[REDACTED_LABEL]"
TRACE_CAP = 500
LOG_CAP = 5000
BYTE_CAP = 10_000_000
TIMEOUT_S = 20.0
_TRACE_ID = re.compile(r"^(?:[0-9a-f]{16}|[0-9a-f]{32})$")
_SPAN_ID = re.compile(r"^[0-9a-f]{16}$")
_UNITS = {"cpu": "cores", "memory": "bytes"}
LOG_FIELDS = ("timestamp", "service", "severity", "body", "trace_id", "span_id", "pod")


class CaptureConfig(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    jaeger_url: str
    opensearch_url: str | None = None
    opensearch_index: str = "otel-logs-*"
    log_fields: dict[str, str] = Field(default_factory=dict)
    prometheus_url: str | None = None
    # PromQL; the literal text {namespace} is replaced by the namespace.
    metric_queries: dict[Literal["cpu", "memory"], str] = Field(default_factory=dict)
    metric_service_label: str = "service"
    namespace: str = "depgraph-lab"
    kube_context: str
    event_service_rule: Literal["name_prefix"] = "name_prefix"
    label_strings: list[str] = Field(default_factory=list)


def load_capture_config(path: str | Path) -> CaptureConfig:
    with Path(path).open(encoding="utf-8-sig") as source:
        return CaptureConfig.model_validate(json.load(source))


def _to_us(value: Any) -> int | None:
    """ISO-8601 strings, or epoch milliseconds as numbers, to Unix microseconds."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return int(round(value * 1000))
    if isinstance(value, str):
        text = value.strip().replace("Z", "+00:00")
        match = re.match(r"^(.*T\d\d:\d\d:\d\d)(?:\.(\d+))?([+-]\d\d:\d\d)?$", text)
        if not match:
            return None
        base = datetime.fromisoformat(match[1] + (match[3] or "+00:00"))
        fraction = (match[2] or "0")[:6].ljust(6, "0")
        return int(base.timestamp()) * 1_000_000 + int(fraction)
    return None


def _trace_start(trace: dict) -> int:
    return min(span["startTime"] for span in trace["spans"])


def _trace_has_error(trace: dict) -> bool:
    try:
        return any(span_tags_have_error(span.get("tags")) for span in trace["spans"])
    except ValueError:
        return False


def _bool_error_tags(trace: dict) -> None:
    """Envoy (the demo's frontend-proxy) writes the Jaeger error tag as the string "true"/"false" while OTel SDKs
    write a bool. Convert exactly that form at capture time so analysis can keep rejecting any other shape."""
    for span in trace["spans"]:
        for tag in span.get("tags") or []:
            if (isinstance(tag, dict) and tag.get("key") == "error" and tag.get("type") == "string"
                    and tag.get("value") in ("true", "false")):
                tag.update(type="bool", value=tag["value"] == "true")


def normalize_jaeger(responses: list[dict], window: tuple[int, int], baseline: tuple[int, int] | None,
                     cap: int = TRACE_CAP) -> tuple[dict, dict]:
    """Merge Jaeger responses; a trace belongs to the window holding its first span and is kept whole."""
    merged: dict[str, dict] = {}
    for response in responses:
        for trace in response.get("data") or []:
            if not trace.get("spans"):
                continue
            _bool_error_tags(trace)
            current = merged.get(trace["traceID"])
            if current is None or len(trace["spans"]) > len(current["spans"]):
                merged[trace["traceID"]] = trace
    windows = {"W": window, "B": baseline}
    buckets: dict[str, list[dict]] = {"W": [], "B": []}
    for trace in merged.values():
        start = _trace_start(trace)
        for name, bounds in windows.items():
            if bounds and bounds[0] <= start < bounds[1]:
                buckets[name].append(trace)
    data, stats = [], {}
    for name, traces in buckets.items():
        traces.sort(key=lambda t: (not _trace_has_error(t), _trace_start(t), t["traceID"]))
        kept = traces[:cap]
        stats[name] = {"seen": len(traces), "kept": len(kept)}
        data.extend(kept)
    return {"data": data}, stats


def _dotted(source: Any, path: str | None) -> Any:
    """Resolve a dotted path; keys may themselves contain dots (OpenSearch SS4O resource attributes)."""
    if not path or not isinstance(source, dict):
        return None
    parts = path.split(".")
    for cut in range(len(parts), 0, -1):
        key = ".".join(parts[:cut])
        if key in source:
            if cut == len(parts):
                return source[key]
            found = _dotted(source[key], ".".join(parts[cut:]))
            if found is not None:
                return found
    return None


def _text(value: Any) -> str | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = str(value)
    return value if isinstance(value, str) and value.strip() else None


def normalize_opensearch(hits: list[dict], config: CaptureConfig, cap: int = LOG_CAP) -> tuple[list[dict], bool]:
    records, seen = [], set()
    for hit in hits:
        source = hit.get("_source") or {}
        timestamp = _to_us(_dotted(source, config.log_fields.get("timestamp", "@timestamp")))
        service = _text(_dotted(source, config.log_fields.get("service")))
        index, doc_id = _text(hit.get("_index")), _text(hit.get("_id"))
        if timestamp is None or timestamp < 0 or not service or not index or not doc_id or (index, doc_id) in seen:
            continue
        body = _dotted(source, config.log_fields.get("body", "body"))
        record = {"index": index, "doc_id": doc_id, "timestamp_us": timestamp, "service": service,
                  "body": body if isinstance(body, str) else json.dumps(body) if body is not None else ""}
        for key in ("pod", "severity"):
            value = _text(_dotted(source, config.log_fields.get(key)))
            if value:
                record[key] = value
        for key, pattern in (("trace_id", _TRACE_ID), ("span_id", _SPAN_ID)):
            value = _text(_dotted(source, config.log_fields.get(key)))
            if value and pattern.match(value.lower()) and int(value, 16):
                record[key] = value.lower()
        seen.add((index, doc_id))
        records.append(record)
    records.sort(key=lambda r: (r["timestamp_us"], r["index"], r["doc_id"]))
    return records[:cap], len(records) > cap


def normalize_prometheus(matrix: list[dict], resource: Literal["cpu", "memory"], config: CaptureConfig) -> list[dict]:
    totals: dict[tuple[str, int], float] = {}
    for series in matrix:
        service = _text((series.get("metric") or {}).get(config.metric_service_label))
        if not service:
            continue
        for timestamp, raw in series.get("values") or []:
            try:
                value = float(raw)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(value) or value < 0:
                continue
            key = (service, int(round(float(timestamp) * 1_000_000)))
            totals[key] = totals.get(key, 0.0) + value
    return [{"query_key": f"{resource}:{service}", "service": service, "resource": resource,
             "unit": _UNITS[resource], "timestamp_us": timestamp, "value": value}
            for (service, timestamp), value in sorted(totals.items())]


def normalize_events(event_list: dict, services: set[str]) -> list[dict]:
    by_length = sorted(services, key=len, reverse=True)
    events, seen = [], set()
    for item in event_list.get("items") or []:
        uid = _text((item.get("metadata") or {}).get("uid"))
        name = (item.get("involvedObject") or {}).get("name") or ""
        timestamp = _to_us(item.get("lastTimestamp") or item.get("eventTime")
                           or (item.get("metadata") or {}).get("creationTimestamp"))
        reason, kind = _text(item.get("reason")), item.get("type")
        service = next((s for s in by_length if name == s or name.startswith(s + "-")), None)
        if not uid or uid in seen or service is None or timestamp is None or not reason \
                or kind not in ("Normal", "Warning"):
            continue
        seen.add(uid)
        events.append({"uid": uid, "service": service, "timestamp_us": timestamp, "event_type": kind,
                       "reason": reason})
    return sorted(events, key=lambda e: (e["timestamp_us"], e["uid"]))


def scrub_labels(value: Any, strings: list[str]) -> tuple[Any, list[str]]:
    """Remove feature_flag.* tags/fields and replace answer-revealing strings, case-insensitively."""
    found: set[str] = set()
    patterns = [(s, re.compile(re.escape(s), re.IGNORECASE)) for s in sorted(strings, key=len, reverse=True) if s]

    def flag_key(key: Any) -> bool:
        return isinstance(key, str) and key.lower().startswith("feature_flag")

    def walk(item: Any) -> Any:
        if isinstance(item, str):
            for original, pattern in patterns:
                if pattern.search(item):
                    found.add(original)
                    item = pattern.sub(REDACTED_LABEL, item)
            return item
        if isinstance(item, list):
            return [walk(child) for child in item if not (isinstance(child, dict) and flag_key(child.get("key")))]
        if isinstance(item, dict):
            return {key: walk(child) for key, child in item.items() if not flag_key(key)}
        return item

    scrubbed = walk(value)
    return scrubbed, [s for s in strings if s in found]


def _jaeger(config: CaptureConfig, client: httpx.Client, window, baseline) -> tuple[dict, dict, list[str]]:
    """Per service and window: the latest traces plus, separately, error traces (Jaeger returns newest first)."""
    services = client.get(f"{config.jaeger_url}/api/services", timeout=TIMEOUT_S)
    services.raise_for_status()
    responses, gaps = [], []
    for name, bounds in (("W", window), ("B", baseline)):
        if bounds is None:
            continue
        for service in services.json().get("data") or []:
            for extra in ({}, {"tags": json.dumps({"error": "true"})}):
                response = client.get(f"{config.jaeger_url}/api/traces", timeout=TIMEOUT_S, params={
                    "service": service, "start": bounds[0], "end": bounds[1], "limit": TRACE_CAP, **extra})
                response.raise_for_status()
                body = response.json()
                if body.get("errors"):
                    raise ValueError("jaeger_response_errors")
                if len(body.get("data") or []) >= TRACE_CAP and f"jaeger_limit_reached:{name}" not in gaps:
                    gaps.append(f"jaeger_limit_reached:{name}")
                responses.append(body)
    snapshot, sampling = normalize_jaeger(responses, window, baseline)
    return snapshot, sampling, gaps


LOG_SLICES = 10
W_LOG_SHARE = 0.7


def _opensearch_range(config: CaptureConfig, client: httpx.Client, start: int, end: int, limit: int) -> tuple[list[dict], bool]:
    """Oldest-first page through [start, end) until `limit` hits; returns (hits, more_available)."""
    field = config.log_fields.get("timestamp", "@timestamp")
    sort = [{field: "asc"}, {"_id": "asc"}]
    hits: list[dict] = []
    query = {"size": min(1000, limit), "sort": sort,
             "query": {"range": {field: {"gte": start // 1000, "lt": -(-end // 1000), "format": "epoch_millis"}}}}
    while len(hits) < limit:
        query["size"] = min(1000, limit - len(hits))
        response = client.post(f"{config.opensearch_url}/{config.opensearch_index}/_search", json=query, timeout=TIMEOUT_S)
        if response.status_code == 400 and len(query["sort"]) == 2:
            # Some versions refuse sorting on _id; fall back to timestamp-only paging (duplicates are de-duplicated).
            query["sort"] = sort[:1]
            continue
        response.raise_for_status()
        page = response.json()["hits"]["hits"]
        hits.extend(page)
        if len(page) < query["size"]:
            return hits, False
        query["search_after"] = page[-1]["sort"]
    return hits, True


def _opensearch(config: CaptureConfig, client: httpx.Client, window, baseline) -> tuple[list[dict], bool]:
    """Logs for W and B, each split into equal time slices with their own cap, so a busy B or
    an early burst cannot crowd the rest of W out of the LOG_CAP budget."""
    budgets = [(window, int(LOG_CAP * (W_LOG_SHARE if baseline else 1)))]
    if baseline:
        budgets.append((baseline, LOG_CAP - budgets[0][1]))
    hits, truncated = [], False
    for (start, end), budget in budgets:
        step = (end - start) / LOG_SLICES
        for index in range(LOG_SLICES):
            low, high = start + round(index * step), start + round((index + 1) * step)
            page, more = _opensearch_range(config, client, low, high, budget // LOG_SLICES)
            hits.extend(page)
            truncated |= more
    records, over = normalize_opensearch(hits, config)
    inside = [r for r in records if any(b and b[0] <= r["timestamp_us"] < b[1] for b in (window, baseline))]
    return inside, truncated or over


def _prometheus(config: CaptureConfig, client: httpx.Client, start: int, end: int) -> list[dict]:
    samples = []
    for resource, query in sorted(config.metric_queries.items()):
        response = client.get(f"{config.prometheus_url}/api/v1/query_range", timeout=TIMEOUT_S, params={
            "query": query.replace("{namespace}", config.namespace), "start": start / 1e6, "end": end / 1e6,
            "step": "15s"})
        response.raise_for_status()
        body = response.json()
        if body.get("status") != "success":
            raise ValueError("prometheus_query_failed")
        samples.extend(s for s in normalize_prometheus(body["data"]["result"], resource, config)
                       if start <= s["timestamp_us"] < end)
    return samples


def capture(config: CaptureConfig, window: tuple[int, int], baseline: tuple[int, int] | None, *,
            client: httpx.Client, kubectl: Callable[[list[str]], str]) -> dict:
    gaps: list[str] = []
    start, end = (baseline or window)[0], window[1]
    snapshot, sampling = {"data": []}, {"W": {"seen": 0, "kept": 0}, "B": {"seen": 0, "kept": 0}}
    try:
        snapshot, sampling, jaeger_gaps = _jaeger(config, client, window, baseline)
        gaps.extend(jaeger_gaps)
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        gaps.append("source_unavailable:jaeger")
    for name, bounds in (("W", window), ("B", baseline)):
        if bounds and sampling[name]["seen"] > sampling[name]["kept"]:
            gaps.append(f"traces_sampled:{name}")

    logs = None
    if config.opensearch_url:
        try:
            logs, truncated = _opensearch(config, client, window, baseline)
            if truncated:
                gaps.append("logs_truncated")
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            gaps.append("source_unavailable:opensearch")
    else:
        gaps.append("source_not_configured:opensearch")

    metrics = None
    if config.prometheus_url and config.metric_queries:
        try:
            metrics = _prometheus(config, client, start, end)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            gaps.append("source_unavailable:prometheus")
    else:
        gaps.append("source_not_configured:prometheus")

    events = None
    try:
        services = {trace["processes"][span["processID"]]["serviceName"]
                    for trace in snapshot["data"] for span in trace["spans"]}
        services |= {r["service"] for r in logs or []} | {m["service"] for m in metrics or []}
        raw = kubectl(["--context", config.kube_context, "-n", config.namespace, "get", "events", "-o", "json"])
        events = [e for e in normalize_events(json.loads(raw), services) if start <= e["timestamp_us"] < end]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        gaps.append("source_unavailable:kubernetes")

    signals = None if metrics is None and events is None else {"metrics": metrics, "events": events}
    payload = {"data_origin": "gke_capture", "window": list(window),
               "baseline": list(baseline) if baseline else None,
               "snapshot": snapshot, "logs": logs, "signals": signals}
    payload, redacted = scrub_labels(payload, config.label_strings)

    if len(json.dumps(payload)) > BYTE_CAP:
        _shrink(payload, window)
        gaps.append("capture_truncated_bytes")

    manifest = {
        "window": list(window), "baseline": list(baseline) if baseline else None,
        "counts": {"traces": len(payload["snapshot"]["data"]), "logs": None if logs is None else len(payload["logs"]),
                   "metrics": None if metrics is None else len(metrics),
                   "events": None if events is None else len(events)},
        "sampling": sampling, "gaps": gaps, "redacted_strings": redacted,
    }
    return {"payload": payload, "manifest": manifest, "gaps": gaps}


def _shrink(payload: dict, window: tuple[int, int]) -> None:
    """Drop non-error W traces (latest first), then B traces, then logs, until under the byte cap.
    Sizes are measured once per item, so this stays linear in the payload."""
    size = len(json.dumps(payload))
    data = payload["snapshot"]["data"]
    in_w = lambda t: window[0] <= _trace_start(t) < window[1]
    candidates = sorted((t for t in data if in_w(t) and not _trace_has_error(t)), key=_trace_start, reverse=True)
    candidates += sorted((t for t in data if not in_w(t)), key=_trace_start)
    dropped = set()
    for trace in candidates:
        if size <= BYTE_CAP:
            break
        size -= len(json.dumps(trace)) + 1
        dropped.add(id(trace))
    payload["snapshot"]["data"] = [t for t in data if id(t) not in dropped]
    logs = payload.get("logs") or []
    cut = 0
    while cut < len(logs) and size > BYTE_CAP:  # oldest first: baseline logs go before W logs
        size -= len(json.dumps(logs[cut])) + 1
        cut += 1
    if cut:
        del logs[:cut]
