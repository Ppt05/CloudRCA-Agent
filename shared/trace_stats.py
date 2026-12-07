"""Windowed span statistics and B0 only; neither establishes a root cause."""

from shared.telemetry import JaegerSnapshot, JaegerSpan, span_tags_have_error


# PLAN 10.2 excludes flagd and the load generator. OTel Demo docs name it load-generator;
# older releases used loadgenerator. Confirm against the pinned chart (see docs/PLAN.md D-05).
EXCLUDED_SERVICES = frozenset({"flagd", "flagd-ui", "loadgenerator", "load-generator"})


def _validate_window(window: tuple[int, int]) -> None:
    if (len(window) != 2 or any(type(value) is not int for value in window)
            or not 0 <= window[0] < window[1]):
        raise ValueError("Windows require integer microseconds with 0 <= start < end")


def _is_error(span: JaegerSpan) -> bool:
    return span_tags_have_error(span.model_extra.get("tags"))


def nearest_rank_p95(values: list[int]) -> int | None:
    if not values:
        return None
    return sorted(values)[(95 * len(values) + 99) // 100 - 1]


def _statistics(spans: list[JaegerSpan], service: str) -> dict:
    errors = [
        {"trace_id": span.trace_id, "span_id": span.span_id}
        for span in sorted(spans, key=lambda item: (item.trace_id, item.span_id))
        if _is_error(span)
    ]
    count = len(spans)
    return {
        "service": service,
        "span_count": count,
        "error_span_count": len(errors),
        "error_rate": len(errors) / count if count else None,
        "p95_duration_us": nearest_rank_p95([span.duration for span in spans]),
        "error_spans": errors,
    }


def _rank(scores: list[tuple[str, int]], metric: str) -> list[dict]:
    ranking = []
    previous = None
    rank = 0
    for position, (service, score) in enumerate(sorted(scores, key=lambda item: (-item[1], item[0])), 1):
        if score != previous:
            rank = position
        ranking.append({"rank": rank, "service": service, metric: score})
        previous = score
    return ranking


def analyze_snapshot(
    snapshot: JaegerSnapshot,
    window: tuple[int, int],
    baseline: tuple[int, int] | None = None,
) -> dict:
    """Select spans by startTime in [start, end); inputs use Unix microseconds."""
    _validate_window(window)
    if baseline is not None:
        _validate_window(baseline)
        if baseline[1] > window[0]:
            raise ValueError("Baseline must end at or before the analysis window starts")
    observed: dict[str, list[JaegerSpan]] = {}
    reference: dict[str, list[JaegerSpan]] = {}
    for trace in snapshot.data:
        for span in trace.spans:
            service = trace.processes[span.process_id].service_name
            if window[0] <= span.start_time < window[1]:
                observed.setdefault(service, []).append(span)
            elif baseline is not None and baseline[0] <= span.start_time < baseline[1]:
                reference.setdefault(service, []).append(span)
    services = sorted(observed.keys() | reference.keys())
    current = {service: _statistics(observed.get(service, []), service) for service in services}
    prior = {service: _statistics(reference.get(service, []), service) for service in services}
    candidates = [service for service in sorted(observed) if service not in EXCLUDED_SERVICES]
    gaps = []
    changes = []
    b0 = {"status": "ok", "method": "error_span_count", "ranking": [],
          "latency_changes": changes, "gaps": gaps,
          "excluded_services": sorted(set(observed) & EXCLUDED_SERVICES)}
    errors = [(service, current[service]["error_span_count"]) for service in candidates
              if current[service]["error_span_count"] > 0]
    if not candidates:
        b0["status"] = "insufficient_data"
        b0["method"] = None
        gaps.append({"reason": "no_candidate_spans_in_window"})
    elif errors:
        b0["ranking"] = _rank(errors, "error_span_count")
    else:
        b0["method"] = "p95_increase_us"
        if baseline is None:
            gaps.append({"reason": "missing_baseline_window"})
        else:
            for service in candidates:
                if prior[service]["span_count"] == 0:
                    gaps.append({"service": service, "reason": "no_baseline_samples"})
                else:
                    changes.append({
                        "service": service,
                        "window_p95_us": current[service]["p95_duration_us"],
                        "baseline_p95_us": prior[service]["p95_duration_us"],
                        "p95_increase_us": (current[service]["p95_duration_us"]
                                            - prior[service]["p95_duration_us"]),
                    })
        if gaps:
            b0["status"] = "insufficient_data"
        else:
            b0["ranking"] = _rank(
                [(item["service"], item["p95_increase_us"]) for item in changes
                 if item["p95_increase_us"] > 0], "p95_increase_us",
            )
            if not b0["ranking"]:
                b0["status"] = "no_increase"
    return {
        "window": {"start_us": window[0], "end_us": window[1]},
        "baseline": {"start_us": baseline[0], "end_us": baseline[1]} if baseline else None,
        "duration_unit": "microseconds",
        "p95_method": "nearest_rank",
        "statistics": {"window": list(current.values()),
                       "baseline": list(prior.values()) if baseline else None},
        "warnings": [{"service": service, "reason": "baseline_contains_error_spans"}
                     for service in services if prior[service]["error_span_count"]],
        "b0": b0,
    }
