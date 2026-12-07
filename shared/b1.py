"""PLAN 6.4 heuristic, including explicit missing components and fixed weights."""

from hashlib import sha256
from math import isfinite
from statistics import fmean, pstdev
from urllib.parse import quote

from shared.correlation import correlate_snapshot
from shared.logs import LogRecord
from shared.redaction import redact_evidence
from shared.service_graph import trace_parent_links
from shared.signals import SignalSnapshot
from shared.telemetry import JaegerSnapshot
from shared.trace_stats import EXCLUDED_SERVICES, _is_error, nearest_rank_p95


COMPONENTS = ("E_own", "L_self", "G_log", "K_k8s", "M_res")
WEIGHTS = dict.fromkeys(COMPONENTS, 0.2)
PROPAGATION_LAMBDA = 0.5


def _component(raw=None, *, reason=None, evidence_ids=(), **calculation):
    return {"raw_value": raw, "normalized_value": None, "weighted_value": None,
            "missing_reason": reason, "evidence_ids": sorted(set(evidence_ids)),
            "calculation": calculation}


def combine_components(services: dict[str, dict]) -> dict:
    """Normalize nonnegative raw values by column maximum; never reweight missing data."""
    normalization = {}
    for name in COMPONENTS:
        values = [item["components"][name]["raw_value"] for item in services.values()]
        known = [value for value in values if value is not None]
        try:
            invalid = any(not isfinite(value) or value < 0 for value in known)
        except (TypeError, OverflowError):
            invalid = True
        if invalid:
            raise ValueError("B1 components must be finite and nonnegative")
        maximum = max(known, default=None)
        normalization[name] = {"method": "divide_by_observed_max", "maximum": maximum,
                               "population_complete": len(known) == len(values),
                               "max_services": sorted(service for service, item in services.items()
                                                      if maximum is not None and item["components"][name]["raw_value"] == maximum)}
        for item in services.values():
            component = item["components"][name]
            component["normalized_value"] = None
            component["weighted_value"] = None
            raw = component["raw_value"]
            if raw is not None:
                component["normalized_value"] = raw / maximum if maximum else 0.0
                component["weighted_value"] = WEIGHTS[name] * component["normalized_value"]
    complete = bool(services) and all(
        all(part["raw_value"] is not None for part in item["components"].values())
        and item["P_prop"]["raw_value"] is not None for item in services.values()
    )
    rows = []
    for service, item in sorted(services.items()):
        propagation = item["P_prop"]["raw_value"]
        if propagation is not None and not 0 <= propagation <= 1:
            raise ValueError("P_prop must be a fraction in [0,1]")
        available = [name for name in COMPONENTS if item["components"][name]["raw_value"] is not None]
        subtotal = sum(item["components"][name]["weighted_value"] for name in available)
        partial = round(subtotal * (1 - PROPAGATION_LAMBDA * propagation), 12) if propagation is not None and available else None
        rows.append({"service": service, **item, "available_components": available,
                     "available_weight": round(sum(WEIGHTS[name] for name in available), 12),
                     "partial_score": partial, "score": partial if complete else None})
    # D-01 (docs/PLAN.md): when any component is missing, rank by partial_score over services
    # that have spans in W. Missing parts contribute nothing, are not imputed and weights are not
    # renormalized; each entry lists what was missing so evaluation can report it.
    key = "score" if complete else "partial_score"
    ranked = [row for row in rows if row[key] is not None]
    ranking = []
    previous, rank = None, 0
    for position, item in enumerate(sorted(ranked, key=lambda row: (-row[key], row["service"])), 1):
        if item[key] != previous:
            rank = position
        entry = {"rank": rank, "service": item["service"], "score": item[key]}
        if not complete:
            entry["missing_components"] = [name for name in COMPONENTS if name not in item["available_components"]]
        ranking.append(entry)
        previous = item[key]
    return {"status": "complete" if complete else "partial", "weights": WEIGHTS.copy(),
            "ranking_basis": "all_components" if complete else "available_components_only",
            "unranked": [{"service": row["service"], "reason": "no_partial_score_spans_or_propagation_missing"}
                         for row in rows if row[key] is None],
            "lambda": PROPAGATION_LAMBDA, "normalization": normalization, "services": rows,
            "ranking": ranking[:5],
            "tie_at_cutoff": len(ranking) > 5 and ranking[4]["score"] == ranking[5]["score"],
            "formula": "sum(w_i * normalized_i) * (1 - lambda * P_prop)",
            "coverage": "observed_snapshot_only",
            "interpretation": "heuristic_only_not_a_causal_conclusion"}


