"""Anomaly candidates for Full-Routed-v3: services B1 tends to miss because the root service raises no error spans
of its own. Deterministic, no LLM; candidates are leads to verify, never proof of cause.

Signals per service, W against B (thresholds fixed before the v3 test cases were captured, 10/12/2026):
- silent: at least SILENT_MIN_B spans in B and at most SILENT_SHARE of that in W, while a service that called it in
  B is still active in W, and the service itself shows a change: a Kubernetes event of its own in W, or fewer than
  half as many metric samples in W as in B (it crashed or was scaled away; a healthy service nobody reaches, such as
  the callee of a misconfigured caller, keeps its metrics and is not silent);
- k8s_warning: at least one Kubernetes Warning event of the service in W (BackOff, OOMKilled, Unhealthy, ...);
- memory / cpu: mean W at least RESOURCE_RATIO times mean B (at least MIN_SAMPLES samples each);
- self_latency: p95 of the service's own span self-time in W at least LATENCY_RATIO times B (MIN_SPANS spans each).
Only services in the observed call graph count, so telemetry infrastructure does not crowd the list.
"""

from collections import defaultdict
from statistics import mean

SILENT_MIN_B, SILENT_SHARE = 10, 0.2
RESOURCE_RATIO, LATENCY_RATIO = 1.5, 2.0
MIN_SAMPLES, MIN_SPANS = 3, 10
TIER = {"silent": 0, "k8s_warning": 0, "memory": 1, "cpu": 1, "self_latency": 2}


def _p95(values):
    values = sorted(values)
    return values[int(0.95 * (len(values) - 1))] if values else None


def anomaly_candidates(correlation, exclude=(), cap=2):
    """Up to `cap` services not in `exclude`, strongest first: tier (silent/k8s, then resource, then latency),
    then the size of the change. Each item: {"service", "signals": [{"kind", "value", "evidence_ids"}]}."""
    edges = correlation.get("graph", {}).get("edges", [])
    in_graph = {edge["caller"] for edge in edges} | {edge["callee"] for edge in edges}
    spans = defaultdict(lambda: {"W": [], "B": []})
    self_time = defaultdict(lambda: {"W": [], "B": []})
    metrics = defaultdict(lambda: {"W": [], "B": []})
    warnings, events = defaultdict(list), defaultdict(int)
    for eid, row in correlation.get("evidence", {}).items():
        scope, source, service = row.get("scope"), row.get("source"), row.get("service")
        if scope not in ("W", "B") or service not in in_graph:
            continue
        if source == "jaeger_snapshot":
            spans[service][scope].append(eid)
            if row.get("self_time_us") is not None and not row.get("self_time_invalid_reason"):
                self_time[service][scope].append((row["self_time_us"], eid))
        elif source == "metric_sample":
            metrics[(service, row.get("resource"))][scope].append((row.get("value") or 0.0, eid))
        elif source == "kubernetes_event" and scope == "W":
            events[service] += 1
            if row.get("event_type") == "Warning":
                warnings[service].append((row.get("reason"), eid))
    callers = defaultdict(set)
    for edge in edges:
        callers[edge["callee"]].add(edge["caller"])

    found = defaultdict(list)
    for service in sorted(in_graph - set(exclude)):
        w, b = spans[service]["W"], spans[service]["B"]
        samples = {scope: sum(len(metrics[(service, resource)][scope]) for resource in ("memory", "cpu"))
                   for scope in ("W", "B")}
        changed = events[service] > 0 or samples["W"] < 0.5 * samples["B"]
        if (len(b) >= SILENT_MIN_B and len(w) <= SILENT_SHARE * len(b) and changed
                and any(spans[caller]["W"] for caller in callers[service] if caller != service)):
            found[service].append({"kind": "silent", "value": round(1 - len(w) / len(b), 2), "evidence_ids": b[:2]})
        if warnings[service]:
            found[service].append({"kind": "k8s_warning", "value": len(warnings[service]),
                                   "reasons": sorted({reason for reason, _ in warnings[service] if reason}),
                                   "evidence_ids": [eid for _, eid in warnings[service][:2]]})
        for resource in ("memory", "cpu"):
            sample = metrics[(service, resource)]
            if len(sample["W"]) >= MIN_SAMPLES and len(sample["B"]) >= MIN_SAMPLES:
                base = mean(value for value, _ in sample["B"])
                if base > 0:
                    ratio = mean(value for value, _ in sample["W"]) / base
                    if ratio >= RESOURCE_RATIO:
                        top = max(sample["W"])[1]
                        found[service].append({"kind": resource, "value": round(ratio, 2), "evidence_ids": [top]})
        own = self_time[service]
        if len(own["W"]) >= MIN_SPANS and len(own["B"]) >= MIN_SPANS:
            base = _p95([value for value, _ in own["B"]])
            if base and base > 0:
                ratio = _p95([value for value, _ in own["W"]]) / base
                if ratio >= LATENCY_RATIO:
                    top = max(own["W"])[1]
                    found[service].append({"kind": "self_latency", "value": round(ratio, 1), "evidence_ids": [top]})

    def strength(item):
        service, signals = item
        best = min(TIER[signal["kind"]] for signal in signals)
        size = max(signal["value"] for signal in signals if TIER[signal["kind"]] == best)
        return (best, -len(signals), -size, service)
    ranked = sorted(found.items(), key=strength)
    return [{"service": service, "signals": signals} for service, signals in ranked[:cap]]
