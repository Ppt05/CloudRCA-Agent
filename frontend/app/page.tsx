'use client';

import { useEffect, useState } from 'react';
import { liveWindows } from './time';
import ServiceGraph from './ServiceGraph';
import type { GraphEdge } from './graph';

type Incident = { id: string; description: string; service: string | null; status: string; created_at: string };
type Investigation = { id: string; status: string; mode: string; error_code: string | null };
type Claim = { text: string; evidence_ids: string[]; service?: string; mechanism?: string; confidence?: string };
type Report = { summary: Claim; root_cause: Claim | null; propagation: Claim[]; alternatives: Claim[]; gaps: string[]; next_steps: string[]; mode: string; method?: string; data_origin: string; llm_used: boolean; models?: { role: string; provider: string; model: string }[]; usage?: { total_tokens: number }; budget: { llm_calls: number; tool_calls: number } };
type Component = { raw_value: number | null; missing_reason: string | null; evidence_ids: string[] };
type Correlation = { data_origin: string; graph?: { nodes: string[]; edges: GraphEdge[] }; evidence?: Record<string, { error_marked?: boolean }>; b1: { status: string; services: { service: string; score: number | null; partial_score: number | null; components: Record<string, Component> }[] }; gaps: { reason: string; service?: string }[] };
type Event = { id: number; action: string; summary: string; created_at: string };
type Snapshot = Record<string, unknown>;
const COMPONENTS = ['E_own', 'L_self', 'G_log', 'K_k8s', 'M_res'];

async function api(path: string, body?: unknown) {
  const response = await fetch('/api' + path, { credentials: 'same-origin', cache: 'no-store',
    ...(body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }) });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === 'string' ? error.detail : `Request failed (${response.status})`);
  }
  return response.json();
}