def _log_components(logs, services, scope, evidence):
    if logs is None:
        return {service: _component(reason="logs_not_provided") for service in services}
    try:
        from drain3 import TemplateMiner
        from drain3.template_miner_config import TemplateMinerConfig
    except ImportError:
        return {service: _component(reason="drain3_not_installed") for service in services}
    result = {}
    for service in services:
        config = TemplateMinerConfig()
        config.profiling_enabled = False
        miner = TemplateMiner(config=config)
        groups = {}
        selected = sorted((log for log in logs if log.service == service and scope(log.timestamp_us) in ("B", "W")),
                          key=lambda log: (log.timestamp_us, log.evidence_id))
        for log in selected:
            cluster = miner.add_log_message(log.body)["cluster_id"]
            groups.setdefault(cluster, []).append(log)
        baseline, current, ids = set(), set(), []
        for cluster, records in sorted(groups.items()):
            template = miner.drain.id_to_cluster[cluster].get_template()
            digest = sha256(template.encode("utf-8")).hexdigest()
            evidence_id = f"ev:tpl:{quote(service, safe='')}/{digest}"
            lineage = sorted(log.evidence_id for log in records)
            evidence[evidence_id] = {"source": "drain3_template", "service": service,
                                     "template_sha256": digest, "lineage": lineage}
            for log in records:
                if log.severity == "ERROR" or log.exception_type is not None:
                    (baseline if scope(log.timestamp_us) == "B" else current).add(evidence_id)
            ids.append(evidence_id)
        result[service] = _component(len(current - baseline), evidence_ids=ids,
                                    method="Drain3 default config; new ERROR/exception clusters in W versus B",
                                    baseline_templates=sorted(baseline), window_templates=sorted(current),
                                    new_templates=sorted(current - baseline),
                                    baseline_log_count=sum(scope(log.timestamp_us) == "B" for log in selected),
                                    window_log_count=sum(scope(log.timestamp_us) == "W" for log in selected))
    return result


