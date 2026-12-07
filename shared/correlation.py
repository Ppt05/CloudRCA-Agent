"""Offline log/span correlation and observed self-time, without causal conclusions."""

from graphlib import CycleError, TopologicalSorter

from shared.logs import LogRecord
from shared.redaction import redact_evidence
from shared.service_graph import build_service_graph, trace_parent_links
from shared.telemetry import JaegerSnapshot
from shared.trace_stats import analyze_snapshot, nearest_rank_p95

# A child may end up to this far outside its parent's interval because pod clocks drift
# (observed ~0.2 ms median, ~10 ms max on depgraph-lab). Beyond it, only that parent's
# self-time is dropped; the service itself stays rankable.
SKEW_TOLERANCE_US = 15_000


def _pod_name(process) -> str | None:
    tags = process.model_extra.get("tags")
    if not isinstance(tags, list):
        return None
    names = {tag["value"] for tag in tags if isinstance(tag, dict)
             and tag.get("key") == "k8s.pod.name" and tag.get("type") == "string"
             and isinstance(tag.get("value"), str) and tag["value"].strip()}
    return next(iter(names)) if len(names) == 1 else None


def compute_self_times(snapshot: JaegerSnapshot) -> dict:
    rows, gaps = [], []
    for trace in sorted(snapshot.data, key=lambda item: item.trace_id):
        spans = {span.span_id: span for span in trace.spans}
        links, parent_gaps = trace_parent_links(trace)
        parents = {span_id: [] for span_id in spans}
        children = {span_id: [] for span_id in spans}
        for parent, child in links:
            parents[child].append(parent)
            children[parent].append(child)
        cyclic = False
        try:
            TopologicalSorter(parents).prepare()
        except CycleError:
            cyclic = True
            gaps.append({"trace_id": trace.trace_id, "reason": "cyclic_span_parentage"})
        self_parents = {gap["span_id"] for gap in parent_gaps if gap["reason"] == "self_parent"}
        for span_id, span in sorted(spans.items()):
            start, end = span.start_time, span.start_time + span.duration
            intervals = []
            invalid_reason = ("cyclic_span_parentage" if cyclic else
                              "self_parent" if span_id in self_parents else None)
            for child_id in children[span_id]:
                child = spans[child_id]
                child_end = child.start_time + child.duration
                excess = max(0, start - child.start_time, child_end - end)
                # Up to SKEW_TOLERANCE_US is treated as clock skew between pods: clamp, no gap.
                if excess > SKEW_TOLERANCE_US:
                    invalid_reason = invalid_reason or "child_outside_parent_interval"
                    gaps.append({"trace_id": trace.trace_id, "span_id": span_id, "child_span_id": child_id,
                                 "reason": "child_outside_parent_interval", "excess_us": excess})
                intervals.append((max(start, child.start_time), min(end, child_end)))
            covered, cursor = 0, start
            for begin, finish in sorted(intervals):
                covered += max(0, finish - max(begin, cursor))
                cursor = max(cursor, finish)
            rows.append({
                "evidence_id": f"ev:span:{trace.trace_id}/{span_id}",
                "trace_id": trace.trace_id, "span_id": span_id,
                "service": trace.processes[span.process_id].service_name,
                "start_time_us": start, "duration_us": span.duration,
                "self_time_us": None if invalid_reason else span.duration - covered,
                "self_time_invalid_reason": invalid_reason,
                "child_evidence_ids": [f"ev:span:{trace.trace_id}/{child}" for child in children[span_id]],
            })
    return {"spans": rows, "gaps": gaps, "coverage": "observed_children_only"}


def correlate_logs(snapshot: JaegerSnapshot, logs: list[LogRecord]) -> dict:
    spans = {}
    roots = {}
    for trace in snapshot.data:
        local = {span.span_id: span for span in trace.spans}
        links, gaps = trace_parent_links(trace)
        parents = {span_id: [] for span_id in local}
        for parent, child in links:
            parents[child].append(parent)
        cyclic = False
        try:
            TopologicalSorter(parents).prepare()
        except CycleError:
            cyclic = True
        for span in trace.spans:
            process = trace.processes[span.process_id]
            spans[(trace.trace_id, span.span_id)] = (span, process.service_name, _pod_name(process))
        services = {process.service_name for process in trace.processes.values()}
        for service in services:
            members = {span.span_id for span in trace.spans
                       if trace.processes[span.process_id].service_name == service}
            internal_children = {child for parent, child in links if parent in members and child in members}
            unknown = cyclic or any(gap["span_id"] in members for gap in gaps)
            candidates = sorted(members - internal_children)
            reason = "incomplete_service_parentage" if unknown else "ambiguous_service_root"
            roots[(trace.trace_id, service)] = (candidates if not unknown else [], reason)
    matches, unmatched = [], {}
    seen = set()
    for log in sorted(logs, key=lambda item: item.evidence_id):
        if log.evidence_id in seen:
            raise ValueError("Duplicate log index/doc_id in snapshot")
        seen.add(log.evidence_id)
        targets, level, reason = [], None, None
        if log.trace_id is not None and log.span_id is not None:
            key = (log.trace_id, log.span_id)
            if key not in spans:
                reason = "span_not_found"
            elif spans[key][1] != log.service:
                reason = "service_mismatch"
            else:
                targets, level = [key], "L1"
        elif log.trace_id is not None:
            candidates, reason = roots.get((log.trace_id, log.service), ([], "trace_or_service_not_found"))
            if len(candidates) == 1:
                targets, level = [(log.trace_id, candidates[0])], "L2"
        elif log.span_id is not None:
            reason = "span_id_without_trace_id"
        elif log.pod is None:
            reason = "missing_pod_for_time_match"
        else:
            targets = sorted(key for key, (span, service, pod) in spans.items()
                             if service == log.service and pod == log.pod
                             and span.start_time - 2000000 <= log.timestamp_us
                             <= span.start_time + span.duration + 2000000)
            level = "L3" if targets else None
            reason = "no_service_pod_time_match"
        if level:
            matches.append({
                "log_evidence_id": log.evidence_id, "level": level,
                "confidence": {"L1": "high", "L2": "medium", "L3": "low"}[level],
                "basis": "time_only_hint" if level == "L3" else "explicit_ids",
                "span_evidence_ids": [f"ev:span:{trace_id}/{span_id}" for trace_id, span_id in targets],
            })
        else:
            unmatched.setdefault(log.service, []).append({"log_evidence_id": log.evidence_id, "reason": reason})
    return {"matches": matches, "unmatched_by_service": dict(sorted(unmatched.items()))}


