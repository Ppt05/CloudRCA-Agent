"""Observed service calls only; parent-child links do not prove error propagation."""

from shared.telemetry import JaegerSnapshot, JaegerTrace


def trace_parent_links(trace: JaegerTrace) -> tuple[list[tuple[str, str]], list[dict]]:
    """Return observed (parent, child) span IDs and gaps, scoped to this trace."""
    spans = {span.span_id: span for span in trace.spans}
    links = []
    gaps = []
    for span in sorted(trace.spans, key=lambda item: item.span_id):
        evidence = {"trace_id": trace.trace_id, "span_id": span.span_id}
        if span.references is None:
            gaps.append({**evidence, "reason": "missing_references"})
            continue
        parents = {(ref.trace_id, ref.span_id) for ref in span.references if ref.ref_type == "CHILD_OF"}
        for parent_trace_id, parent_span_id in sorted(parents):
            reason = None
            if parent_trace_id != trace.trace_id:
                reason = "cross_trace_parent"
            elif parent_span_id == span.span_id:
                reason = "self_parent"
            elif parent_span_id not in spans:
                reason = "missing_parent"
            if reason:
                gaps.append({**evidence, "reason": reason,
                             "parent_trace_id": parent_trace_id, "parent_span_id": parent_span_id})
            else:
                links.append((parent_span_id, span.span_id))
    return links, gaps


def build_service_graph(snapshot: JaegerSnapshot) -> dict[str, object]:
    """Group observed CHILD_OF links by service pair; span_id is the child evidence."""
    # shortcut: graph output checks self-parent only; correlation separately rejects span cycles.
    nodes = set()
    edges: dict[tuple[str, str], list[dict[str, str]]] = {}
    gaps = []
    for trace in sorted(snapshot.data, key=lambda item: item.trace_id):
        services = {span.span_id: trace.processes[span.process_id].service_name for span in trace.spans}
        nodes.update(services.values())
        links, trace_gaps = trace_parent_links(trace)
        gaps.extend(trace_gaps)
        for parent, child in links:
            caller, callee = services[parent], services[child]
            if caller != callee:
                edges.setdefault((caller, callee), []).append({
                    "trace_id": trace.trace_id, "span_id": child, "parent_span_id": parent,
                })
    return {
        "nodes": sorted(nodes),
        "edges": [
            {"caller": caller, "callee": callee, "evidence": evidence}
            for (caller, callee), evidence in sorted(edges.items())
        ],
        "gaps": gaps,
    }
