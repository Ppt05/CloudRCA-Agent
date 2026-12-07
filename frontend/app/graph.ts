// Layered layout for the observed service-call graph; no layout library.
export type GraphEdge = { caller: string; callee: string; evidence: { trace_id: string; span_id: string }[] };
export type LaidNode = { id: string; depth: number; row: number; heat: number; evidenceId: string | null };
export type LaidEdge = { caller: string; callee: string; calls: number; error: boolean; evidenceId: string | null };

export function layoutGraph(nodes: string[], edges: GraphEdge[], evidence: Record<string, { error_marked?: boolean }>,
  partial: Record<string, number | null>) {
  const incoming = new Set(edges.map(e => e.callee));
  const children = new Map<string, string[]>();
  for (const e of edges) children.set(e.caller, [...(children.get(e.caller) ?? []), e.callee]);
  const depth = new Map<string, number>();
  const queue = nodes.filter(n => !incoming.has(n)).sort();
  if (!queue.length && nodes.length) queue.push([...nodes].sort()[0]);
  queue.forEach(n => depth.set(n, 0));
  for (let i = 0; i < queue.length; i++) {
    for (const child of children.get(queue[i]) ?? []) {
      if (!depth.has(child)) { depth.set(child, depth.get(queue[i])! + 1); queue.push(child); }
    }
  }
  for (const n of [...nodes].sort()) if (!depth.has(n)) depth.set(n, 0);
  const scores = Object.values(partial).filter((v): v is number => typeof v === 'number');
  const max = Math.max(0, ...scores);
  const rows = new Map<number, number>();
  const firstSpan = (e: GraphEdge) => e.evidence[0] ? `ev:span:${e.evidence[0].trace_id}/${e.evidence[0].span_id}` : null;
  const laidEdges: LaidEdge[] = edges.map(e => {
    const ids = e.evidence.map(ref => `ev:span:${ref.trace_id}/${ref.span_id}`);
    const errorId = ids.find(id => evidence[id]?.error_marked) ?? null;
    return { caller: e.caller, callee: e.callee, calls: e.evidence.length, error: errorId !== null, evidenceId: errorId ?? firstSpan(e) };
  });
  const laidNodes: LaidNode[] = [...nodes].sort((a, b) => depth.get(a)! - depth.get(b)! || a.localeCompare(b)).map(id => {
    const d = depth.get(id)!; const row = rows.get(d) ?? 0; rows.set(d, row + 1);
    const score = partial[id];
    const own = laidEdges.find(e => e.callee === id && e.error) ?? laidEdges.find(e => e.callee === id);
    return { id, depth: d, row, heat: max > 0 && typeof score === 'number' ? score / max : 0, evidenceId: own?.evidenceId ?? null };
  });
  return { nodes: laidNodes, edges: laidEdges };
}
