'use client';

import { useEffect, useState } from 'react';
import { liveWindows } from './time';
import ServiceGraph from './ServiceGraph';
import Icon, { Logo } from './icons';
import type { GraphEdge } from './graph';

type Incident = { id: string; description: string; service: string | null; status: string; created_at: string };
type Investigation = { id: string; status: string; mode: string; error_code: string | null };
type Claim = { text: string; evidence_ids: string[]; service?: string; mechanism?: string; confidence?: string };
type Finding = { verdict?: string; text?: string; evidence_ids?: string[] };
type PathStep = { action: string; hypothesis_id?: string; service?: string; round?: number; findings?: Finding[]; confirmed?: string; forced?: boolean };
type GraphLink = { caller: string; callee: string; errors: { W: number; B: number }; error_increase: number; evidence_ids: string[] };
type InvestigationPath = { method: string; graph_leads: boolean; hypotheses: { hypothesis_id: string; service: string; mechanism: string }[];
  steps: PathStep[]; stop_reason: string | null; error_frontier: { service: string; error_spans_W: number; error_spans_B: number }[]; growing_links: GraphLink[] };
const ACTION_LABEL: Record<string, string> = { trace: 'Agent trace', context: 'Agent logs/metric', replan: 'Lập lại giả thuyết', synthesize: 'Dừng, viết báo cáo' };
const VERDICT_LABEL: Record<string, string> = { supports: 'ủng hộ', refutes: 'bác bỏ', inconclusive: 'chưa rõ' };
const STOP_LABEL: Record<string, string> = { router_stopped_confirmed: 'đã có giả thuyết được xác nhận', router_stopped_budget: 'hết ngân sách', router_stopped_no_steps: 'không còn bước nào để kiểm' };
type Report = { summary: Claim; root_cause: Claim | null; propagation: Claim[]; alternatives: Claim[]; gaps: string[]; next_steps: string[]; mode: string; method?: string; investigation?: InvestigationPath; data_origin: string; llm_used: boolean; models?: { role: string; provider: string; model: string }[]; usage?: { total_tokens: number }; budget: { llm_calls: number; tool_calls: number } };
type Component = { raw_value: number | null; missing_reason: string | null; evidence_ids: string[] };
type Correlation = { data_origin: string; graph?: { nodes: string[]; edges: GraphEdge[] }; evidence?: Record<string, { error_marked?: boolean }>; b1: { status: string; services: { service: string; score: number | null; partial_score: number | null; components: Record<string, Component> }[] }; gaps: { reason: string; service?: string }[] };
type Event = { id: number; action: string; summary: string; created_at: string };
type Snapshot = Record<string, unknown>;
const COMPONENTS = ['E_own', 'L_self', 'G_log', 'K_k8s', 'M_res'];
const COMPONENT_HINT: Record<string, string> = { E_own: 'Lỗi span của chính service', L_self: 'Độ trễ tự thân', G_log: 'Log lỗi', K_k8s: 'Sự kiện Kubernetes', M_res: 'Tài nguyên CPU/RAM' };
const STATUS_LABEL: Record<string, string> = { open: 'Mở', queued: 'Đang chờ', running: 'Đang chạy', completed: 'Hoàn tất', partial: 'Một phần', failed: 'Thất bại', cancelled: 'Đã hủy', interrupted: 'Gián đoạn' };
const MODE_LABEL: Record<string, string> = { record: 'LLM thật · record', replay: 'Phát lại cassette', snapshot: 'Chỉ B1 · không LLM' };
const vnTime = (value: string, withDate = false) => new Date(value).toLocaleString('vi-VN', withDate
  ? { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' }
  : { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit', second: '2-digit' });
const fmt = (value: number) => String(Number(value.toFixed(3)));

async function api(path: string, body?: unknown) {
  const response = await fetch('/api' + path, { credentials: 'same-origin', cache: 'no-store',
    ...(body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }) });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === 'string' ? error.detail : `Request failed (${response.status})`);
  }
  return response.json();
}

function StatusBadge({ status }: { status: string }) {
  return <span className={'status ' + status} title={STATUS_LABEL[status] ?? status}>{status}</span>;
}

