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
type InvestigationPath = { method: string; hypotheses: { hypothesis_id: string; service: string; mechanism: string }[];
  steps: PathStep[]; stop_reason: string | null; error_frontier: { service: string; error_spans_W: number; error_spans_B: number }[]; growing_links: GraphLink[] };
const ACTION_LABEL: Record<string, string> = { trace: 'Agent trace', context: 'Agent logs/metric', replan: 'Lập lại giả thuyết', synthesize: 'Dừng, viết báo cáo' };
const VERDICT_LABEL: Record<string, string> = { supports: 'ủng hộ', refutes: 'bác bỏ', inconclusive: 'chưa rõ' };
const STOP_LABEL: Record<string, string> = { router_stopped_confirmed: 'đã có giả thuyết được xác nhận', router_stopped_budget: 'hết ngân sách', router_stopped_no_steps: 'không còn bước nào để kiểm' };
type Report = { summary: Claim; root_cause: Claim | null; propagation: Claim[]; alternatives: Claim[]; gaps: string[]; next_steps: string[]; mode: string; method?: string; investigation?: InvestigationPath; data_origin: string; llm_used: boolean; models?: { role: string; provider: string; model: string }[]; usage?: { total_tokens: number }; budget: { llm_calls: number; tool_calls: number } };
type Component = { raw_value: number | null; normalized_value?: number | null; weighted_value?: number | null; missing_reason: string | null; evidence_ids: string[]; calculation?: Record<string, any> };
type Correlation = { data_origin: string; graph?: { nodes: string[]; edges: GraphEdge[] }; evidence?: Record<string, { error_marked?: boolean }>; b1: { status: string; weights?: Record<string, number>; lambda?: number; normalization?: Record<string, { maximum: number | null; max_services: string[] }>; services: { service: string; score: number | null; partial_score: number | null; components: Record<string, Component>; P_prop?: Component; available_weight?: number }[] }; gaps: { reason: string; service?: string }[] };
type ExperimentCase = { case: string; description: string; split: string; difficulty: string; root_service: string; mechanism: string };
type Event = { id: number; action: string; summary: string; created_at: string };
type Snapshot = Record<string, unknown>;
const COMPONENTS = ['E_own', 'L_self', 'G_log', 'K_k8s', 'M_res'];
const COMPONENT_HINT: Record<string, string> = { E_own: 'Lỗi span của chính service', L_self: 'Độ trễ tự thân', G_log: 'Log lỗi', K_k8s: 'Sự kiện Kubernetes', M_res: 'Tài nguyên CPU/RAM' };
const STATUS_LABEL: Record<string, string> = { open: 'Mở', queued: 'Đang chờ', running: 'Đang chạy', completed: 'Đã có kết luận', partial: 'Chưa đủ bằng chứng để kết luận', failed: 'Thất bại', cancelled: 'Đã hủy', interrupted: 'Gián đoạn' };
const CONFIDENCE_LABEL: Record<string, string> = { high: 'cao', medium: 'trung bình', low: 'thấp' };
const COMPONENT_EXPLAIN: Record<string, string> = {
  E_own: 'Tỉ lệ span lỗi do chính service gây ra trong cửa sổ sự cố (không tính lỗi chỉ lan từ service nó gọi).',
  L_self: 'Độ trễ tự thân p95 tăng bao nhiêu µs so với baseline (thời gian service tự xử lý, trừ phần chờ service khác).',
  G_log: 'Số mẫu log lỗi mới xuất hiện trong cửa sổ sự cố mà baseline không có (gom mẫu bằng Drain3).',
  K_k8s: 'Số sự kiện Kubernetes bất thường trong cửa sổ sự cố (pod restart, unhealthy, OOM…).',
  M_res: 'CPU/RAM trong cửa sổ sự cố cao hơn baseline bao nhiêu độ lệch chuẩn (z-score dương lớn nhất).' };
