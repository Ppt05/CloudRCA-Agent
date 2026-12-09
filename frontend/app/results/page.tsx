'use client';

import { useEffect, useState } from 'react';

type Row = { case: string; split: string; difficulty: string; config: string; truth: string; ranking: string[];
  hit_rank: number | null; citation_validity: number | null; total_tokens: number; seconds: number; partial: boolean };
type Aggregate = { config: string; split?: string; difficulty?: string; n: number; 'AC@1': number; 'AC@3': number;
  'Avg@5': number; citation_validity: number | null; mean_tokens: number; mean_seconds: number; partial_rate: number;
  mechanism_score: number | null };
type Results = { generated_at: string; git_commit: string; rows: Row[];
  summary: { by_config_split: Aggregate[]; by_config_difficulty: Aggregate[]; note: string; warnings?: string[] } };
const CONFIGS = ['B0', 'B1', 'B2', 'Full', 'Full-Routed', 'Full-Routed-NoGraph'];
const pct = (value: number) => `${Math.round(value * 100)}%`;
const num = (value: number | null, digits = 2) => (value === null || value === undefined ? '—' : value.toFixed(digits));

function AggregateTable({ rows, group }: { rows: Aggregate[]; group: 'split' | 'difficulty' }) {
  return <div className="table-wrap"><table><thead><tr><th>Cấu hình</th><th>{group === 'split' ? 'Tập' : 'Độ khó'}</th><th>n</th>
    <th>AC@1</th><th>AC@3</th><th>Avg@5</th><th>Citation hợp lệ</th><th>Token TB</th><th>Giây TB</th><th>% partial</th><th>Điểm cơ chế</th></tr></thead>
    <tbody>{rows.map(row => <tr key={row.config + row[group]}><th>{row.config}</th><td>{row[group]}</td><td>{row.n}</td>
      <td>{pct(row['AC@1'])}</td><td>{pct(row['AC@3'])}</td><td>{num(row['Avg@5'])}</td>
      <td>{row.citation_validity === null ? '—' : pct(row.citation_validity)}</td><td>{Math.round(row.mean_tokens)}</td>
      <td>{num(row.mean_seconds, 1)}</td><td>{pct(row.partial_rate)}</td><td>{num(row.mechanism_score, 1)}</td></tr>)}</tbody></table></div>;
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

  return <main className="results-page"><header><a href="/">← Bàn điều tra</a><span className="outline-tag">EXPERIMENT A</span></header>
    <div className="eyebrow">KẾT QUẢ THỰC NGHIỆM</div><h1>So sánh B0 · B1 · B2 · Full</h1>
    {!results ? <p className="muted">{message}</p> : <>
      <p className="note">{results.summary.note} Dev và test được tách riêng; chỉ tập test phản ánh cấu hình đã khóa.</p>
      <p className="muted">Tạo lúc {new Date(results.generated_at).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })} · commit {results.git_commit.slice(0, 10)}</p>
      {results.summary.warnings?.map(warning => <p key={warning} className="error">{warning}</p>)}
      <section className="card"><h2>Theo cấu hình và tập</h2><AggregateTable rows={results.summary.by_config_split} group="split" /></section>
      <section className="card"><h2>Theo độ khó (tập test)</h2><AggregateTable rows={results.summary.by_config_difficulty} group="difficulty" /></section>
      <section className="card"><h2>Từng ca</h2><p className="muted">Top-3 của mỗi cấu hình; ✓ kèm hạng khi đáp án nằm trong Top-5.</p>
        <div className="table-wrap"><table><thead><tr><th>Ca</th><th>Tập</th><th>Đáp án</th>{CONFIGS.map(config => <th key={config}>{config}</th>)}</tr></thead>
          <tbody>{cases.map(row => <tr key={row.case}><th>{row.case}</th><td>{row.split}</td><td>{row.truth}</td>
            {CONFIGS.map(config => { const item = cell(row.case, config); return <td key={config}>{!item ? '—' : <>
              <span className={item.hit_rank ? 'hit' : 'miss'}>{item.hit_rank ? `✓ #${item.hit_rank}` : '✗'}</span>
              <small>{item.ranking.slice(0, 3).join(' › ') || 'không có xếp hạng'}</small></>}</td>; })}</tr>)}</tbody></table></div>
      </section></>}
  </main>;
}