export default function Desk() {
  const [user, setUser] = useState('');
  const [email, setEmail] = useState('demo@localhost');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [incident, setIncident] = useState<Incident | null>(null);
  const [investigations, setInvestigations] = useState<Investigation[]>([]);
  const [active, setActive] = useState<Investigation | null>(null);
  const [description, setDescription] = useState('');
  const [service, setService] = useState('');
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [mode, setMode] = useState('record');
  const [method, setMethod] = useState('full_routed');
  const [source, setSource] = useState<'snapshot' | 'gke_live'>('snapshot');
  const [liveStart, setLiveStart] = useState('');
  const [liveEnd, setLiveEnd] = useState('');
  const [sources, setSources] = useState<Record<string, string> | null>(null);
  const [replayOf, setReplayOf] = useState('');
  const [events, setEvents] = useState<Event[]>([]);
  const [report, setReport] = useState<Report | null>(null);
  const [correlation, setCorrelation] = useState<Correlation | null>(null);
  const [evidence, setEvidence] = useState<{ id: string; value: unknown } | null>(null);

  async function run(action: () => Promise<void>) {
    setBusy(true); setError('');
    try { await action(); } catch (e) { setError(e instanceof Error ? e.message : 'Có lỗi khi kết nối API'); }
    finally { setBusy(false); }
  }
  function selectJob(job: Investigation | null) {
    setActive(job); setReport(null); setCorrelation(null); setEvents([]); setEvidence(null);
  }
  useEffect(() => { api('/auth/me').then(value => setUser(value.email)).catch(() => {}); }, []);
  useEffect(() => {
    if (!evidence) return;
    const previous = document.activeElement as HTMLElement | null;
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') setEvidence(null);
      if (event.key === 'Tab') {
        const nodes = document.querySelectorAll<HTMLElement>('.drawer button, .drawer a, .drawer input');
        const first = nodes[0], last = nodes[nodes.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }
    }
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('keydown', onKey); previous?.focus(); };
  }, [evidence]);
  useEffect(() => {
    if (!user) return;
    api('/incidents').then(setIncidents).catch(e => setError(e.message));
    api('/demo/snapshot').then(setSnapshot).catch(e => setError(e.message));
    api('/health?probe_sources=true').then(value => setSources(value.sources ?? null)).catch(() => {});
  }, [user]);
  useEffect(() => {
    if (!incident) return;
    let alive = true;
    setActive(null); setReport(null); setCorrelation(null); setEvents([]); setEvidence(null); setInvestigations([]);
    api(`/incidents/${incident.id}/investigations`).then(rows => {
      if (alive) { setInvestigations(rows); setActive(rows[0] ?? null); }
    }).catch(e => setError(e.message));
    return () => { alive = false; };
  }, [incident?.id]);
  useEffect(() => {
    if (!active) return;
    let alive = true;
    const id = active.id;
    async function refresh() {
      try {
        const [status, progress] = await Promise.all([api(`/investigations/${id}`), api(`/investigations/${id}/events`)]);
        if (!alive) return;
        setActive(status); setEvents(progress);
        if (!['queued', 'running'].includes(status.status)) {
          const [corr, rca] = await Promise.all([
            api(`/investigations/${id}/correlation`).catch(() => null), api(`/investigations/${id}/report`).catch(() => null)]);
          if (alive) { setCorrelation(corr); setReport(rca); }
        }
      } catch (e) { if (alive) setError(e instanceof Error ? e.message : 'Connection unavailable'); }
    }
    setReport(null); setCorrelation(null); setEvents([]);
    void refresh();
    const timer = setInterval(refresh, 2000);
    return () => { alive = false; clearInterval(timer); };
  }, [active?.id]);

  function EvidenceButtons({ ids }: { ids: string[] }) {
    return <div className="citations">{ids.map(id => <button key={id} className="chip" onClick={() => run(async () => {
      const value = await api(`/evidence/${encodeURIComponent(id)}?investigation_id=${active!.id}`);
      setEvidence({ id, value });
    })}>{id.replace('ev:', '').slice(0, 48)} ↗</button>)}</div>;
  }
  function ClaimView({ claim }: { claim: Claim }) {
    return <div className="claim"><p>{claim.text}</p><EvidenceButtons ids={claim.evidence_ids} /></div>;
  }

  if (!user) return <main className="login"><div className="login-intro"><div className="wordmark">◈ CloudRCA<span>INVESTIGATION DESK</span></div>
    <h1>The incident.<br />The evidence.<br /><em>The explanation.</em></h1><p>Phân tích sự cố từ logs, traces và tín hiệu hạ tầng.<br />Mỗi giả thuyết đều có bằng chứng để đối chiếu.</p>
    <div className="footnote">LOCAL DEMO · POSTGRESQL · LANGGRAPH · GEMINI / GROQ / OPENROUTER</div></div>
    <form className="login-card" onSubmit={e => { e.preventDefault(); run(async () => { const value = await api('/auth/login', { email, password }); setPassword(''); setUser(value.email); }); }}>
      <div className="eyebrow">WORKSPACE ACCESS</div><h2>Đăng nhập</h2><p>Tài khoản nằm trong file đăng nhập demo trên máy.</p>
      <label>Email<input type="email" autoComplete="username" value={email} onChange={e => setEmail(e.target.value)} required /></label>
      <label>Mật khẩu<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></label>
      {error && <p role="alert" className="error">{error}</p>}<button className="primary" disabled={busy}>Mở bàn điều tra →</button>
    </form></main>;

  return <div className="shell"><aside className="sidebar"><div className="wordmark">◈ CloudRCA<span>INVESTIGATION DESK</span></div>
    <div className="nav-label">WORKSPACE</div><div className="nav-current">▤ &nbsp; Sự cố <span>{incidents.length}</span></div><a className="nav-link" href="/results">▦ &nbsp; Kết quả thực nghiệm</a>
    <div className="nav-label">GẦN ĐÂY</div><nav aria-label="Danh sách sự cố">{incidents.map(item => <button key={item.id} className={'incident-link ' + (incident?.id === item.id ? 'selected' : '')} onClick={() => setIncident(item)}>
      <span className={'dot ' + item.status} /><span>{item.description}<small>{item.service || 'Toàn ứng dụng'}</small></span></button>)}</nav>
    <div className="sidebar-bottom"><span>{user}</span><button onClick={() => run(async () => { await api('/auth/logout', {}); setUser(''); setIncident(null); setActive(null); setReport(null); setEvidence(null); })}>Đăng xuất ↗</button></div>
  </aside><main className="workspace"><header><span>Workspace <b>/</b> Investigations</span><span className="local-badge">● Local workspace</span></header>
    <div className="page-heading"><div><div className="eyebrow">EVIDENCE BEFORE CONCLUSIONS</div><h1>Bàn điều tra sự cố</h1><p>Từ biểu hiện đến giả thuyết có thể kiểm chứng.</p></div><span className="outline-tag">SNAPSHOT ANALYSIS</span></div>
    {error && <div role="alert" className="error banner">{error}<button aria-label="Đóng lỗi" onClick={() => setError('')}>×</button></div>}
    <section className="card create-card"><div><h2>Tạo sự cố</h2><p>Mô tả biểu hiện. Không nhập tên cờ lỗi hoặc nhãn đáp án.</p></div>
      <form onSubmit={e => { e.preventDefault(); run(async () => { const created = await api('/incidents', { description, service: service || null }); setIncidents([created, ...incidents]); setIncident(created); setDescription(''); }); }}>
        <label className="grow">Biểu hiện<input placeholder="Ví dụ: Người dùng báo checkout lỗi…" value={description} onChange={e => setDescription(e.target.value)} required maxLength={2000} /></label>
        <label>Service<input placeholder="Không bắt buộc" value={service} onChange={e => setService(e.target.value)} /></label><button className="primary" disabled={busy}>+ Tạo sự cố</button>
      </form></section>
    {!incident ? <section className="empty"><div>◈</div><h2>Bắt đầu với một sự cố</h2><p>Tạo sự cố hoặc chọn một phiên trong danh sách bên trái.<br />Snapshot tổng hợp có sẵn để kiểm tra luồng sản phẩm.</p></section> : <>
      <section className="incident-heading"><div><span className="eyebrow">INCIDENT · {incident.id.slice(0, 8)}</span><h2>{incident.description}</h2></div><span className={'status ' + (active?.status || incident.status)}>{active?.status || incident.status}</span></section>
      <section className="card controls"><label>Nguồn dữ liệu<select value={source === 'gke_live' ? 'gke_live' : String(snapshot?.data_origin || 'synthetic')} onChange={e => { const value = e.target.value; if (value === 'gke_live') { setSource('gke_live'); return; } setSource('snapshot'); if (value === 'synthetic') run(async () => setSnapshot(await api('/demo/snapshot'))); }}><option value="synthetic">Snapshot tổng hợp · demo</option><option value="user_provided_snapshot" disabled>Snapshot đã tải lên</option><option value="gke_live">GKE live · thu trực tiếp</option></select></label>
        {source === 'snapshot' ? <label className="upload">Nhập snapshot JSON<input type="file" accept=".json,application/json" onChange={e => { const file = e.target.files?.[0]; if (file) run(async () => { if (file.size > 10_000_000) throw new Error('File tối đa 10 MB'); const value = JSON.parse(await file.text()); setSnapshot({ ...value, data_origin: 'user_provided_snapshot' }); }); }} /></label>
          : <><label>Bắt đầu sự cố (giờ VN)<input type="datetime-local" value={liveStart} onChange={e => setLiveStart(e.target.value)} required /></label>
            <label>Kết thúc (W tối đa 2 giờ)<input type="datetime-local" value={liveEnd} onChange={e => setLiveEnd(e.target.value)} required /></label>
            <p className="muted live-note">Baseline B tự lấy từ 20 đến 10 phút trước lúc bắt đầu. Nguồn: {sources ? Object.entries(sources).map(([name, state]) => `${name} ${state === 'reachable' ? '✓' : state === 'not_configured' ? '–' : '✗'}`).join(' · ') : 'chưa kiểm tra'}</p></>}
        <label>Chế độ<select value={mode} onChange={e => setMode(e.target.value)}><option value="record">LLM thật + record</option><option value="replay">Replay cassette đã ghi</option><option value="snapshot">Chỉ B1 · không LLM</option></select></label>
        {mode === 'record' && <label>Phương pháp<select value={method} onChange={e => setMethod(e.target.value)}><option value="full_routed">Full-Routed · router tự chọn bước</option><option value="full">Full · thứ tự cố định</option></select></label>}
        {mode === 'replay' && <label>Investigation đã record<input value={replayOf} onChange={e => setReplayOf(e.target.value)} placeholder="UUID của phiên record" required /></label>}
        <button className="primary" disabled={busy || (source === 'snapshot' ? !snapshot : !liveStart || !liveEnd) || ['running', 'queued'].includes(active?.status || '') || (mode === 'replay' && !replayOf)} onClick={() => run(async () => {
          const body = source === 'gke_live' ? { source: 'gke_live', ...liveWindows(liveStart, liveEnd) } : snapshot;
          const job = await api(`/incidents/${incident.id}/investigations`, { ...body, mode, method, replay_of: mode === 'replay' ? replayOf : null });
          selectJob({ ...job, mode }); setInvestigations([{ ...job, mode }, ...investigations]);
        })}>Bắt đầu điều tra →</button>
      </section>
      {investigations.length > 0 && <div className="history"><label>Phiên điều tra<select value={active?.id || ''} onChange={e => selectJob(investigations.find(item => item.id === e.target.value) || null)}>{investigations.map(item => <option key={item.id} value={item.id}>{item.id.slice(0, 8)} · {item.mode}</option>)}</select></label><code>{active?.id}</code>
        {active && <button className="text-button" disabled={active.mode !== 'record'} title="Chọn phiên record có cassette" onClick={() => { setReplayOf(active.id); setMode('replay'); }}>Dùng ID cho replay</button>}</div>}
      {active && <div className="results"><section className="card progress"><div className="section-top"><h2>Tiến trình</h2>{['queued', 'running'].includes(active.status) && <button className="danger" disabled={busy} onClick={() => run(async () => setActive(await api(`/investigations/${active.id}/cancel`, {})))}>Hủy phiên</button>}</div>
        <div className="mode-badge">{active.mode === 'replay' ? '↺ ĐANG PHÁT LẠI · không gọi API LLM mới' : active.mode === 'record' ? '● LLM THẬT · RECORD' : 'B1 · KHÔNG LLM'}{correlation ? ' · ' + correlation.data_origin : ''}</div>
        <ol className="timeline">{events.map(event => <li key={event.id}><time>{new Date(event.created_at).toLocaleTimeString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })}</time><div><strong>{event.action}</strong><p>{event.summary}</p></div></li>)}</ol>
        {active.error_code && <p role="alert" className="error">{active.error_code}</p>}
        {['interrupted', 'failed', 'cancelled'].includes(active.status) && <p className="muted">Bạn có thể bắt đầu phiên mới với snapshot đang chọn.</p>}
      </section><div className="report-column">
        {correlation && <section className="card"><div className="section-top"><h2>Tín hiệu tương quan</h2><span className="outline-tag">B1 · {correlation.b1.status}</span></div><p className="muted">Điểm là heuristic trên snapshot, chưa chứng minh nguyên nhân.</p>
          <div className="table-wrap"><table><thead><tr><th>Service</th><th>Điểm</th>{COMPONENTS.map(key => <th key={key}>{key}</th>)}</tr></thead><tbody>{correlation.b1.services.map(row => <tr key={row.service}><th>{row.service}</th><td title={row.score === null && row.partial_score !== null ? 'Điểm tạm: chỉ cộng thành phần có dữ liệu' : undefined}>{row.score ?? (row.partial_score !== null ? `${Number(row.partial_score.toFixed(3))} (tạm)` : '—')}</td>{COMPONENTS.map(key => { const part = row.components[key]; return <td key={key} title={part.missing_reason || 'Giá trị thô'}><button className="cell-button" disabled={!part.evidence_ids.length} onClick={() => run(async () => { const id = part.evidence_ids[0]; setEvidence({ id, value: await api(`/evidence/${encodeURIComponent(id)}?investigation_id=${active.id}`) }); })}>{part.raw_value === null ? 'thiếu' : Number(part.raw_value.toFixed(3))}</button></td>; })}</tr>)}</tbody></table></div>
          {correlation.graph && <><h3>Sơ đồ gọi service</h3><ServiceGraph nodes={correlation.graph.nodes} edges={correlation.graph.edges} evidence={correlation.evidence ?? {}}
            partial={Object.fromEntries(correlation.b1.services.map(row => [row.service, row.score ?? row.partial_score]))}
            onOpenEvidence={id => run(async () => setEvidence({ id, value: await api(`/evidence/${encodeURIComponent(id)}?investigation_id=${active.id}`) }))} /></>}
          {correlation.b1.status !== 'complete' && <p className="note">Chưa đủ thành phần: xếp hạng tạm theo các thành phần có dữ liệu; thành phần thiếu không được điền bằng 0 và trọng số không bị chia lại.</p>}
        </section>}
        {report ? <section className="card report"><div className="section-top"><h2>Báo cáo RCA</h2><span className="outline-tag">{report.llm_used ? 'LLM' : 'PARTIAL'}</span></div><ClaimView claim={report.summary} />
          <h3>Giả thuyết nguyên nhân</h3>{report.root_cause ? <><div className="root-service">{report.root_cause.service} <span>{report.root_cause.confidence}</span></div><ClaimView claim={report.root_cause} /></> : <p className="note">Chưa đủ bằng chứng để xác định nguyên nhân gốc.</p>}
          {report.propagation.length > 0 && <><h3>Diễn biến lan truyền</h3>{report.propagation.map((claim, i) => <ClaimView key={i} claim={claim} />)}</>}
          {report.alternatives.length > 0 && <><h3>Giả thuyết khác</h3>{report.alternatives.map((claim, i) => <ClaimView key={i} claim={claim} />)}</>}
          <h3>Giới hạn dữ liệu</h3><ul>{report.gaps.map((gap, i) => <li key={i}>{gap}</li>)}</ul><h3>Bước tiếp theo</h3><ul>{report.next_steps.map((step, i) => <li key={i}>{step}</li>)}</ul>
          <details><summary>Model theo vai trò</summary><ul>{report.models?.map(item => <li key={item.role + item.provider + item.model}>{item.role}: {item.provider} / {item.model}</li>)}</ul></details><footer>Citation đã kiểm tra tính toàn vẹn; mức hỗ trợ nhân quả vẫn cần người đối chiếu. · {report.method === 'full_routed' ? 'Full-Routed' : 'Full'} · {report.budget.llm_calls} LLM / {report.budget.tool_calls} tool calls · {report.usage?.total_tokens ?? 'chưa ghi'} token mới</footer>
        </section> : <section className="card report-placeholder"><h2>Báo cáo xuất hiện tại đây</h2><p>Phiên record/replay sẽ chạy bốn vai trò LangGraph.<br />Chế độ chỉ B1 không tạo báo cáo LLM.</p></section>}
        {!report && correlation && <section className="card"><h2>Dữ liệu còn thiếu</h2><ul>{correlation.gaps.map((gap, i) => <li key={i}>{gap.service ? gap.service + ': ' : ''}{gap.reason}</li>)}</ul></section>}
      </div></div>}
    </>}
    <footer className="workspace-footer">CloudRCA / Local demo <span>Evidence first. Conclusions with limits.</span></footer>
  </main>{evidence && <div className="drawer-backdrop" onClick={() => setEvidence(null)}><section className="drawer" role="dialog" aria-modal="true" aria-label="Nội dung bằng chứng" onClick={e => e.stopPropagation()}><button className="close" autoFocus onClick={() => setEvidence(null)}>Đóng ×</button><div className="eyebrow">SOURCE EVIDENCE</div><h2>Nội dung đối chiếu</h2><code>{evidence.id}</code><p className="note">Nội dung đã che thông tin nhạy cảm. Identity và thời gian được giữ để truy vết.</p><pre>{JSON.stringify(evidence.value, null, 2)}</pre></section></div>}</div>;
}