// System gap codes -> plain Vietnamese; unknown codes are shown as they are.
const GAP_TEXT: [RegExp, string][] = [
  [/^drain3_not_installed$/, 'Chưa cài Drain3 nên thiếu thành phần log (G_log).'],
  [/^logs_not_provided$/, 'Snapshot không có log.'],
  [/^no_spans_in_analysis_window$/, 'Không có span nào trong cửa sổ sự cố.'],
  [/^insufficient_metric_samples$/, 'Không đủ mẫu metric để so với baseline.'],
  [/^missing_pod_for_time_match$|^no_service_pod_time_match$/, 'Không ghép được log với pod theo thời gian.'],
  [/^span_not_found$/, 'Log trỏ tới span không có trong snapshot.'],
  [/^metric citation removed/, 'Đã gỡ bằng chứng metric không cao hơn baseline.'],
  [/^propagation claim removed: no_error_span_in_W/, 'Đã gỡ một bước lan truyền: không có span lỗi trong cửa sổ sự cố.'],
  [/^propagation claim removed: no_observed_call_link/, 'Đã gỡ một bước lan truyền: hai service không có liên kết gọi quan sát được.'],
  [/^propagation claims removed: invalid citations/, 'Đã gỡ bước lan truyền dẫn bằng chứng không hợp lệ.'],
  [/^alternatives claims removed/, 'Đã gỡ giả thuyết khác dẫn bằng chứng không hợp lệ.'],
  [/^Root-cause claim removed/, 'Đã gỡ kết luận nguyên nhân gốc vì bằng chứng không hợp lệ.'],
  [/^Summary citations removed/, 'Đã gỡ bằng chứng không hợp lệ ở phần tóm tắt.'],
  [/^Fewer than two telemetry source types/, 'Nguyên nhân gốc chỉ dựa trên một loại dữ liệu, nên độ tin cậy bị hạ xuống thấp.'],
  [/^router_stopped_confirmed$/, 'Router dừng vì đã có giả thuyết được xác nhận.'],
  [/^router_stopped_budget$/, 'Router dừng vì hết ngân sách.'],
  [/^router_stopped_no_steps$/, 'Router dừng vì không còn bước nào để kiểm.'],
  [/^router_fallback$/, 'Router trả lời không hợp lệ một lần, hệ thống tự chọn bước kế tiếp.'],
  [/^root_cause_from_confirmed_hypothesis$/, 'Kết luận lấy từ giả thuyết đã được agent xác nhận.'],
  [/^coordinator_hypotheses_missing_b1_used$/, 'Coordinator không đưa giả thuyết, dùng Top của B1.'],
  [/^feedback_round_used$/, 'Đã dùng một vòng lập lại giả thuyết.'],
  [/^llm_fallback:/, 'Một lượt LLM đã chuyển sang provider dự phòng.'],
  [/^quota_exhausted|_quota/, 'Hết quota LLM.'],
  [/^report_validation_failed$/, 'Báo cáo không qua được kiểm tra sau một lượt sửa.'],
  [/^agent_output_invalid$/, 'Agent trả về dữ liệu không đúng định dạng.'] ];
