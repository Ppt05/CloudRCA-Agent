'use client';

import { useEffect, useState } from 'react';
import Icon from '../icons';

type Row = { case: string; split: string; difficulty: string; config: string; truth: string; ranking: string[];
  hit_rank: number | null; citation_validity: number | null; total_tokens: number; seconds: number; partial: boolean; stale?: string };
type Aggregate = { config: string; split?: string; difficulty?: string; n: number; 'AC@1': number; 'AC@3': number;
  'Avg@5': number; citation_validity: number | null; mean_tokens: number; mean_seconds: number; partial_rate: number;
  mechanism_score: number | null };
type Results = { generated_at: string; git_commit: string; rows: Row[];
  summary: { by_config_split: Aggregate[]; by_config_difficulty: Aggregate[]; note: string; warnings?: string[]; stale?: { case: string; config: string; split: string; stale: string }[] } };
const CONFIGS = ['B0', 'B1', 'B2', 'Single-Agent', 'Full', 'Full-Routed-NoGraph', 'Full-Routed-NoValidator', 'Full-Routed'];
const pct = (value: number) => `${Math.round(value * 100)}%`;
const num = (value: number | null, digits = 2) => (value === null || value === undefined ? '—' : value.toFixed(digits));

// Accuracy cells carry an inline bar so the eye can compare configs down a column.
function Pct({ value }: { value: number }) {
  return <span className="pct">{pct(value)}<span className="bar" aria-hidden="true"><span style={{ width: `${Math.round(value * 100)}%` }} /></span></span>;
}

function AggregateTable({ rows, group }: { rows: Aggregate[]; group: 'split' | 'difficulty' }) {
  return <div className="table-wrap"><table><thead><tr><th scope="col">Cấu hình</th><th scope="col">{group === 'split' ? 'Tập' : 'Độ khó'}</th><th scope="col" className="num">n</th>
    <th scope="col">AC@1</th><th scope="col">AC@3</th><th scope="col" className="num">Avg@5</th><th scope="col" className="num">Citation hợp lệ</th><th scope="col" className="num">Token TB</th>
    <th scope="col" className="num">Giây TB</th><th scope="col" className="num" title="Tỉ lệ báo cáo chưa đủ bằng chứng để kết luận">% chưa kết luận</th><th scope="col" className="num">Điểm cơ chế</th></tr></thead>
    <tbody>{rows.map(row => <tr key={row.config + row[group]}><th scope="row"><span className={'cfg cfg-' + row.config}>{row.config}</span></th><td>{row[group]}</td><td className="num">{row.n}</td>
      <td><Pct value={row['AC@1']} /></td><td><Pct value={row['AC@3']} /></td><td className="num">{num(row['Avg@5'])}</td>
      <td className="num">{row.citation_validity === null ? '—' : pct(row.citation_validity)}</td><td className="num">{Math.round(row.mean_tokens).toLocaleString('vi-VN')}</td>
      <td className="num">{num(row.mean_seconds, 1)}</td><td className="num">{pct(row.partial_rate)}</td><td className="num">{num(row.mechanism_score, 1)}</td></tr>)}</tbody></table></div>;
}

export default function ResultsPage() {
  const [results, setResults] = useState<Results | null>(null);
  const [message, setMessage] = useState('Đang tải…');

  useEffect(() => {
    fetch('/api/experiments/results', { credentials: 'same-origin', cache: 'no-store' }).then(async response => {
      if (response.status === 401) { setMessage('Cần đăng nhập ở trang chính trước.'); return; }
      const body = await response.json().catch(() => ({}));
      if (!response.ok) { setMessage(typeof body.detail === 'string' ? body.detail : `Không tải được (${response.status})`); return; }
      setResults(body);
    }).catch(() => setMessage('Không kết nối được API.'));
  }, []);

  const cases = results ? Array.from(new Map(results.rows.map(row => [row.case, row])).values())
    .sort((a, b) => a.split.localeCompare(b.split) || a.case.localeCompare(b.case)) : [];
  const cell = (caseName: string, config: string) => results?.rows.find(row => row.case === caseName && row.config === config);
  const testRows = results?.summary.by_config_split.filter(row => row.split === 'test') ?? [];

  return <main className="results-page">
    <header className="results-top"><a href="/"><Icon name="back" size={14} />Bàn điều tra</a><span className="tag">Experiment A</span></header>
    <span className="eyebrow">Kết quả thực nghiệm</span><h1>So sánh B0 · B1 · B2 · Full-Routed và các ablation</h1>
    {!results ? <p className="muted">{message}</p> : <>
      <p className="meta">Tạo lúc {new Date(results.generated_at).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })} · commit <code>{results.git_commit.slice(0, 10)}</code></p>
      <p className="note">{results.summary.note} Dev và test được tách riêng; chỉ tập test phản ánh cấu hình đã khóa.</p>
      {results.summary.stale && results.summary.stale.length > 0 && <p className="note">Có {results.summary.stale.length} kết quả chạy bằng pipeline cũ ({Array.from(new Set(results.summary.stale.map(item => item.config))).join(', ')}): không tính vào bảng, hiện là “cũ” ở bảng từng ca. Cần chạy lại.</p>}
      {results.summary.warnings?.map(warning => <p key={warning} className="error">{warning}</p>)}
      {testRows.length > 0 && <section className="kpis" aria-label="AC@1 trên tập test">{testRows.map(row => <div key={row.config}>
        <span>{row.config} · AC@1 (test)</span><strong>{pct(row['AC@1'])}</strong><small>AC@3 {pct(row['AC@3'])} · n={row.n}</small></div>)}</section>}
      <section className="panel"><h2>Theo cấu hình và tập</h2><AggregateTable rows={results.summary.by_config_split} group="split" /></section>
      <section className="panel"><h2>Theo độ khó (tập test)</h2><AggregateTable rows={results.summary.by_config_difficulty} group="difficulty" /></section>
      <section className="panel"><h2>Từng ca</h2><p className="hint"><Icon name="info" size={14} />Top-3 của mỗi cấu hình; ✓ kèm hạng khi đáp án nằm trong Top-5.</p>
        <div className="table-wrap"><table className="cases"><thead><tr><th scope="col">Ca</th><th scope="col">Tập</th><th scope="col">Đáp án</th>{CONFIGS.map(config => <th key={config} scope="col">{config}</th>)}</tr></thead>
          <tbody>{cases.map(row => <tr key={row.case}><th scope="row">{row.case}</th><td>{row.split}</td><td><code>{row.truth}</code></td>
            {CONFIGS.map(config => { const item = cell(row.case, config); return <td key={config}>{!item ? '—' : item.stale ? <span className="muted" title={item.stale}>cũ · cần chạy lại</span> : <>
              <span className={item.hit_rank ? 'hit' : 'miss'}>{item.hit_rank ? `✓ #${item.hit_rank}` : '✗'}</span>
              <small>{item.ranking.slice(0, 3).join(' › ') || 'không có xếp hạng'}</small></>}</td>; })}</tr>)}</tbody></table></div>
      </section></>}
  </main>;
}