export default function Desk() {
  const [user, setUser] = useState('');
  const [email, setEmail] = useState('demo@localhost');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [incident, setIncident] = useState<Incident | null>(null);
  const [filter, setFilter] = useState('');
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
  function openEvidence(id: string) {
    run(async () => setEvidence({ id, value: await api(`/evidence/${encodeURIComponent(id)}?investigation_id=${active!.id}`) }));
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
    if (!ids.length) return null;
    return <div className="citations">{ids.map(id => <button key={id} className="chip" title={id} onClick={() => openEvidence(id)}>
      <Icon name="link" size={12} />{id.replace('ev:', '').slice(0, 48)}</button>)}</div>;
  }
  function ClaimView({ claim }: { claim: Claim }) {
    return <div className="claim"><p>{claim.text}</p><EvidenceButtons ids={claim.evidence_ids} /></div>;
  }

  function PathView({ path }: { path: InvestigationPath }) {
    const hypothesis = (id?: string, service?: string) => service ?? path.hypotheses.find(item => item.hypothesis_id === id)?.service;
    return <section className="panel path" aria-label="Đường điều tra">
      <div className="section-top"><h2>Đường điều tra</h2><span className="tag">{path.method === 'full_routed' ? 'Full-Routed' : 'Full'}{path.graph_leads ? '' : ' · không dùng đồ thị'}</span></div>
      <p className="hint"><Icon name="info" size={14} />Các bước agent đã chọn và kết quả từng bước. Manh mối từ đồ thị chỉ để chọn chỗ điều tra, không phải bằng chứng nguyên nhân.</p>
      {path.hypotheses.length > 0 && <><h3>Giả thuyết</h3><ul className="plain">{path.hypotheses.map(item => <li key={item.hypothesis_id}><code>{item.hypothesis_id}</code> <b>{item.service}</b> · {item.mechanism}</li>)}</ul></>}
      {(path.error_frontier.length > 0 || path.growing_links.length > 0) && <><h3>Manh mối từ đồ thị</h3><ul className="plain">
        {path.error_frontier.map(item => <li key={'f' + item.service}><span className="lead frontier">frontier</span><b>{item.service}</b>: span lỗi {item.error_spans_B} → {item.error_spans_W} (B → W), không service nào nó gọi tăng lỗi</li>)}
        {path.growing_links.map(link => <li key={link.caller + '>' + link.callee}><span className="lead link">cạnh</span>{link.caller} → <b>{link.callee}</b>: lỗi {link.errors.B} → {link.errors.W}<EvidenceButtons ids={link.evidence_ids} /></li>)}
      </ul></>}
      {path.steps.length > 0 ? <><h3>Các bước của router</h3><ol className="path-steps">{path.steps.map((step, i) => <li key={i} className={'step-' + step.action}>
        <div className="step-head"><strong>{ACTION_LABEL[step.action] ?? step.action}</strong>
          {step.hypothesis_id && <span><code>{step.hypothesis_id}</code> {hypothesis(step.hypothesis_id, step.service)}</span>}
          {step.round && step.round > 1 && <span className="muted small">vòng {step.round}</span>}
          {step.confirmed && <span className="verdict supports">xác nhận {step.confirmed}</span>}
          {step.forced && <span className="muted small">{path.stop_reason ? STOP_LABEL[path.stop_reason] ?? path.stop_reason : 'buộc dừng'}</span>}</div>
        {step.findings?.map((finding, j) => <div key={j} className="step-finding"><span className={'verdict ' + (finding.verdict ?? '')}>{VERDICT_LABEL[finding.verdict ?? ''] ?? finding.verdict ?? '—'}</span>{finding.text}<EvidenceButtons ids={finding.evidence_ids ?? []} /></div>)}
        {step.findings && !step.findings.length && <p className="muted small">Agent không đưa ra kết luận.</p>}
      </li>)}</ol></> : <p className="muted small">Phương pháp Full chạy theo thứ tự cố định: trace rồi logs/metric, có thể lập lại giả thuyết một lần.</p>}
    </section>;
  }

  /* ---------- Login ---------- */
  if (!user) return <main className="login">
    <section className="login-intro">
      <div className="brand"><Logo /><span>CloudRCA<small>Investigation desk</small></span></div>
      <h1>Phân tích nguyên nhân gốc,<br /><em>dựa trên bằng chứng.</em></h1>
      <ol className="login-steps">
        <li><b>01</b><div><strong>Mô tả sự cố</strong><span>Ghi lại biểu hiện người dùng gặp phải.</span></div></li>
        <li><b>02</b><div><strong>Thu và tương quan tín hiệu</strong><span>Traces, logs, sự kiện Kubernetes, tài nguyên.</span></div></li>
        <li><b>03</b><div><strong>Đối chiếu giả thuyết</strong><span>Mỗi phát biểu đều trỏ tới bằng chứng gốc.</span></div></li>
      </ol>
      <div className="swatches" aria-hidden="true"><i /><i /><i /></div>
      <p className="login-foot">Local demo · PostgreSQL · LangGraph · Gemini / Groq / OpenRouter</p>
    </section>
    <form className="login-card" onSubmit={e => { e.preventDefault(); run(async () => { const value = await api('/auth/login', { email, password }); setPassword(''); setUser(value.email); }); }}>
      <h2>Đăng nhập</h2><p className="muted">Tài khoản nằm trong file đăng nhập demo trên máy.</p>
      <label>Email<input type="email" autoComplete="username" value={email} onChange={e => setEmail(e.target.value)} required /></label>
      <label>Mật khẩu<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></label>
      {error && <p role="alert" className="error">{error}</p>}
      <button className="primary" disabled={busy}>Mở bàn điều tra</button>
    </form>
  </main>;

  /* ---------- Derived view data ---------- */
  const shown = incidents.filter(item => (item.description + ' ' + (item.service ?? '')).toLowerCase().includes(filter.trim().toLowerCase()));
  const ranked = correlation ? correlation.b1.services.map(row => ({ ...row, value: row.score ?? row.partial_score })) : [];
  const maxScore = Math.max(0, ...ranked.map(row => row.value ?? 0));
  const top = [...ranked].filter(row => row.value !== null).sort((a, b) => (b.value ?? 0) - (a.value ?? 0))[0];
  const running = ['running', 'queued'].includes(active?.status || '');
  const canStart = !busy && (source === 'snapshot' ? !!snapshot : !!liveStart && !!liveEnd) && !running && !(mode === 'replay' && !replayOf);

  return <div className="shell">
    {/* ---------- Sidebar ---------- */}
    <aside className="sidebar">
      <div className="brand"><Logo /><span>CloudRCA<small>Investigation desk</small></span></div>
      <nav className="main-nav" aria-label="Điều hướng chính">
        <span className="nav-item current" aria-current="page"><Icon name="incidents" />Sự cố<em>{incidents.length}</em></span>
        <a className="nav-item" href="/results"><Icon name="results" />Kết quả thực nghiệm</a>
      </nav>
      <button className="new-incident" onClick={() => { setIncident(null); selectJob(null); setInvestigations([]); }}><Icon name="plus" />Sự cố mới</button>
      <label className="filter"><span className="sr-only">Lọc sự cố</span><Icon name="search" size={14} />
        <input type="search" placeholder="Lọc theo mô tả, service…" value={filter} onChange={e => setFilter(e.target.value)} /></label>
      <div className="nav-label">Danh sách sự cố</div>
      <nav className="incident-list" aria-label="Danh sách sự cố">
        {shown.map(item => <button key={item.id} className={'incident-link' + (incident?.id === item.id ? ' selected' : '')} aria-current={incident?.id === item.id ? 'true' : undefined} onClick={() => setIncident(item)}>
          <span className={'dot ' + item.status} title={STATUS_LABEL[item.status] ?? item.status} />
          <span className="incident-text">{item.description}<small>{item.service || 'Toàn ứng dụng'} · {vnTime(item.created_at, true)}</small></span>
        </button>)}
        {!shown.length && <p className="sidebar-empty">{incidents.length ? 'Không có sự cố khớp bộ lọc.' : 'Chưa có sự cố nào.'}</p>}
      </nav>
      <div className="sidebar-bottom"><span className="user" title={user}>{user}</span>
        <button onClick={() => run(async () => { await api('/auth/logout', {}); setUser(''); setIncident(null); setActive(null); setReport(null); setEvidence(null); })}><Icon name="logout" size={14} />Đăng xuất</button></div>
    </aside>

    {/* ---------- Workspace ---------- */}
    <main className="workspace">
      <header className="topbar">
        <div><span className="crumb">Sự cố <b>/</b> {incident ? <code>{incident.id.slice(0, 8)}</code> : 'Tạo mới'}</span><h1>Bàn điều tra sự cố</h1></div>
        <ul className="health" aria-label="Trạng thái nguồn dữ liệu">
          {sources ? Object.entries(sources).map(([name, state]) => <li key={name} className={state} title={`${name}: ${state}`}><i aria-hidden="true" />{name}</li>)
            : <li className="unknown"><i aria-hidden="true" />Nguồn chưa kiểm tra</li>}
        </ul>
      </header>

      <div className="content">
      {error && <div role="alert" className="error banner"><span>{error}</span><button aria-label="Đóng lỗi" onClick={() => setError('')}><Icon name="close" size={14} /></button></div>}

      {!incident ? <>
        <section className="panel create-card">
          <div className="panel-head"><span className="step">1</span><div><h2>Tạo sự cố</h2><p>Mô tả biểu hiện quan sát được. Không nhập tên cờ lỗi hoặc nhãn đáp án.</p></div></div>
          <form onSubmit={e => { e.preventDefault(); run(async () => { const created = await api('/incidents', { description, service: service || null }); setIncidents([created, ...incidents]); setIncident(created); setDescription(''); }); }}>
            <label className="grow">Biểu hiện<input placeholder="Ví dụ: Người dùng báo checkout lỗi…" value={description} onChange={e => setDescription(e.target.value)} required maxLength={2000} /></label>
            <label className="narrow">Service<input placeholder="Không bắt buộc" value={service} onChange={e => setService(e.target.value)} /></label>
            <button className="primary" disabled={busy}>+ Tạo sự cố</button>
          </form>
        </section>
        <section className="flow" aria-label="Quy trình điều tra">
          <h2>Quy trình điều tra</h2>
          <ol>
            <li><b>1</b><strong>Sự cố</strong><span>Mô tả biểu hiện, chọn service nếu biết.</span></li>
            <li><b>2</b><strong>Phiên điều tra</strong><span>Chọn nguồn dữ liệu (snapshot hoặc GKE live) và chế độ chạy.</span></li>
            <li><b>3</b><strong>Tín hiệu B1</strong><span>Xếp hạng service theo 5 thành phần heuristic, mỗi giá trị có bằng chứng.</span></li>
            <li><b>4</b><strong>Báo cáo RCA</strong><span>Giả thuyết nguyên nhân, lan truyền, giới hạn dữ liệu.</span></li>
          </ol>
        </section>
      </> : <>
        {/* Incident header */}
        <section className="incident-heading">
          <div>
            <span className="eyebrow">Sự cố <code>{incident.id.slice(0, 8)}</code> · {incident.service || 'Toàn ứng dụng'} · tạo lúc {vnTime(incident.created_at, true)}</span>
            <h2>{incident.description}</h2>
          </div>
          <StatusBadge status={active?.status || incident.status} />
        </section>

        {/* Step 2: configure a run */}
        <section className="panel controls-panel">
          <div className="panel-head"><span className="step">2</span><div><h2>Cấu hình phiên điều tra</h2><p>Chọn nguồn dữ liệu và chế độ rồi bắt đầu. Mỗi lần chạy tạo một phiên mới.</p></div></div>
          <div className="controls">
            <label>Nguồn dữ liệu<select value={source === 'gke_live' ? 'gke_live' : String(snapshot?.data_origin || 'synthetic')} onChange={e => { const value = e.target.value; if (value === 'gke_live') { setSource('gke_live'); return; } setSource('snapshot'); if (value === 'synthetic') run(async () => setSnapshot(await api('/demo/snapshot'))); }}>
              <option value="synthetic">Snapshot tổng hợp · demo</option><option value="user_provided_snapshot" disabled>Snapshot đã tải lên</option><option value="gke_live">GKE live · thu trực tiếp</option></select></label>
            {source === 'snapshot' ? <label className="upload">Nhập snapshot JSON<input type="file" accept=".json,application/json" onChange={e => { const file = e.target.files?.[0]; if (file) run(async () => { if (file.size > 10_000_000) throw new Error('File tối đa 10 MB'); const value = JSON.parse(await file.text()); setSnapshot({ ...value, data_origin: 'user_provided_snapshot' }); }); }} /></label>
              : <><label>Bắt đầu sự cố (giờ VN)<input type="datetime-local" value={liveStart} onChange={e => setLiveStart(e.target.value)} required /></label>
                <label>Kết thúc (W tối đa 2 giờ)<input type="datetime-local" value={liveEnd} onChange={e => setLiveEnd(e.target.value)} required /></label></>}
            <label>Chế độ<select value={mode} onChange={e => setMode(e.target.value)}><option value="record">LLM thật + record</option><option value="replay">Replay cassette đã ghi</option><option value="snapshot">Chỉ B1 · không LLM</option></select></label>
            {mode === 'record' && <label>Phương pháp<select value={method} onChange={e => setMethod(e.target.value)}><option value="full_routed">Full-Routed · router tự chọn bước</option><option value="full">Full · thứ tự cố định</option></select></label>}
            {mode === 'replay' && <label>Investigation đã record<input className="mono" value={replayOf} onChange={e => setReplayOf(e.target.value)} placeholder="UUID của phiên record" required /></label>}
            <button className="primary" disabled={!canStart} onClick={() => run(async () => {
              const body = source === 'gke_live' ? { source: 'gke_live', ...liveWindows(liveStart, liveEnd) } : snapshot;
              const job = await api(`/incidents/${incident.id}/investigations`, { ...body, mode, method, replay_of: mode === 'replay' ? replayOf : null });
              selectJob({ ...job, mode }); setInvestigations([{ ...job, mode }, ...investigations]);
            })}><Icon name="play" size={14} />Bắt đầu điều tra</button>
          </div>
          {source === 'gke_live' && <p className="hint"><Icon name="info" size={14} />Baseline B tự lấy từ 20 đến 10 phút trước lúc bắt đầu.</p>}
        </section>

        {/* Session switcher */}
        {investigations.length > 0 && <div className="history">
          <label>Phiên điều tra<select value={active?.id || ''} onChange={e => selectJob(investigations.find(item => item.id === e.target.value) || null)}>
            {investigations.map(item => <option key={item.id} value={item.id}>{item.id.slice(0, 8)} · {item.mode}</option>)}</select></label>
          <code>{active?.id}</code>
          {active && <button className="text-button" disabled={active.mode !== 'record'} title="Chọn phiên record có cassette" onClick={() => { setReplayOf(active.id); setMode('replay'); }}><Icon name="replay" size={14} />Dùng ID cho replay</button>}
        </div>}

        {active && <>
          {/* KPI strip */}
          <section className="kpis" aria-label="Tóm tắt phiên">
            <div><span>Trạng thái</span><strong className={'kpi-status ' + active.status}>{STATUS_LABEL[active.status] ?? active.status}</strong></div>
            <div><span>Chế độ</span><strong className="mode-badge">{active.mode === 'replay' ? 'ĐANG PHÁT LẠI · không gọi API LLM mới' : MODE_LABEL[active.mode] ?? active.mode}</strong></div>
            <div><span>Nguồn dữ liệu</span><strong className="mono">{correlation?.data_origin ?? '—'}</strong></div>
            <div><span>Điểm B1 cao nhất</span><strong>{top ? <>{top.service} <em className="mono">{fmt(top.value!)}</em></> : '—'}</strong></div>
            <div><span>Ngân sách đã dùng</span><strong>{report ? `${report.budget.llm_calls} LLM · ${report.budget.tool_calls} tool` : '—'}</strong></div>
          </section>

          <div className="results">
            <div className="report-column">
              {/* Step 4: report */}
              {report ? <section className="panel report">
                <div className="section-top"><h2>Báo cáo RCA</h2><span className="tag">{report.llm_used ? 'LLM' : 'PARTIAL'}</span></div>
                <div className="summary"><ClaimView claim={report.summary} /></div>
                <h3>Giả thuyết nguyên nhân</h3>
                {report.root_cause ? <div className="root">
                  <div className="root-service"><Icon name="target" size={18} /><span>{report.root_cause.service}</span>{report.root_cause.confidence && <span className={'confidence ' + report.root_cause.confidence}>{report.root_cause.confidence}</span>}</div>
                  {report.root_cause.mechanism && <p className="mechanism">Cơ chế: <code>{report.root_cause.mechanism}</code></p>}
                  <ClaimView claim={report.root_cause} />
                </div> : <p className="note">Chưa đủ bằng chứng để xác định nguyên nhân gốc.</p>}
                {report.propagation.length > 0 && <><h3>Diễn biến lan truyền</h3><ol className="claims numbered">{report.propagation.map((claim, i) => <li key={i}><ClaimView claim={claim} /></li>)}</ol></>}
                {report.alternatives.length > 0 && <><h3>Giả thuyết khác</h3><ul className="claims">{report.alternatives.map((claim, i) => <li key={i}><ClaimView claim={claim} /></li>)}</ul></>}
                <div className="two-col">
                  <div><h3>Giới hạn dữ liệu</h3><ul className="plain">{report.gaps.map((gap, i) => <li key={i}>{gap}</li>)}</ul></div>
                  <div><h3>Bước tiếp theo</h3><ul className="plain">{report.next_steps.map((step, i) => <li key={i}>{step}</li>)}</ul></div>
                </div>
                <details><summary>Model theo vai trò</summary><ul className="plain mono">{report.models?.map(item => <li key={item.role + item.provider + item.model}>{item.role}: {item.provider} / {item.model}</li>)}</ul></details>
                <footer>Citation đã kiểm tra tính toàn vẹn; mức hỗ trợ nhân quả vẫn cần người đối chiếu. · {report.method === 'full_routed' ? 'Full-Routed' : 'Full'} · {report.budget.llm_calls} LLM / {report.budget.tool_calls} tool calls · {report.usage?.total_tokens ?? 'chưa ghi'} token mới</footer>
              </section> : null}
              {report?.investigation && <PathView path={report.investigation} />}
              {report ? null : <section className="panel report-placeholder">
                <h2>{running ? 'Đang điều tra…' : 'Chưa có báo cáo RCA'}</h2>
                <p>Phiên record/replay chạy các agent LangGraph (Full-Routed: router tự chọn bước) rồi tạo báo cáo tại đây. Chế độ chỉ B1 không tạo báo cáo LLM.</p>
              </section>}

              {/* Step 3: correlation */}
              {correlation && <section className="panel">
                <div className="section-top"><h2>Tín hiệu tương quan</h2><span className="tag">B1 · {correlation.b1.status}</span></div>
                <p className="hint"><Icon name="info" size={14} />Điểm là heuristic trên snapshot, chưa chứng minh nguyên nhân. Bấm vào giá trị để xem bằng chứng.</p>
                <div className="table-wrap"><table className="b1">
                  <thead><tr><th scope="col">Service</th><th scope="col">Điểm</th>{COMPONENTS.map(key => <th key={key} scope="col" className="num"><abbr title={COMPONENT_HINT[key]}>{key}</abbr></th>)}</tr></thead>
                  <tbody>{ranked.map(row => <tr key={row.service} className={top?.service === row.service ? 'top' : undefined}>
                    <th scope="row">{row.service}</th>
                    <td className="score" title={row.score === null && row.partial_score !== null ? 'Điểm tạm: chỉ cộng thành phần có dữ liệu' : undefined}>
                      <span className="score-val">{row.score ?? (row.partial_score !== null ? `${fmt(row.partial_score)} (tạm)` : '—')}</span>
                      {row.value !== null && maxScore > 0 && <span className="bar" aria-hidden="true"><span style={{ width: `${(row.value / maxScore) * 100}%` }} /></span>}</td>
                    {COMPONENTS.map(key => { const part = row.components[key]; return <td key={key} className="num" title={part.missing_reason || 'Giá trị thô'}>
                      <button className={'cell-button' + (part.raw_value === null ? ' missing' : '')} disabled={!part.evidence_ids.length} onClick={() => openEvidence(part.evidence_ids[0])}>{part.raw_value === null ? 'thiếu' : fmt(part.raw_value)}</button></td>; })}
                  </tr>)}</tbody>
                </table></div>
                <p className="legend">{COMPONENTS.map(key => <span key={key}><code>{key}</code> {COMPONENT_HINT[key]}</span>)}</p>
                {correlation.b1.status !== 'complete' && <p className="note">Chưa đủ thành phần: xếp hạng tạm theo các thành phần có dữ liệu; thành phần thiếu không được điền bằng 0 và trọng số không bị chia lại.</p>}
                {correlation.graph && <><h3>Sơ đồ gọi service</h3><ServiceGraph nodes={correlation.graph.nodes} edges={correlation.graph.edges} evidence={correlation.evidence ?? {}}
                  partial={Object.fromEntries(ranked.map(row => [row.service, row.value]))} onOpenEvidence={openEvidence}
                  frontier={report?.investigation?.error_frontier.map(item => item.service) ?? []}
                  growing={report?.investigation?.growing_links.map(link => link.caller + '>' + link.callee) ?? []} /></>}
              </section>}

              {!report && correlation && correlation.gaps.length > 0 && <section className="panel"><h2>Dữ liệu còn thiếu</h2><ul className="plain">{correlation.gaps.map((gap, i) => <li key={i}>{gap.service ? <b>{gap.service}: </b> : null}{gap.reason}</li>)}</ul></section>}
            </div>

            {/* Progress timeline */}
            <aside className="panel progress" aria-label="Tiến trình">
              <div className="section-top"><h2>Tiến trình</h2>{running && <button className="danger" disabled={busy} onClick={() => run(async () => setActive(await api(`/investigations/${active.id}/cancel`, {})))}>Hủy phiên</button>}</div>
              {running && <p className="pulse" role="status">Đang xử lý · tự cập nhật mỗi 2 giây</p>}
              <ol className="timeline">{events.map(event => <li key={event.id}><time>{vnTime(event.created_at)}</time><div><strong>{event.action}</strong><p>{event.summary}</p></div></li>)}</ol>
              {!events.length && <p className="muted small">Chưa có sự kiện.</p>}
              {active.error_code && <p role="alert" className="error">{active.error_code}</p>}
              {['interrupted', 'failed', 'cancelled'].includes(active.status) && <p className="muted small">Bạn có thể bắt đầu phiên mới với snapshot đang chọn.</p>}
            </aside>
          </div>
        </>}
      </>}
      </div>
      <footer className="workspace-footer">CloudRCA · Local demo<span>Bằng chứng trước, kết luận có giới hạn.</span></footer>
    </main>

    {evidence && <div className="drawer-backdrop" onClick={() => setEvidence(null)}>
      <section className="drawer" role="dialog" aria-modal="true" aria-label="Nội dung bằng chứng" onClick={e => e.stopPropagation()}>
        <div className="drawer-head"><div><span className="eyebrow">Bằng chứng gốc</span><h2>Nội dung đối chiếu</h2></div><button className="close" autoFocus onClick={() => setEvidence(null)}>Đóng<Icon name="close" size={14} /></button></div>
        <code className="evidence-id">{evidence.id}</code>
        <p className="note">Nội dung đã che thông tin nhạy cảm. Identity và thời gian được giữ để truy vết.</p>
        <pre>{JSON.stringify(evidence.value, null, 2)}</pre>
      </section>
    </div>}
  </div>;
}
