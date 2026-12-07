'use client';

import { GraphEdge, layoutGraph } from './graph';

type Props = {
  nodes: string[]; edges: GraphEdge[]; evidence: Record<string, { error_marked?: boolean }>;
  partial: Record<string, number | null>; onOpenEvidence: (id: string) => void;
};
const COL = 170, ROW = 62, W = 120, H = 34, PAD = 16;

function heatColor(heat: number) {
  const mix = (a: number, b: number) => Math.round(a + (b - a) * heat);
  return `rgb(${mix(236, 233)},${mix(239, 140)},${mix(233, 60)})`;
}

export default function ServiceGraph({ nodes, edges, evidence, partial, onOpenEvidence }: Props) {
  if (!nodes.length) return <p className="muted">Không có liên kết gọi trong snapshot.</p>;
  const layout = layoutGraph(nodes, edges, evidence, partial);
  const pos = new Map(layout.nodes.map(n => [n.id, { x: PAD + n.depth * COL, y: PAD + n.row * ROW }]));
  const width = PAD * 2 + W + COL * Math.max(...layout.nodes.map(n => n.depth));
  const height = PAD * 2 + H + ROW * Math.max(...layout.nodes.map(n => n.row));
  return <figure className="service-graph"><svg viewBox={`0 0 ${width} ${height}`} style={{ maxWidth: width * 1.3 }} role="img" aria-label="Sơ đồ gọi giữa các service">
    <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" fill="#9aa898" /></marker></defs>
    {layout.edges.map(e => { const a = pos.get(e.caller)!, b = pos.get(e.callee)!; return <g key={e.caller + '>' + e.callee}
      className="graph-edge" onClick={() => e.evidenceId && onOpenEvidence(e.evidenceId)}>
      <title>{`${e.caller} → ${e.callee}: ${e.calls} span${e.error ? ', có span lỗi' : ''}`}</title>
      <line x1={a.x + W} y1={a.y + H / 2} x2={b.x} y2={b.y + H / 2} stroke={e.error ? '#c4553d' : '#b5c0b3'} strokeWidth={e.error ? 2.5 : 1.5} markerEnd="url(#arrow)" /></g>; })}
    {layout.nodes.map(n => { const p = pos.get(n.id)!; return <g key={n.id} className="graph-node" onClick={() => n.evidenceId && onOpenEvidence(n.evidenceId)}>
      <title>{`${n.id}: điểm tạm ${partial[n.id] ?? '—'}`}</title>
      <rect x={p.x} y={p.y} width={W} height={H} rx={7} fill={heatColor(n.heat)} stroke="#d4dccf" />
      <text x={p.x + W / 2} y={p.y + H / 2 + 4} textAnchor="middle">{n.id.length > 16 ? n.id.slice(0, 15) + '…' : n.id}</text></g>; })}
  </svg><figcaption>Màu nút theo điểm B1 tạm (cam = cao). Cạnh đỏ có span lỗi. Liên kết gọi không chứng minh lan truyền. Bấm để xem bằng chứng.</figcaption></figure>;
}
