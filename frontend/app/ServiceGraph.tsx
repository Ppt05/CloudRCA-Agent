'use client';

import { GraphEdge, layoutGraph } from './graph';

type Props = {
  nodes: string[]; edges: GraphEdge[]; evidence: Record<string, { error_marked?: boolean }>;
  partial: Record<string, number | null>; onOpenEvidence: (id: string) => void;
  frontier?: string[]; growing?: string[];  // graph leads from the report: highlighted, not proof
};
const COL = 180, ROW = 60, W = 128, H = 34, PAD = 16;

// Cream (#fffdf6) → dusk indigo (#7c7e9d) as the B1 score approaches the maximum.
function heatColor(heat: number) {
  const mix = (a: number, b: number) => Math.round(a + (b - a) * heat);
  return `rgb(${mix(255, 124)},${mix(253, 126)},${mix(246, 157)})`;
}

export default function ServiceGraph({ nodes, edges, evidence, partial, onOpenEvidence, frontier = [], growing = [] }: Props) {
  if (!nodes.length) return <p className="muted">Không có liên kết gọi trong snapshot.</p>;
  const layout = layoutGraph(nodes, edges, evidence, partial);
  const pos = new Map(layout.nodes.map(n => [n.id, { x: PAD + n.depth * COL, y: PAD + n.row * ROW }]));
  const width = PAD * 2 + W + COL * Math.max(...layout.nodes.map(n => n.depth));
  const height = PAD * 2 + H + ROW * Math.max(...layout.nodes.map(n => n.row));
  return <figure className="service-graph"><svg viewBox={`0 0 ${width} ${height}`} style={{ maxWidth: width * 1.3 }} role="img" aria-label="Sơ đồ gọi giữa các service">
    <defs>
      <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" fill="#9a9db3" /></marker>
      <marker id="arrow-err" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" fill="#a85560" /></marker>
    </defs>
    {layout.edges.map(e => { const a = pos.get(e.caller)!, b = pos.get(e.callee)!; const lead = growing.includes(e.caller + '>' + e.callee); return <g key={e.caller + '>' + e.callee}
      className={'graph-edge' + (lead ? ' lead' : '')} onClick={() => e.evidenceId && onOpenEvidence(e.evidenceId)}>
      <title>{`${e.caller} → ${e.callee}: ${e.calls} span${e.error ? ', có span lỗi' : ''}${lead ? ', lỗi tăng so với baseline' : ''}`}</title>
      {lead && <line x1={a.x + W} y1={a.y + H / 2} x2={b.x} y2={b.y + H / 2} stroke="#e0a43a" strokeWidth={7} strokeOpacity={0.35} strokeLinecap="round" />}
      <line x1={a.x + W} y1={a.y + H / 2} x2={b.x} y2={b.y + H / 2} stroke={e.error ? '#a85560' : '#d3d0da'} strokeWidth={e.error ? 2.2 : 1.4} markerEnd={e.error ? 'url(#arrow-err)' : 'url(#arrow)'} /></g>; })}
    {layout.nodes.map(n => { const p = pos.get(n.id)!; return <g key={n.id} className="graph-node" onClick={() => n.evidenceId && onOpenEvidence(n.evidenceId)}>
      <title>{`${n.id}: điểm tạm ${partial[n.id] ?? '—'}${frontier.includes(n.id) ? ' · error frontier' : ''}`}</title>
      {frontier.includes(n.id) && <rect x={p.x - 4} y={p.y - 4} width={W + 8} height={H + 8} rx={18} fill="none" stroke="#e0a43a" strokeWidth={2} strokeDasharray="5 3" />}
      <rect x={p.x} y={p.y} width={W} height={H} rx={14} fill={heatColor(n.heat)} stroke={n.heat > 0.6 ? '#4c5372' : '#d3d0da'} />
      <text x={p.x + W / 2} y={p.y + H / 2 + 4} textAnchor="middle" fill={n.heat > 0.6 ? '#fff' : '#2f3348'}>{n.id.length > 17 ? n.id.slice(0, 16) + '…' : n.id}</text></g>; })}
  </svg><figcaption>
    <span><i className="sw heat" aria-hidden="true" />Màu nút theo điểm B1 tạm (tím đậm = cao)</span>
    <span><i className="sw err" aria-hidden="true" />Cạnh đỏ có span lỗi</span>
    {frontier.length > 0 && <span><i className="sw frontier" aria-hidden="true" />Viền vàng: error frontier</span>}
    {growing.length > 0 && <span><i className="sw grow" aria-hidden="true" />Cạnh tô vàng: lỗi tăng so với baseline</span>}
    <span>Liên kết gọi không chứng minh lan truyền. Bấm để xem bằng chứng.</span>
  </figcaption></figure>;
}