const gapLabel = (gap: string) => GAP_TEXT.find(([pattern]) => pattern.test(gap))?.[1] ?? gap;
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
  return <span className={'status ' + status} title={status}>{STATUS_LABEL[status] ?? status}</span>;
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
  const [source, setSource] = useState<'snapshot' | 'gke_live' | 'case'>('snapshot');
  const [cases, setCases] = useState<ExperimentCase[]>([]);
  const [caseName, setCaseName] = useState('');
  const [caseOfRun, setCaseOfRun] = useState<ExperimentCase | null>(null);
  const [liveStart, setLiveStart] = useState('');
  const [liveEnd, setLiveEnd] = useState('');
  const [sources, setSources] = useState<Record<string, string> | null>(null);
  const [replayOf, setReplayOf] = useState('');
  const [events, setEvents] = useState<Event[]>([]);
  const [report, setReport] = useState<Report | null>(null);
  const [correlation, setCorrelation] = useState<Correlation | null>(null);
  const [evidence, setEvidence] = useState<{ id: string; value: unknown } | null>(null);
  const [scoreOf, setScoreOf] = useState<string | null>(null);
  const [configOpen, setConfigOpen] = useState(false);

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
    // Real experiment snapshots come first; the synthetic snapshot is only offered when none exist (tests, fresh clone).
    api('/experiments/cases').then((rows: ExperimentCase[]) => { setCases(rows); if (rows.length) { setSource('case'); setCaseName(rows[0].case); } }).catch(() => {});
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
    let alive = true, busy = false, done = false;
    const id = active.id;
    async function refresh() {
      if (busy || done) return;  // one request at a time; a finished run is loaded once, not every 2 s
      busy = true;
      try {
        const [status, progress] = await Promise.all([api(`/investigations/${id}`), api(`/investigations/${id}/events`)]);
        if (!alive) return;
        setActive(status); setEvents(progress);
        if (!['queued', 'running'].includes(status.status)) {
          done = true;
          const [corr, rca] = await Promise.all([
            api(`/investigations/${id}/correlation`).catch(() => null), api(`/investigations/${id}/report`).catch(() => null)]);
          if (alive) { setCorrelation(corr); setReport(rca); }
          const matched = await api(`/investigations/${id}/case`).catch(() => null);
          if (alive) setCaseOfRun(matched);
        }
      } catch (e) { if (alive) setError(e instanceof Error ? e.message : 'Connection unavailable'); }
      finally { busy = false; }
    }
    setReport(null); setCorrelation(null); setEvents([]); setCaseOfRun(null);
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

  /** How one B1 score is built: component value -> normalized (÷ max over services) -> × weight, then the propagation discount. */
  function ScoreBreakdown({ service }: { service: string }) {
    const row = correlation?.b1.services.find(item => item.service === service);
    if (!correlation || !row) return null;
    const weights = correlation.b1.weights ?? {}, lambda = correlation.b1.lambda ?? 0.5, norm = correlation.b1.normalization ?? {};
    const detail = (key: string, part: Component) => {
      const c = part.calculation ?? {};
      if (key === 'E_own' && c.denominator !== undefined) return `${c.numerator}/${c.denominator} span trong W là lỗi tự thân`;
      if (key === 'L_self' && c.window_p95_us !== undefined) return `p95 W ${c.window_p95_us} µs − p95 B ${c.baseline_p95_us} µs`;
      if (key === 'G_log' && c.new_templates) return `${c.new_templates.length} mẫu log lỗi mới (B: ${c.baseline_log_count} log, W: ${c.window_log_count} log)`;
      if (key === 'K_k8s' && c.abnormal_uids) return `${c.abnormal_uids.length} sự kiện bất thường trong W`;
      if (key === 'M_res' && c.resources) return Object.entries(c.resources as Record<string, any>).map(([name, r]) => r.missing_reason
        ? `${name.toUpperCase()}: thiếu` : `${name.toUpperCase()} W ${fmt(r.window_mean)} vs B ${fmt(r.baseline_mean)} (σ ${fmt(r.baseline_population_stddev)}) → z ${fmt(r.positive_z)}`).join(' · ');
      return '';
    };
    const used = COMPONENTS.filter(key => row.components[key]?.weighted_value != null);
    const subtotal = used.reduce((sum, key) => sum + (row.components[key].weighted_value ?? 0), 0);
    const prop = row.P_prop?.raw_value, pc = row.P_prop?.calculation ?? {};
    const final = row.score ?? row.partial_score;
    return <div className="score-breakdown" aria-live="polite">
      <div className="section-top"><h3>Cách tính điểm của {service}</h3><button className="text-button" onClick={() => setScoreOf(null)}><Icon name="close" size={12} />Đóng</button></div>
      <table><thead><tr><th>Thành phần</th><th>Số liệu B → W</th><th className="num">Giá trị</th><th className="num">÷ lớn nhất</th><th className="num">Chuẩn hoá</th><th className="num">× trọng số</th><th className="num">= Điểm</th></tr></thead>
        <tbody>{COMPONENTS.map(key => { const part = row.components[key]; const max = norm[key]?.maximum; return <tr key={key} className={part.raw_value === null ? 'missing' : undefined}>
          <th title={COMPONENT_EXPLAIN[key]}>{key}</th>
          <td>{part.raw_value === null ? gapLabel(part.missing_reason ?? '') : detail(key, part)}</td>
          <td className="num">{part.raw_value === null ? '—' : fmt(part.raw_value)}</td>
          <td className="num">{max == null ? '—' : fmt(max)}</td>
          <td className="num">{part.normalized_value == null ? '—' : fmt(part.normalized_value)}</td>
          <td className="num">{weights[key] ?? '—'}</td>
          <td className="num">{part.weighted_value == null ? 'không tính' : fmt(part.weighted_value)}</td></tr>; })}</tbody></table>
      <ol className="plain formula">
        <li>Cộng các thành phần có dữ liệu: <b>{used.map(key => fmt(row.components[key].weighted_value ?? 0)).join(' + ') || '0'} = {fmt(subtotal)}</b>{used.length < COMPONENTS.length && <> (thiếu {COMPONENTS.filter(key => !used.includes(key)).join(', ')}, không điền 0)</>}</li>
        <li>Hệ số lan truyền P_prop = {prop == null ? 'thiếu' : <><b>{fmt(prop)}</b>{pc.denominator !== undefined && <> ({pc.numerator}/{pc.denominator} span lỗi của service này có span con lỗi ở service khác, tức là có thể chỉ bị lan tới)</>}</>}</li>
        <li>Điểm = {fmt(subtotal)} × (1 − {lambda} × {prop == null ? '?' : fmt(prop)}) = <b>{final == null ? '—' : fmt(final)}</b>{row.score == null && final != null && ' (điểm tạm vì thiếu thành phần)'}</li>
      </ol>
      <p className="muted small">"÷ lớn nhất": mỗi thành phần được chia cho giá trị lớn nhất của nó trong các service, nên service cao nhất được 1. Điểm cao chỉ là tín hiệu để điều tra, không phải kết luận.</p>
    </div>;
  }

  function PathView({ path }: { path: InvestigationPath }) {
    const hypothesis = (id?: string, service?: string) => service ?? path.hypotheses.find(item => item.hypothesis_id === id)?.service;
    return <section className="panel path" aria-label="Đường điều tra">
      <div className="section-top"><h2>Đường điều tra</h2><span className="tag">{path.method === 'full_routed' ? 'Full-Routed' : 'Full'}</span></div>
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
  const canStart = !busy && (source === 'snapshot' ? !!snapshot : source === 'case' ? !!caseName : !!liveStart && !!liveEnd) && !running && !(mode === 'replay' && !replayOf);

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
          {cases.length > 0 && <div className="from-case">
            <span>Hoặc tạo từ một <b>ca thực nghiệm thật</b> (snapshot đã chụp từ GKE):</span>
            {cases.map(item => <button key={item.case} className="chip-button" disabled={busy} title={item.description} onClick={() => run(async () => {
              const created = await api('/incidents', { description: item.description, service: null });
              setIncidents([created, ...incidents]); setIncident(created); setSource('case'); setCaseName(item.case); setConfigOpen(true); })}>
              {item.case} <small>{item.split}</small></button>)}
          </div>}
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

        {/* Session switcher */}
        {investigations.length > 0 && <div className="history">
          <label>Phiên điều tra<select value={active?.id || ''} onChange={e => selectJob(investigations.find(item => item.id === e.target.value) || null)}>
            {investigations.map(item => <option key={item.id} value={item.id}>{item.id.slice(0, 8)} · {MODE_LABEL[item.mode] ?? item.mode}</option>)}</select></label>
          <code>{active?.id}</code>
          {active && <button className="text-button" disabled={active.mode !== 'record'} title="Chọn phiên record có cassette" onClick={() => { setReplayOf(active.id); setMode('replay'); setConfigOpen(true); }}><Icon name="replay" size={14} />Dùng ID cho replay</button>}
        </div>}

        {active && <>
          {/* 1. Conclusion first: root cause -> confidence/status -> evidence */}
          {report ? <section className="panel report verdict-panel">
            <div className="section-top"><h2>Kết luận</h2><span className={'status ' + active.status}>{STATUS_LABEL[active.status] ?? active.status}</span></div>
            {report.root_cause ? <div className="root">
              <span className="eyebrow">Nguyên nhân gốc (giả thuyết)</span>
              <div className="root-service"><Icon name="target" size={18} /><span>{report.root_cause.service}</span>
                {report.root_cause.confidence && <span className={'confidence ' + report.root_cause.confidence}>Độ tin cậy: {CONFIDENCE_LABEL[report.root_cause.confidence] ?? report.root_cause.confidence}</span>}</div>
              {report.root_cause.mechanism && <p className="mechanism">Cơ chế: {report.root_cause.mechanism}</p>}
              <ClaimView claim={report.root_cause} />
            </div> : <div className="root empty-root"><span className="eyebrow">Nguyên nhân gốc</span><p><b>Chưa đủ bằng chứng để kết luận.</b> Xem bảng tín hiệu B1 và đường điều tra bên dưới để biết nên kiểm tiếp ở đâu.</p></div>}
            {caseOfRun && <div className={'answer ' + (report.root_cause?.service === caseOfRun.root_service ? 'hit' : 'miss')}>
              <span>Đáp án thật của ca <b>{caseOfRun.case}</b>: <code>{caseOfRun.root_service}</code></span>
              <strong>{report.root_cause?.service === caseOfRun.root_service ? '✓ Khớp' : report.root_cause ? '✗ Không khớp' : '— Chưa kết luận'}</strong>
              <small>Chỉ hiển thị cho người xem để đối chiếu; agent không bao giờ thấy đáp án. Cơ chế: {caseOfRun.mechanism}</small></div>}
            <h3>Tóm tắt</h3>
            <div className="summary"><ClaimView claim={report.summary} /></div>
            {report.propagation.length > 0 && <><h3>Diễn biến lan truyền</h3><ol className="claims numbered">{report.propagation.map((claim, i) => <li key={i}><ClaimView claim={claim} /></li>)}</ol></>}
            {report.alternatives.length > 0 && <><h3>Giả thuyết khác</h3><ul className="claims">{report.alternatives.map((claim, i) => <li key={i}><ClaimView claim={claim} /></li>)}</ul></>}
            {report.next_steps.length > 0 && <><h3>Bước tiếp theo</h3><ul className="plain">{report.next_steps.map((step, i) => <li key={i}>{step}</li>)}</ul></>}
            <details><summary>Giới hạn dữ liệu ({report.gaps.length})</summary><ul className="plain">{report.gaps.map((gap, i) => <li key={i} title={gap}>{gapLabel(gap)}</li>)}</ul></details>
            <footer>Bằng chứng đã được kiểm: ID có thật, nằm trong cửa sổ sự cố, metric cao hơn baseline. Mức hỗ trợ nhân quả vẫn cần người đối chiếu.</footer>
          </section> : <section className="panel report-placeholder">
            <h2>{running ? 'Đang điều tra…' : active.mode === 'snapshot' ? 'Chế độ chỉ B1: không có báo cáo LLM' : 'Chưa có báo cáo'}</h2>
            <p>{running ? 'Các agent đang kiểm giả thuyết. Tiến trình chi tiết nằm ở cuối trang.' : 'Xem bảng tín hiệu B1 bên dưới; chạy chế độ "LLM thật + record" để có báo cáo.'}</p>
          </section>}

          {report?.investigation && <PathView path={report.investigation} />}

          {/* 2. Deterministic signals (B1) */}
          {correlation && <section className="panel">
            <div className="section-top"><h2>Tín hiệu tương quan (B1)</h2><span className="tag">{correlation.b1.status === 'complete' ? 'đủ 5 thành phần' : 'thiếu thành phần'}</span></div>
            <p className="hint"><Icon name="info" size={14} />Điểm là heuristic, chưa chứng minh nguyên nhân. Bấm vào <b>điểm</b> để xem cách tính; bấm vào giá trị thành phần để xem bằng chứng; rê chuột lên tên cột để xem giải thích.</p>
            <div className="table-wrap"><table className="b1">
              <thead><tr><th scope="col">Service</th><th scope="col">Điểm</th>{COMPONENTS.map(key => <th key={key} scope="col" className="num" title={COMPONENT_EXPLAIN[key]}><abbr title={COMPONENT_EXPLAIN[key]}>{key}</abbr></th>)}</tr></thead>
              <tbody>{ranked.map(row => <tr key={row.service} className={(top?.service === row.service ? 'top' : '') + (scoreOf === row.service ? ' selected' : '')}>
                <th scope="row">{row.service}</th>
                <td className="score">
                  <button className="score-button" title="Xem cách tính điểm" aria-expanded={scoreOf === row.service} onClick={() => setScoreOf(scoreOf === row.service ? null : row.service)}>
                    <span className="score-val">{row.score ?? (row.partial_score !== null ? `${fmt(row.partial_score)} (tạm)` : '—')}</span>
                    {row.value !== null && maxScore > 0 && <span className="bar" aria-hidden="true"><span style={{ width: `${(row.value / maxScore) * 100}%` }} /></span>}</button></td>
                {COMPONENTS.map(key => { const part = row.components[key]; return <td key={key} className="num" title={part.missing_reason ? gapLabel(part.missing_reason) : 'Giá trị thô · bấm để xem bằng chứng'}>
                  <button className={'cell-button' + (part.raw_value === null ? ' missing' : '')} disabled={!part.evidence_ids.length} onClick={() => openEvidence(part.evidence_ids[0])}>{part.raw_value === null ? 'thiếu' : fmt(part.raw_value)}</button></td>; })}
              </tr>)}</tbody>
            </table></div>
            {scoreOf && <ScoreBreakdown service={scoreOf} />}
            {correlation.b1.status !== 'complete' && <p className="note">Chưa đủ thành phần: xếp hạng tạm theo các thành phần có dữ liệu; thành phần thiếu không được điền bằng 0 và trọng số không bị chia lại.</p>}
            {correlation.graph && <><h3>Sơ đồ gọi service</h3><ServiceGraph nodes={correlation.graph.nodes} edges={correlation.graph.edges} evidence={correlation.evidence ?? {}}
              partial={Object.fromEntries(ranked.map(row => [row.service, row.value]))} onOpenEvidence={openEvidence}
              frontier={report?.investigation?.error_frontier.map(item => item.service) ?? []}
              growing={report?.investigation?.growing_links.map(link => link.caller + '>' + link.callee) ?? []} /></>}
            {!report && correlation.gaps.length > 0 && <details><summary>Dữ liệu còn thiếu ({correlation.gaps.length})</summary><ul className="plain">{correlation.gaps.map((gap, i) => <li key={i}>{gap.service ? <b>{gap.service}: </b> : null}{gapLabel(gap.reason)}</li>)}</ul></details>}
          </section>}

          {/* 3. Technical details, collapsed unless a run is in progress */}
          <details className="panel progress-details" open={running || undefined}>
            <summary><b>Tiến trình và chi tiết phiên</b>{running && <span className="pulse" role="status"> · đang xử lý, tự cập nhật mỗi 2 giây</span>}</summary>
            <section className="kpis" aria-label="Tóm tắt phiên">
              <div><span>Chế độ</span><strong className="mode-badge">{active.mode === 'replay' ? 'Phát lại · không gọi API LLM mới' : MODE_LABEL[active.mode] ?? active.mode}</strong></div>
              <div><span>Phương pháp</span><strong>{report?.method === 'full_routed' ? 'Full-Routed' : report ? 'Full' : '—'}</strong></div>
              <div><span>Nguồn dữ liệu</span><strong className="mono">{correlation?.data_origin ?? '—'}</strong></div>
              <div><span>Điểm B1 cao nhất</span><strong>{top ? <>{top.service} <em className="mono">{fmt(top.value!)}</em></> : '—'}</strong></div>
              <div><span>Ngân sách đã dùng</span><strong>{report ? `${report.budget.llm_calls} LLM · ${report.budget.tool_calls} tool · ${report.usage?.total_tokens ?? '?'} token` : '—'}</strong></div>
            </section>
            {running && <button className="danger" disabled={busy} onClick={() => run(async () => setActive(await api(`/investigations/${active.id}/cancel`, {})))}>Hủy phiên</button>}
            <ol className="timeline">{events.map(event => <li key={event.id}><time>{vnTime(event.created_at)}</time><div><strong>{event.action}</strong><p>{event.summary}</p></div></li>)}</ol>
            {!events.length && <p className="muted small">Chưa có sự kiện.</p>}
            {active.error_code && <p role="alert" className="error">{gapLabel(active.error_code)}</p>}
            {['interrupted', 'failed', 'cancelled'].includes(active.status) && <p className="muted small">Bạn có thể bắt đầu phiên mới với snapshot đang chọn.</p>}
            {report && <details><summary>Model theo vai trò</summary><ul className="plain mono">{report.models?.map(item => <li key={item.role + item.provider + item.model}>{item.role}: {item.provider} / {item.model}</li>)}</ul></details>}
          </details>
        </>}

        {/* 4. Configure a new run: open when there is nothing to show yet */}
        <details className="panel controls-panel" open={configOpen || !active || undefined} onToggle={e => setConfigOpen((e.target as HTMLDetailsElement).open)}>
          <summary className="panel-head"><span className="step">2</span><div><h2>{active ? 'Chạy phiên điều tra mới' : 'Cấu hình phiên điều tra'}</h2><p>Chọn nguồn dữ liệu và chế độ rồi bắt đầu. Mỗi lần chạy tạo một phiên mới.</p></div></summary>
          <div className="controls">
            <label>Nguồn dữ liệu<select value={source === 'case' ? 'case:' + caseName : source === 'gke_live' ? 'gke_live' : String(snapshot?.data_origin || 'synthetic')} onChange={e => { const value = e.target.value;
              if (value.startsWith('case:')) { setSource('case'); setCaseName(value.slice(5)); return; }
              if (value === 'gke_live') { setSource('gke_live'); return; } setSource('snapshot'); if (value === 'synthetic') run(async () => setSnapshot(await api('/demo/snapshot'))); }}>
              {cases.length > 0 && <optgroup label="Ca thực nghiệm thật (snapshot GKE)">{cases.map(item => <option key={item.case} value={'case:' + item.case}>{item.case} · {item.split}</option>)}</optgroup>}
              <option value="gke_live">GKE live · thu trực tiếp</option>
              <option value="user_provided_snapshot" disabled={snapshot?.data_origin !== 'user_provided_snapshot'}>Snapshot JSON đã tải lên</option>
              {cases.length === 0 && <option value="synthetic">Snapshot tổng hợp · chỉ để kiểm thử</option>}</select></label>
            {source === 'case' ? <p className="case-note">{cases.find(item => item.case === caseName)?.description}<small>Snapshot đã đóng băng, che tên cờ lỗi; agent không thấy đáp án.</small></p> : source === 'snapshot' ? <label className="upload">Nhập snapshot JSON<input type="file" accept=".json,application/json" onChange={e => { const file = e.target.files?.[0]; if (file) run(async () => { if (file.size > 10_000_000) throw new Error('File tối đa 10 MB'); const value = JSON.parse(await file.text()); setSnapshot({ ...value, data_origin: 'user_provided_snapshot' }); }); }} /></label>
              : <><label>Bắt đầu sự cố (giờ VN)<input type="datetime-local" value={liveStart} onChange={e => setLiveStart(e.target.value)} required /></label>
                <label>Kết thúc (W tối đa 2 giờ)<input type="datetime-local" value={liveEnd} onChange={e => setLiveEnd(e.target.value)} required /></label></>}
            <label>Chế độ<select value={mode} onChange={e => setMode(e.target.value)}><option value="record">LLM thật + record</option><option value="replay">Replay cassette đã ghi</option><option value="snapshot">Chỉ B1 · không LLM</option></select></label>
            {mode === 'record' && <label>Phương pháp<select value={method} onChange={e => setMethod(e.target.value)}><option value="full_routed">Full-Routed · router tự chọn bước</option><option value="full">Full · thứ tự cố định</option></select></label>}
            {mode === 'replay' && <label>Investigation đã record<input className="mono" value={replayOf} onChange={e => setReplayOf(e.target.value)} placeholder="UUID của phiên record" required /></label>}
            <button className="primary" disabled={!canStart} onClick={() => run(async () => {
              const body = source === 'gke_live' ? { source: 'gke_live', ...liveWindows(liveStart, liveEnd) } : source === 'case' ? { source: 'experiment_case', case: caseName } : snapshot;
              const job = await api(`/incidents/${incident.id}/investigations`, { ...body, mode, method, replay_of: mode === 'replay' ? replayOf : null });
              selectJob({ ...job, mode }); setInvestigations([{ ...job, mode }, ...investigations]); setConfigOpen(false);
            })}><Icon name="play" size={14} />Bắt đầu điều tra</button>
          </div>
          {source === 'gke_live' && <p className="hint"><Icon name="info" size={14} />Baseline B tự lấy từ 20 đến 10 phút trước lúc bắt đầu.</p>}
        </details>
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