def analyze_b1(snapshot: JaegerSnapshot, window: tuple[int, int], baseline: tuple[int, int] | None = None,
               logs: list[LogRecord] | None = None, signals: SignalSnapshot | None = None) -> dict:
    report = correlate_snapshot(snapshot, window, baseline, logs)
    evidence = report["evidence"]

    def scope(timestamp):
        if window[0] <= timestamp < window[1]:
            return "W"
        if baseline is not None and baseline[0] <= timestamp < baseline[1]:
            return "B"
        return "context"

    rows = [row for row in evidence.values() if row.get("source") == "jaeger_snapshot"]
    metric_samples = sorted(signals.metrics, key=lambda item: item.evidence_id) if signals is not None and signals.metrics is not None else None
    events = sorted(signals.events, key=lambda item: item.evidence_id) if signals is not None and signals.events is not None else None
    for records, source in ((metric_samples, "metric_sample"), (events, "kubernetes_event")):
        for record in records or []:
            if scope(record.timestamp_us) != "context":
                evidence[record.evidence_id] = redact_evidence({
                    "source": source, "scope": scope(record.timestamp_us), **record.model_dump()})
    services = sorted({row["service"] for row in evidence.values() if row["scope"] in ("W", "B")}
                      - EXCLUDED_SERVICES)
    log_parts = _log_components(logs, services, scope, evidence) if baseline is not None else {
        service: _component(reason="baseline_not_provided") for service in services}
    if metric_samples is not None:
        report["gaps"] = [gap for gap in report["gaps"] if gap["reason"] != "metrics_not_provided"]
    if events is not None:
        report["gaps"] = [gap for gap in report["gaps"] if gap["reason"] != "kubernetes_events_not_provided"]
    children, spans = {}, {}
    for trace in snapshot.data:
        for span in trace.spans:
            spans[f"ev:span:{trace.trace_id}/{span.span_id}"] = span
        links, _ = trace_parent_links(trace)
        for parent, child in links:
            children.setdefault(f"ev:span:{trace.trace_id}/{parent}", []).append(f"ev:span:{trace.trace_id}/{child}")
    results, warnings = {}, []
    for service in services:
        current = [row for row in rows if row["service"] == service and row["scope"] == "W"]
        prior = [row for row in rows if row["service"] == service and row["scope"] == "B"]
        ids = [row["evidence_id"] for row in current]
        errors = [eid for eid in ids if _is_error(spans[eid])]
        own, coupled, child_ids = [], [], []
        for eid in errors:
            error_children = [child for child in children.get(eid, []) if _is_error(spans[child])]
            child_ids.extend(children.get(eid, []))
            if not error_children:
                own.append(eid)
            if any(evidence[child]["service"] != service for child in error_children):
                coupled.append(eid)
        # A span whose child lies too far outside it loses only its own self-time (see
        # correlation.SKEW_TOLERANCE_US); cycles and self-parents still invalidate the service.
        skewed = lambda row: row.get("self_time_invalid_reason") == "child_outside_parent_interval"
        topology_bad = any(row["self_time_us"] is None and not skewed(row) for row in current) or any(
            gap.get("trace_id") == row["trace_id"] and gap.get("span_id") == row["span_id"]
            for row in current for gap in report["graph"]["gaps"])
        span_reason = ("no_spans_in_analysis_window" if not current else
                       "invalid_or_incomplete_parentage" if topology_bad else None)
        own_part = _component(None if span_reason else len(own) / len(current),
                              reason=span_reason,
                              evidence_ids=ids + child_ids, numerator=len(own), denominator=len(current),
                              own_error_ids=own, definition="error spans with no observed error child / all W spans")
        propagation = _component(None if span_reason else len(coupled) / len(errors) if errors else 0.0,
                                 reason=span_reason,
                                 evidence_ids=errors + child_ids, numerator=len(coupled), denominator=len(errors),
                                 zero_denominator="0 only when W has spans but no error spans",
                                 definition="error spans with direct cross-service error child / W error spans")
        for eid in set(ids + child_ids):
            evidence[eid]["error_marked"] = _is_error(spans[eid])
        w_values = [row["self_time_us"] for row in current if row["self_time_us"] is not None]
        b_values = [row["self_time_us"] for row in prior if row["self_time_us"] is not None]
        latency_reason = ("no_spans_in_analysis_window" if not current else
                          "baseline_not_provided" if baseline is None else "no_baseline_self_time_samples" if not b_values
                          else "no_valid_self_time_samples" if not w_values
                          else "invalid_self_time_samples"
                          if len(w_values) != sum(not skewed(row) for row in current)
                          or len(b_values) != sum(not skewed(row) for row in prior) else None)
        wp, bp = nearest_rank_p95(w_values), nearest_rank_p95(b_values)
        latency = _component(max(0, wp - bp) if latency_reason is None else None,
                             reason=latency_reason, evidence_ids=ids + [row["evidence_id"] for row in prior],
                             window_count=len(w_values), baseline_count=len(b_values),
                             skipped_skewed_spans=sum(skewed(row) for row in current + prior), window_p95_us=wp,
                             baseline_p95_us=bp, definition="max(0, p95_self_time(W) - p95_self_time(B)), microseconds")
        if len(w_values) < 20 or len(b_values) < 20:
            warnings.append({"service": service, "reason": "small_p95_sample", "window_count": len(w_values),
                             "baseline_count": len(b_values), "note": "nearest-rank remains empirical; no score tuning"})
        abnormal = [event for event in events or [] if event.service == service and scope(event.timestamp_us) == "W"
                    and (event.event_type == "Warning" or event.reason in {"OOMKilled", "Unhealthy", "BackOff"})]
        k8s = _component(len(abnormal) if events is not None else None,
                         reason="kubernetes_events_not_provided" if events is None else None,
                         evidence_ids=[event.evidence_id for event in events or [] if event.service == service
                                       and scope(event.timestamp_us) == "W"],
                         abnormal_uids=[event.uid for event in abnormal], definition="unique abnormal event UIDs in W")
        resource_details, metric_ids, resource_values = {}, [], []
        metric_reason = "metrics_not_provided" if metric_samples is None else None
        for resource in ("cpu", "memory"):
            sample_w = [sample for sample in metric_samples or [] if sample.service == service
                        and sample.resource == resource and scope(sample.timestamp_us) == "W"]
            sample_b = [sample for sample in metric_samples or [] if sample.service == service
                        and sample.resource == resource and scope(sample.timestamp_us) == "B"]
            metric_ids.extend(sample.evidence_id for sample in sample_w + sample_b)
            numeric_error = False
            try:
                mean_w = fmean(sample.value for sample in sample_w) if sample_w else None
                mean_b = fmean(sample.value for sample in sample_b) if sample_b else None
                deviation = pstdev(sample.value for sample in sample_b) if len(sample_b) >= 2 else None
            except (OverflowError, ValueError):
                numeric_error = True
                mean_w = mean_b = deviation = None
            z = None
            reason = "metric_numeric_range_exceeded" if numeric_error else "baseline_not_provided" if baseline is None else None
            if reason is None and (not sample_w or len(sample_b) < 2):
                reason = "insufficient_metric_samples"
            if reason is None:
                if deviation == 0 and mean_w != mean_b:
                    reason = "zero_baseline_variance_with_change"
                else:
                    z = max(0.0, (mean_w - mean_b) / deviation) if deviation else 0.0
                    if not isfinite(z):
                        reason, z = "metric_numeric_range_exceeded", None
            metric_reason = metric_reason or reason
            if z is not None:
                resource_values.append(z)
            resource_details[resource] = {"window_count": len(sample_w), "baseline_count": len(sample_b),
                                          "window_mean": mean_w, "baseline_mean": mean_b,
                                          "baseline_population_stddev": deviation, "positive_z": z, "missing_reason": reason}
        metric = _component(max(resource_values) if metric_reason is None else None,
                            reason=metric_reason, evidence_ids=metric_ids, resources=resource_details,
                            definition="max positive z-score of W mean versus B population mean/stddev across CPU and memory")
        results[service] = {"components": {"E_own": own_part, "L_self": latency, "G_log": log_parts[service],
                                            "K_k8s": k8s, "M_res": metric}, "P_prop": propagation}
    report["b1"] = combine_components(results)
    report["b1"]["warnings"] = warnings
    for item in report["b1"]["services"]:
        for name, component in {**item["components"], "P_prop": item["P_prop"]}.items():
            if component["missing_reason"]:
                report["gaps"].append({"service": item["service"], "component": name,
                                       "reason": component["missing_reason"]})
    report["kind"] = "offline_b1"
    report["status"] = "partial" if report["gaps"] or report["b1"]["status"] != "complete" else "ok"
    report["evidence"] = dict(sorted(evidence.items()))
    return report