def correlate_snapshot(snapshot: JaegerSnapshot, window: tuple[int, int],
                       baseline: tuple[int, int] | None = None,
                       logs: list[LogRecord] | None = None) -> dict:
    statistics = analyze_snapshot(snapshot, window, baseline)
    graph = build_service_graph(snapshot)
    self_times = compute_self_times(snapshot)

    def scope(timestamp):
        if window[0] <= timestamp < window[1]:
            return "W"
        if baseline is not None and baseline[0] <= timestamp < baseline[1]:
            return "B"
        return "context"

    selected_logs = [log for log in (logs or []) if scope(log.timestamp_us) != "context"]
    joined = correlate_logs(snapshot, selected_logs)
    evidence = {row["evidence_id"]: {**row, "source": "jaeger_snapshot", "scope": scope(row["start_time_us"])}
                for row in self_times["spans"]}
    for trace in snapshot.data:
        for span in trace.spans:
            evidence[f"ev:span:{trace.trace_id}/{span.span_id}"].update(
                operation_name=span.operation_name, tags=span.model_extra.get("tags"),
                process_tags=trace.processes[span.process_id].model_extra.get("tags"))
    for log in selected_logs:
        evidence[log.evidence_id] = {
            "source": "normalized_log_snapshot", "index": log.index, "doc_id": log.doc_id,
            "timestamp_us": log.timestamp_us, "scope": scope(log.timestamp_us),
            "service": log.service, "pod": log.pod, "trace_id": log.trace_id,
            "span_id": log.span_id, "severity": log.severity,
            "body": log.body, "exception_type": log.exception_type,
        }
    evidence = {eid: redact_evidence(record) for eid, record in evidence.items()}
    summary = {}
    for label in ("W", "B"):
        if label == "B" and baseline is None:
            summary[label] = None
            continue
        groups = {}
        for row in self_times["spans"]:
            if scope(row["start_time_us"]) == label:
                groups.setdefault(row["service"], []).append(row)
        summary[label] = [{
            "service": service, "span_count": len(rows),
            "valid_self_time_count": sum(row["self_time_us"] is not None for row in rows),
            "p95_self_time_us": nearest_rank_p95([row["self_time_us"] for row in rows if row["self_time_us"] is not None]),
            "evidence_ids": [row["evidence_id"] for row in rows],
        } for service, rows in sorted(groups.items())]
    gaps = [*graph["gaps"], *self_times["gaps"],
            {"reason": "metrics_not_provided"}, {"reason": "kubernetes_events_not_provided"}]
    if logs is None:
        gaps.append({"reason": "logs_not_provided"})
    elif not selected_logs:
        gaps.append({"reason": "no_logs_in_windows"})
    if not any(scope(row["start_time_us"]) == "W" for row in self_times["spans"]):
        gaps.append({"reason": "no_spans_in_analysis_window"})
    if baseline is None:
        gaps.append({"reason": "baseline_not_provided"})
    for service, entries in joined["unmatched_by_service"].items():
        gaps.extend({"service": service, **entry} for entry in entries)
    return {
        "kind": "offline_correlation", "status": "partial" if gaps else "ok",
        "statistics": statistics, "graph": {"scope": "whole_snapshot_context", **graph},
        "self_time": {"duration_unit": "microseconds", "coverage": self_times["coverage"], "statistics": summary},
        "logs": {"source_status": "not_provided" if logs is None else "provided",
                 "selected_count": len(selected_logs), "outside_window_count": len(logs or []) - len(selected_logs),
                 **joined},
        "evidence": dict(sorted(evidence.items())), "gaps": gaps,
    }
