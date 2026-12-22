import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import {
  Loader, Search, Check, X, Sparkles, Download, Upload, Trash2, RefreshCw, KeyRound, Ban,
  UserCheck, History, UserPlus, Megaphone, AlertCircle, FileText, Plus,
} from 'lucide-react';

export const API = 'http://127.0.0.1:8000';

// ── Shared helpers ────────────────────────────────────────────────────────────

export async function apiCall(token, path, { method = 'GET', body, form, raw = false } = {}) {
  const headers = { Authorization: `Bearer ${token}` };
  let payload;
  if (form) payload = form;
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
  const res = await fetch(`${API}${path}`, { method, headers, body: payload });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const d = await res.json();
      if (d.detail) msg = typeof d.detail === 'string' ? d.detail : JSON.stringify(d.detail);
    } catch { /* keep default message */ }
    throw new Error(msg);
  }
  if (raw) return res;
  if (res.status === 204) return null;
  return res.json();
}

function useFetch(token, path) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const reload = useCallback(async () => {
    setLoading(true); setError('');
    try { setData(await apiCall(token, path)); }
    catch (e) { setError(e.message); }
    finally { setLoading(false); }
  }, [token, path]);
  useEffect(() => { reload(); }, [reload]);
  return { data, loading, error, reload, setData };
}

// Backend sends naive UTC timestamps – mark them as UTC before formatting
const fmtDate = (d) => {
  if (!d) return '—';
  const s = String(d);
  const t = new Date(/Z$|[+-]\d\d:\d\d$/.test(s) ? s : `${s}Z`);
  return isNaN(t) ? '—' : t.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
};

const inputCls = 'bg-stone-800 border border-stone-600 text-white text-sm rounded-lg px-3 py-2 focus:ring-amber-500 focus:border-amber-500 placeholder-stone-500';
const btnPrimary = 'flex items-center gap-2 bg-amber-600 hover:bg-amber-500 disabled:opacity-50 text-white text-sm font-semibold px-4 py-2 rounded-lg transition';
const btnGhost = 'flex items-center gap-2 border border-stone-600 text-stone-300 hover:bg-stone-700 disabled:opacity-50 text-sm px-3 py-2 rounded-lg transition';

const Spinner = () => <div className="flex justify-center py-16"><Loader className="w-6 h-6 text-amber-500 animate-spin" /></div>;

const ErrorBox = ({ message, onRetry }) => (
  <div className="flex items-center gap-3 bg-red-900/30 border border-red-800 text-red-300 text-sm rounded-xl px-4 py-3">
    <AlertCircle className="w-4 h-4 shrink-0" /><span className="flex-1">{message}</span>
    {onRetry && <button onClick={onRetry} className="underline">Retry</button>}
  </div>
);

const Card = ({ title, action, children, className = '' }) => (
  <div className={`bg-stone-800 border border-stone-700 rounded-2xl p-5 ${className}`}>
    {(title || action) && (
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-white font-semibold text-sm">{title}</h3>{action}
      </div>
    )}
    {children}
  </div>
);

const Stat = ({ label, value, sub, tone = 'text-white' }) => (
  <div className="bg-stone-800 border border-stone-700 rounded-2xl p-4">
    <p className="text-stone-400 text-xs uppercase tracking-wide">{label}</p>
    <p className={`text-2xl font-black mt-1 ${tone}`}>{value ?? '—'}</p>
    {sub && <p className="text-stone-500 text-xs mt-1">{sub}</p>}
  </div>
);

const Pill = ({ children, tone = 'amber' }) => {
  const tones = {
    amber: 'text-amber-400 bg-amber-500/10', green: 'text-green-400 bg-green-500/10',
    red: 'text-red-400 bg-red-500/10', stone: 'text-stone-300 bg-stone-600/40', blue: 'text-sky-400 bg-sky-500/10',
  };
  return <span className={`inline-block text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded ${tones[tone]}`}>{children}</span>;
};

function Confirm({ message, confirmLabel = 'Confirm', onConfirm, onCancel }) {
  return (
    <div className="fixed inset-0 z-40 bg-black/60 flex items-center justify-center px-4">
      <motion.div initial={{ scale: 0.9, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
        className="bg-stone-800 border border-stone-700 rounded-2xl p-6 max-w-sm w-full shadow-2xl">
        <p className="text-white text-sm mb-6">{message}</p>
        <div className="flex gap-3">
          <button onClick={onCancel} className="flex-1 py-2 rounded-lg border border-stone-600 text-stone-300 text-sm hover:bg-stone-700 transition">Cancel</button>
          <button onClick={onConfirm} className="flex-1 py-2 rounded-lg bg-red-700 hover:bg-red-600 text-white text-sm font-semibold transition">{confirmLabel}</button>
        </div>
      </motion.div>
    </div>
  );
}

const SourceChip = ({ r }) => r ? (
  <span className="inline-flex items-center gap-1 text-[11px] text-sky-300 bg-sky-500/10 border border-sky-500/20 rounded px-2 py-0.5">
    <FileText className="w-3 h-3" />{r.doc}{r.article ? ` · Art. ${r.article}` : ''}{r.page ? ` · p.${r.page}` : ''}
  </span>
) : null;

// ═══════════════════════════════════════════════════════════════════════════════
// Analytics
// ═══════════════════════════════════════════════════════════════════════════════
export function AnalyticsTab({ token }) {
  const { data, loading, error, reload } = useFetch(token, '/admin/analytics');
  if (loading) return <Spinner />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  const { totals, dau, topics, hardest, rag } = data;
  const maxDau = Math.max(1, ...dau.map(d => d.users));

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat label="Learners" value={totals.users} sub={totals.blocked ? `${totals.blocked} blocked` : 'none blocked'} />
        <Stat label="Adaptive answers" value={totals.attempts} />
        <Stat label="Overall accuracy" value={totals.accuracy != null ? `${totals.accuracy}%` : '—'} tone="text-amber-400" />
        <Stat label="Question bank" value={totals.questions.approved}
          sub={`${totals.questions.pending} pending · ${totals.questions.rejected} rejected`} tone="text-green-400" />
        <Stat label="Chatbot questions (7d)" value={rag.questions_7d} sub={`${rag.questions_total} all-time`} />
        <Stat label="Low-confidence answers" value={rag.low_confidence_pct != null ? `${rag.low_confidence_pct}%` : '—'}
          sub="retrieval found weak evidence" tone={rag.low_confidence_pct > 30 ? 'text-red-400' : 'text-white'} />
        <Stat label="Avg chat latency" value={rag.avg_latency_ms != null ? `${rag.avg_latency_ms} ms` : '—'} />
        <Stat label="PDF quizzes generated" value={totals.pdf_quizzes} />
      </div>

      <Card title="Daily active learners (last 14 days)">
        <div className="flex items-end gap-1.5 h-32">
          {dau.map(d => (
            <div key={d.date} className="flex-1 flex flex-col items-center justify-end h-full group" title={`${d.date}: ${d.users}`}>
              <span className="text-[10px] text-stone-400 opacity-0 group-hover:opacity-100">{d.users}</span>
              <div className="w-full bg-gradient-to-t from-amber-700 to-amber-500 rounded-t"
                style={{ height: `${Math.max(3, (d.users / maxDau) * 100)}%`, opacity: d.users ? 1 : 0.25 }} />
              <span className="text-[9px] text-stone-500 mt-1">{d.date.slice(8)}</span>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid lg:grid-cols-2 gap-6">
        <Card title="Accuracy & mastery by topic">
          {topics.length === 0 ? <p className="text-stone-500 text-sm">No adaptive answers yet.</p> : (
            <div className="space-y-3">
              {topics.map(t => (
                <div key={t.topic}>
                  <div className="flex justify-between text-xs text-stone-300 mb-1">
                    <span>{t.topic} <span className="text-stone-500">· {t.attempts} answers · {t.learners} learners</span></span>
                    <span>{t.accuracy}% acc{t.avg_mastery != null ? ` · ${t.avg_mastery}% mastery` : ''}</span>
                  </div>
                  <div className="h-2 bg-stone-700 rounded-full overflow-hidden">
                    <div className="h-full bg-amber-500" style={{ width: `${t.accuracy}%` }} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card title="Hardest questions (≥3 attempts)">
          {hardest.length === 0 ? <p className="text-stone-500 text-sm">Not enough data yet.</p> : (
            <ul className="space-y-3">
              {hardest.map(h => (
                <li key={h.id} className="flex gap-3 items-start">
                  <span className="text-red-400 font-bold text-sm w-12 shrink-0">{h.accuracy}%</span>
                  <div className="min-w-0">
                    <p className="text-white text-sm leading-snug">{h.question}</p>
                    <p className="text-stone-500 text-xs">{h.category} · {h.attempts} attempts · difficulty {h.difficulty_b > 0 ? '+' : ''}{h.difficulty_b}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      {rag.top_sources.length > 0 && (
        <Card title="Most-cited documents in chatbot answers">
          <div className="flex flex-wrap gap-2">
            {rag.top_sources.map(([name, n]) => <Pill key={name} tone="blue">{name} · {n}</Pill>)}
          </div>
        </Card>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// Moderation queue + RAG-grounded AI drafting
// ═══════════════════════════════════════════════════════════════════════════════
export function ModerationTab({ token, showToast, categories }) {
  const [status, setStatus] = useState('pending');
  const { data, loading, error, reload } = useFetch(token, `/admin/questions?status=${status}`);
  const [selected, setSelected] = useState(new Set());
  const [gen, setGen] = useState({ topic: 'Fundamental Rights', difficulty: 'medium', count: 5 });
  const [generating, setGenerating] = useState(false);

  useEffect(() => { setSelected(new Set()); }, [status]);

  const act = async (ids, action) => {
    try {
      if (ids.length === 1) await apiCall(token, `/admin/questions/${ids[0]}/review`, { method: 'POST', body: { action } });
      else await apiCall(token, '/admin/questions/bulk-review', { method: 'POST', body: { ids, action } });
      showToast(`${ids.length} question(s) ${action === 'approve' ? 'approved' : action === 'reject' ? 'rejected' : 'moved to pending'}.`);
      setSelected(new Set());
      reload();
    } catch (e) { showToast(e.message, 'error'); }
  };

  const generate = async () => {
    setGenerating(true);
    try {
      const r = await apiCall(token, '/admin/questions/generate', { method: 'POST', body: { ...gen, count: Number(gen.count) } });
      showToast(`Drafted ${r.created.length} question(s) for review${r.skipped ? ` (${r.skipped} skipped)` : ''}.`);
      setStatus('pending');
      reload();
    } catch (e) { showToast(e.message, 'error'); }
    finally { setGenerating(false); }
  };

  const toggle = (id) => setSelected(prev => { const n = new Set(prev); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const list = data || [];

  return (
    <div className="space-y-5">
      <Card title="Draft questions with AI (grounded in your PDFs)">
        <div className="flex flex-wrap gap-3 items-end">
          <div className="flex-1 min-w-[180px]">
            <label className="text-xs text-stone-400">Topic</label>
            <input list="mod-cats" value={gen.topic} onChange={e => setGen(g => ({ ...g, topic: e.target.value }))} className={`${inputCls} w-full`} />
            <datalist id="mod-cats">{categories.map(c => <option key={c} value={c} />)}</datalist>
          </div>
          <div>
            <label className="text-xs text-stone-400">Difficulty</label>
            <select value={gen.difficulty} onChange={e => setGen(g => ({ ...g, difficulty: e.target.value }))} className={`${inputCls} block`}>
              <option>easy</option><option>medium</option><option>hard</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-stone-400">How many</label>
            <input type="number" min={1} max={10} value={gen.count} onChange={e => setGen(g => ({ ...g, count: e.target.value }))} className={`${inputCls} w-20 block`} />
          </div>
          <button onClick={generate} disabled={generating || gen.topic.trim().length < 3} className={btnPrimary}>
            {generating ? <Loader className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />} Generate drafts
          </button>
        </div>
        <p className="text-stone-500 text-xs mt-3">
          Questions are written from passages retrieved from the constitutional PDFs and saved as <b>pending</b>. Learners never see them until you approve.
        </p>
      </Card>

      <div className="flex flex-wrap items-center gap-3">
        <div className="flex gap-1 bg-stone-800 border border-stone-700 rounded-lg p-1">
          {['pending', 'approved', 'rejected'].map(s => (
            <button key={s} onClick={() => setStatus(s)}
              className={`px-3 py-1.5 rounded-md text-xs font-semibold capitalize transition ${status === s ? 'bg-amber-600 text-white' : 'text-stone-400 hover:text-white'}`}>{s}</button>
          ))}
        </div>
        {selected.size > 0 && (
          <div className="flex gap-2 ml-auto">
            {status !== 'approved' && <button onClick={() => act([...selected], 'approve')} className={btnPrimary}><Check className="w-4 h-4" /> Approve {selected.size}</button>}
            {status !== 'rejected' && <button onClick={() => act([...selected], 'reject')} className={btnGhost}><X className="w-4 h-4" /> Reject {selected.size}</button>}
          </div>
        )}
        {list.length > 0 && selected.size === 0 && (
          <button onClick={() => setSelected(new Set(list.map(q => q.id)))} className="ml-auto text-xs text-stone-400 hover:text-white underline">Select all</button>
        )}
      </div>

      {loading ? <Spinner /> : error ? <ErrorBox message={error} onRetry={reload} /> : list.length === 0 ? (
        <p className="text-center text-stone-500 py-12 text-sm">Nothing {status} right now.</p>
      ) : (
        <div className="space-y-3">
          {list.map(q => (
            <div key={q.id} className="bg-stone-700 border border-stone-600 rounded-xl px-4 py-3 flex gap-3">
              <input type="checkbox" checked={selected.has(q.id)} onChange={() => toggle(q.id)} className="mt-1 accent-amber-500" />
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap gap-2 mb-1">
                  <Pill>{q.category}</Pill><Pill tone="stone">{q.difficulty}</Pill>
                  {q.source !== 'admin' && <Pill tone="blue">{q.source}</Pill>}
                </div>
                <p className="text-white text-sm leading-snug">{q.question}</p>
                <ol className="mt-2 grid sm:grid-cols-2 gap-x-4 gap-y-1">
                  {q.options.map((o, i) => (
                    <li key={i} className={`text-xs ${i === q.correct ? 'text-green-400 font-semibold' : 'text-stone-400'}`}>{'ABCD'[i]}. {o}</li>
                  ))}
                </ol>
                {q.explanation && <p className="text-stone-400 text-xs mt-2 italic">{q.explanation}</p>}
                {q.source_ref && <div className="mt-2"><SourceChip r={q.source_ref} /></div>}
              </div>
              <div className="flex flex-col gap-2 shrink-0">
                {q.status !== 'approved' && <button onClick={() => act([q.id], 'approve')} title="Approve" className="text-green-400 hover:text-green-300"><Check className="w-5 h-5" /></button>}
                {q.status !== 'rejected' && <button onClick={() => act([q.id], 'reject')} title="Reject" className="text-red-400 hover:text-red-300"><X className="w-5 h-5" /></button>}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// CSV import / export
// ═══════════════════════════════════════════════════════════════════════════════
const CSV_TEMPLATE =
  'question,option_a,option_b,option_c,option_d,correct,category,difficulty,explanation\n' +
  '"Which Article abolishes untouchability?",Article 15,Article 16,Article 17,Article 18,C,Fundamental Rights,easy,"Article 17 abolishes untouchability."\n';

function download(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = name; a.click();
  URL.revokeObjectURL(url);
}

export function ImportExportTab({ token, showToast }) {
  const [file, setFile] = useState(null);
  const [report, setReport] = useState(null);
  const [busy, setBusy] = useState(false);

  const run = async (dry) => {
    if (!file) return;
    setBusy(true);
    try {
      const form = new FormData(); form.append('file', file);
      const r = await apiCall(token, `/admin/questions/import?dry_run=${dry}`, { method: 'POST', form });
      setReport(r);
      if (!dry) { showToast(`Imported ${r.inserted} question(s).`); setFile(null); }
    } catch (e) { showToast(e.message, 'error'); setReport(null); }
    finally { setBusy(false); }
  };

  const exportCsv = async (status) => {
    try {
      const res = await apiCall(token, `/admin/questions/export${status ? `?status=${status}` : ''}`, { raw: true });
      download(await res.blob(), `quiz_questions${status ? `_${status}` : ''}.csv`);
    } catch (e) { showToast(e.message, 'error'); }
  };

  return (
    <div className="space-y-6">
      <Card title="Import questions from CSV">
        <p className="text-stone-400 text-xs mb-4">
          Columns: <code className="text-amber-400">question, option_a, option_b, option_c, option_d, correct (A–D), category, difficulty, explanation</code>.
          Every file is validated first (dry run) – nothing is saved until you confirm. Duplicates are skipped automatically.
        </p>
        <div className="flex flex-wrap gap-3 items-center">
          <button onClick={() => download(new Blob([CSV_TEMPLATE], { type: 'text/csv' }), 'question_template.csv')} className={btnGhost}>
            <Download className="w-4 h-4" /> Template
          </button>
          <input type="file" accept=".csv,text/csv" onChange={e => { setFile(e.target.files[0] || null); setReport(null); }}
            className="text-sm text-stone-300 file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:bg-stone-700 file:text-stone-200 hover:file:bg-stone-600" />
          <button onClick={() => run(true)} disabled={!file || busy} className={btnGhost}>
            {busy ? <Loader className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />} Validate
          </button>
          <button onClick={() => run(false)} disabled={!file || busy || !report || report.valid === 0 || !report.dry_run} className={btnPrimary}>
            <Upload className="w-4 h-4" /> Import {report?.dry_run ? report.valid : ''}
          </button>
        </div>

        {report && (
          <div className="mt-5 space-y-3">
            <div className="flex flex-wrap gap-2">
              <Pill tone="green">{report.valid} valid</Pill>
              <Pill tone={report.errors.length ? 'red' : 'stone'}>{report.errors.length} errors</Pill>
              <Pill tone="stone">{report.duplicates.length} duplicates</Pill>
              <Pill tone="stone">{report.total_rows} rows</Pill>
              {!report.dry_run && <Pill tone="blue">{report.inserted} inserted</Pill>}
            </div>
            {report.errors.length > 0 && (
              <ul className="text-xs text-red-300 bg-red-900/20 border border-red-900 rounded-lg p-3 space-y-1 max-h-40 overflow-auto">
                {report.errors.map((e, i) => <li key={i}>Row {e.row}: {e.error}</li>)}
              </ul>
            )}
            {report.preview.length > 0 && (
              <ul className="text-xs text-stone-300 bg-stone-900/40 border border-stone-700 rounded-lg p-3 space-y-1">
                {report.preview.map((p, i) => <li key={i}>• {p.question} <span className="text-stone-500">({p.category}, {p.difficulty})</span></li>)}
              </ul>
            )}
          </div>
        )}
      </Card>

      <Card title="Export question bank">
        <div className="flex flex-wrap gap-3">
          <button onClick={() => exportCsv('')} className={btnGhost}><Download className="w-4 h-4" /> All questions</button>
          <button onClick={() => exportCsv('approved')} className={btnGhost}><Download className="w-4 h-4" /> Approved only</button>
          <button onClick={() => exportCsv('pending')} className={btnGhost}><Download className="w-4 h-4" /> Pending only</button>
        </div>
      </Card>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// PDF library (feeds the RAG chatbot)
// ═══════════════════════════════════════════════════════════════════════════════
export function PdfTab({ token, showToast, isSuper }) {
  const { data, loading, error, reload } = useFetch(token, '/admin/pdfs');
  const [uploading, setUploading] = useState(false);
  const [target, setTarget] = useState(null);
  const [reindexing, setReindexing] = useState(false);

  const upload = async (file) => {
    if (!file) return;
    setUploading(true);
    try {
      const form = new FormData(); form.append('file', file);
      const r = await apiCall(token, '/admin/pdfs', { method: 'POST', form });
      showToast(`${r.replaced ? 'Replaced' : 'Added'} ${r.name} – ${r.chunks} passages indexed.`);
      reload();
    } catch (e) { showToast(e.message, 'error'); }
    finally { setUploading(false); }
  };

  const remove = async () => {
    try { await apiCall(token, `/admin/pdfs/${encodeURIComponent(target)}`, { method: 'DELETE' }); showToast('PDF removed and index rebuilt.'); reload(); }
    catch (e) { showToast(e.message, 'error'); }
    finally { setTarget(null); }
  };

  const reindex = async () => {
    setReindexing(true);
    try { const s = await apiCall(token, '/admin/rag/reindex', { method: 'POST' }); showToast(`Index rebuilt: ${s.chunks} passages.`); reload(); }
    catch (e) { showToast(e.message, 'error'); }
    finally { setReindexing(false); }
  };

  return (
    <div className="space-y-5">
      {target && <Confirm message={`Remove ${target}? The chatbot will stop citing it.`} confirmLabel="Remove" onConfirm={remove} onCancel={() => setTarget(null)} />}
      <div className="flex flex-wrap gap-3 items-center">
        <label className={`${btnPrimary} cursor-pointer`}>
          {uploading ? <Loader className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />} Upload PDF
          <input type="file" accept="application/pdf,.pdf" className="hidden" disabled={uploading}
            onChange={e => { upload(e.target.files[0]); e.target.value = ''; }} />
        </label>
        <button onClick={reindex} disabled={reindexing} className={btnGhost}>
          <RefreshCw className={`w-4 h-4 ${reindexing ? 'animate-spin' : ''}`} /> Rebuild index
        </button>
        <p className="text-stone-500 text-xs">Text-based PDFs up to 25 MB. They become searchable by the chatbot and the question generator immediately.</p>
      </div>
      {loading ? <Spinner /> : error ? <ErrorBox message={error} onRetry={reload} /> : (
        <div className="grid sm:grid-cols-2 gap-3">
          {data.map(p => (
            <div key={p.name} className="bg-stone-800 border border-stone-700 rounded-xl p-4 flex gap-3">
              <FileText className="w-8 h-8 text-amber-500 shrink-0" />
              <div className="flex-1 min-w-0">
                <p className="text-white text-sm font-medium truncate" title={p.name}>{p.name}</p>
                <p className="text-stone-400 text-xs mt-1">{p.pages ?? '?'} pages · {p.size_kb} KB · {p.chunks} passages indexed</p>
                <p className="text-stone-500 text-xs">Updated {fmtDate(p.modified)}</p>
              </div>
              {isSuper && <button onClick={() => setTarget(p.name)} className="text-stone-400 hover:text-red-400 self-start" title="Remove"><Trash2 className="w-4 h-4" /></button>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// RAG console – inspect retrieval & see what students ask
// ═══════════════════════════════════════════════════════════════════════════════
export function RagTab({ token, showToast }) {
  const stats = useFetch(token, '/admin/rag/stats');
  const [onlyLow, setOnlyLow] = useState(false);
  const logs = useFetch(token, `/admin/rag/logs?only_low=${onlyLow}`);
  const [q, setQ] = useState('');
  const [hits, setHits] = useState(null);
  const [busy, setBusy] = useState(false);

  const search = async () => {
    if (q.trim().length < 2) return;
    setBusy(true);
    try { setHits(await apiCall(token, `/admin/rag/search?q=${encodeURIComponent(q)}&k=5`)); }
    catch (e) { showToast(e.message, 'error'); }
    finally { setBusy(false); }
  };

  return (
    <div className="space-y-6">
      {stats.data && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Stat label="Indexed passages" value={stats.data.chunks} />
          <Stat label="Documents" value={Object.keys(stats.data.documents).length} />
          <Stat label="Retrieval" value={stats.data.dense ? 'Hybrid' : 'BM25'} sub={stats.data.dense ? 'BM25 + embeddings (RRF)' : 'lexical + article boost'} />
          <Stat label="Index build" value={`${stats.data.build_seconds}s`} sub={stats.data.source === 'cache' ? 'loaded from cache' : 'rebuilt'} />
        </div>
      )}

      <Card title="Retrieval tester">
        <div className="flex gap-3">
          <input value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => e.key === 'Enter' && search()}
            placeholder='Try: "Article 21A", "how is the President impeached", "tenth schedule"' className={`${inputCls} flex-1`} />
          <button onClick={search} disabled={busy} className={btnPrimary}>
            {busy ? <Loader className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />} Search
          </button>
        </div>
        {hits && (
          <ol className="mt-4 space-y-3">
            {hits.length === 0 && <li className="text-stone-500 text-sm">No passages matched.</li>}
            {hits.map((h, i) => (
              <li key={h.id} className="bg-stone-900/40 border border-stone-700 rounded-xl p-3">
                <div className="flex flex-wrap items-center gap-2 mb-1">
                  <span className="text-amber-400 font-bold text-sm">#{i + 1}</span>
                  <SourceChip r={{ doc: h.doc_label, article: h.article, page: h.page }} />
                  {h.article_match && <Pill tone="green">article match</Pill>}
                  <span className="text-stone-500 text-xs ml-auto">bm25 {h.score} · coverage {Math.round(h.coverage * 100)}%</span>
                </div>
                {h.title && <p className="text-stone-300 text-xs font-semibold mb-1">{h.title}</p>}
                <p className="text-stone-400 text-xs leading-relaxed">{h.snippet}</p>
              </li>
            ))}
          </ol>
        )}
      </Card>

      <Card title="Recent student questions"
        action={<label className="flex items-center gap-2 text-xs text-stone-400"><input type="checkbox" className="accent-amber-500" checked={onlyLow} onChange={e => setOnlyLow(e.target.checked)} /> only low-confidence</label>}>
        {logs.loading ? <Spinner /> : (logs.data || []).length === 0 ? <p className="text-stone-500 text-sm">No questions logged yet.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-stone-500 uppercase"><tr><th className="py-2 pr-3">When</th><th className="pr-3">Question</th><th className="pr-3">Top source</th><th className="pr-3">Coverage</th><th>ms</th></tr></thead>
              <tbody className="text-stone-300">
                {logs.data.map(l => (
                  <tr key={l.id} className="border-t border-stone-700">
                    <td className="py-2 pr-3 whitespace-nowrap text-stone-500">{fmtDate(l.ts)}</td>
                    <td className="pr-3 max-w-xs truncate" title={l.question}>{l.question}</td>
                    <td className="pr-3">{l.top_doc}{l.top_article ? ` · Art. ${l.top_article}` : ''}</td>
                    <td className="pr-3">{l.low_confidence ? <Pill tone="red">low</Pill> : <Pill tone="green">{Math.round((l.coverage || 0) * 100)}%</Pill>}</td>
                    <td>{l.latency_ms}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="text-stone-500 text-xs mt-3">Low-confidence questions show topics students ask about that your PDFs don't cover well – upload material for them.</p>
      </Card>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// Users (super-admin)
// ═══════════════════════════════════════════════════════════════════════════════
export function UsersTab({ token, showToast }) {
  const { data, loading, error, reload } = useFetch(token, '/admin/users');
  const [search, setSearch] = useState('');
  const [timeline, setTimeline] = useState(null);
  const [tempPw, setTempPw] = useState(null);
  const [confirm, setConfirm] = useState(null);

  const rows = useMemo(() => (data || []).filter(u =>
    `${u.name} ${u.email}`.toLowerCase().includes(search.toLowerCase())), [data, search]);

  const setBlocked = async (u, blocked) => {
    try { await apiCall(token, `/admin/users/${u.id}/block`, { method: 'POST', body: { blocked } }); showToast(`${u.email} ${blocked ? 'blocked' : 'unblocked'}.`); reload(); }
    catch (e) { showToast(e.message, 'error'); }
    finally { setConfirm(null); }
  };
  const reset = async (u) => {
    try { setTempPw(await apiCall(token, `/admin/users/${u.id}/reset-password`, { method: 'POST' })); }
    catch (e) { showToast(e.message, 'error'); }
    finally { setConfirm(null); }
  };
  const openTimeline = async (u) => {
    try { setTimeline(await apiCall(token, `/admin/users/${u.id}/timeline`)); }
    catch (e) { showToast(e.message, 'error'); }
  };

  return (
    <div className="space-y-5">
      {confirm && (
        <Confirm confirmLabel={confirm.label} message={confirm.message} onCancel={() => setConfirm(null)} onConfirm={confirm.run} />
      )}
      {tempPw && (
        <div className="fixed inset-0 z-40 bg-black/60 flex items-center justify-center px-4">
          <div className="bg-stone-800 border border-stone-700 rounded-2xl p-6 max-w-sm w-full">
            <p className="text-white font-semibold mb-1">Temporary password</p>
            <p className="text-stone-400 text-xs mb-3">For {tempPw.email}. It is shown only once.</p>
            <code className="block bg-stone-900 text-amber-400 rounded-lg px-3 py-2 text-sm select-all">{tempPw.temporary_password}</code>
            <button onClick={() => setTempPw(null)} className={`${btnPrimary} mt-4 w-full justify-center`}>Done</button>
          </div>
        </div>
      )}

      <div className="relative max-w-sm">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-stone-500" />
        <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search learners…" className={`${inputCls} w-full pl-9`} />
      </div>

      {loading ? <Spinner /> : error ? <ErrorBox message={error} onRetry={reload} /> : (
        <div className="overflow-x-auto bg-stone-800 border border-stone-700 rounded-2xl">
          <table className="w-full text-sm text-left">
            <thead className="text-stone-500 text-xs uppercase">
              <tr><th className="p-3">Learner</th><th>Answers</th><th>Accuracy</th><th>Mastery</th><th>Reviews due</th><th>Last active</th><th className="pr-3 text-right">Actions</th></tr>
            </thead>
            <tbody className="text-stone-300">
              {rows.map(u => (
                <tr key={u.id} className="border-t border-stone-700">
                  <td className="p-3">
                    <p className="text-white font-medium">{u.name || '—'} {u.blocked && <Pill tone="red">blocked</Pill>}</p>
                    <p className="text-stone-500 text-xs">{u.email}</p>
                  </td>
                  <td>{u.attempts}</td>
                  <td>{u.accuracy != null ? `${u.accuracy}%` : '—'}</td>
                  <td>{u.mastery != null ? `${u.mastery}%` : '—'}</td>
                  <td>{u.reviews_pending}</td>
                  <td className="text-xs text-stone-500">{fmtDate(u.last_active)}</td>
                  <td className="pr-3">
                    <div className="flex gap-3 justify-end">
                      <button title="Activity timeline" onClick={() => openTimeline(u)} className="text-stone-400 hover:text-amber-400"><History className="w-4 h-4" /></button>
                      <button title="Reset password" className="text-stone-400 hover:text-amber-400"
                        onClick={() => setConfirm({ label: 'Reset', message: `Generate a new temporary password for ${u.email}? Their current password stops working.`, run: () => reset(u) })}><KeyRound className="w-4 h-4" /></button>
                      {u.blocked
                        ? <button title="Unblock" onClick={() => setBlocked(u, false)} className="text-green-400 hover:text-green-300"><UserCheck className="w-4 h-4" /></button>
                        : <button title="Block" className="text-stone-400 hover:text-red-400"
                          onClick={() => setConfirm({ label: 'Block', message: `Block ${u.email}? They will be signed out of API access immediately.`, run: () => setBlocked(u, true) })}><Ban className="w-4 h-4" /></button>}
                    </div>
                  </td>
                </tr>
              ))}
              {rows.length === 0 && <tr><td colSpan={7} className="text-center text-stone-500 py-10">No learners found.</td></tr>}
            </tbody>
          </table>
        </div>
      )}

      {timeline && (
        <Card title={`Activity — ${timeline.user.name || timeline.user.email}`}
          action={<button onClick={() => setTimeline(null)} className="text-stone-400 hover:text-white"><X className="w-4 h-4" /></button>}>
          {timeline.topics.length > 0 && (
            <div className="flex flex-wrap gap-2 mb-4">
              {timeline.topics.map(t => <Pill key={t.topic} tone="amber">{t.topic}: {t.mastery}% · {t.level}</Pill>)}
            </div>
          )}
          <ul className="space-y-1.5 max-h-72 overflow-auto">
            {timeline.events.length === 0 && <li className="text-stone-500 text-sm">No recorded activity.</li>}
            {timeline.events.map((e, i) => (
              <li key={i} className="text-xs flex gap-3"><span className="text-stone-500 w-36 shrink-0">{fmtDate(e.ts)}</span><span className="text-stone-300">{e.type}{e.detail ? ` — ${e.detail}` : ''}</span></li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// Audit log (super-admin)
// ═══════════════════════════════════════════════════════════════════════════════
export function AuditTab({ token }) {
  const [prefix, setPrefix] = useState('');
  const { data, loading, error, reload } = useFetch(token, `/admin/audit?limit=150${prefix ? `&action=${encodeURIComponent(prefix)}` : ''}`);
  return (
    <div className="space-y-4">
      <div className="flex gap-3 items-center">
        <select value={prefix} onChange={e => setPrefix(e.target.value)} className={inputCls}>
          <option value="">All actions</option>
          {['question', 'module', 'user', 'admin', 'pdf', 'announcement', 'rag'].map(a => <option key={a} value={a}>{a}.*</option>)}
        </select>
        <button onClick={reload} className={btnGhost}><RefreshCw className="w-4 h-4" /> Refresh</button>
      </div>
      {loading ? <Spinner /> : error ? <ErrorBox message={error} onRetry={reload} /> : (
        <div className="overflow-x-auto bg-stone-800 border border-stone-700 rounded-2xl">
          <table className="w-full text-xs text-left">
            <thead className="text-stone-500 uppercase"><tr><th className="p-3">When</th><th>Admin</th><th>Action</th><th>Target</th><th>Details</th></tr></thead>
            <tbody className="text-stone-300">
              {data.map(l => (
                <tr key={l.id} className="border-t border-stone-700 align-top">
                  <td className="p-3 whitespace-nowrap text-stone-500">{fmtDate(l.ts)}</td>
                  <td>{l.admin}<br /><span className="text-stone-500">{l.role}</span></td>
                  <td><Pill tone={l.action.includes('delete') || l.action.includes('block') || l.action.includes('reject') ? 'red' : 'amber'}>{l.action}</Pill></td>
                  <td className="max-w-[140px] truncate" title={l.target_id}>{l.target_type} {l.target_id}</td>
                  <td className="text-stone-500">{Object.keys(l.details || {}).length ? JSON.stringify(l.details) : ''}</td>
                </tr>
              ))}
              {data.length === 0 && <tr><td colSpan={5} className="text-center text-stone-500 py-10">No audit entries yet.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// Admin accounts (super-admin)
// ═══════════════════════════════════════════════════════════════════════════════
export function AdminsTab({ token, showToast, currentEmail }) {
  const { data, loading, error, reload } = useFetch(token, '/admin/admins');
  const empty = { name: '', email: '', password: '', admin_role: 'content_editor' };
  const [form, setForm] = useState(empty);
  const [saving, setSaving] = useState(false);
  const [target, setTarget] = useState(null);

  const create = async () => {
    setSaving(true);
    try { await apiCall(token, '/admin/admins', { method: 'POST', body: form }); showToast('Admin account created.'); setForm(empty); reload(); }
    catch (e) { showToast(e.message, 'error'); }
    finally { setSaving(false); }
  };
  const remove = async () => {
    try { await apiCall(token, `/admin/admins/${target.id}`, { method: 'DELETE' }); showToast('Admin removed.'); reload(); }
    catch (e) { showToast(e.message, 'error'); }
    finally { setTarget(null); }
  };

  return (
    <div className="space-y-6">
      {target && <Confirm message={`Remove admin ${target.email}?`} confirmLabel="Remove" onConfirm={remove} onCancel={() => setTarget(null)} />}
      <Card title="Add an admin">
        <div className="grid sm:grid-cols-2 gap-3">
          <input placeholder="Full name" value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} className={inputCls} />
          <input placeholder="Email" type="email" value={form.email} onChange={e => setForm(f => ({ ...f, email: e.target.value }))} className={inputCls} />
          <input placeholder="Password (min 8 chars)" type="password" value={form.password} onChange={e => setForm(f => ({ ...f, password: e.target.value }))} className={inputCls} />
          <select value={form.admin_role} onChange={e => setForm(f => ({ ...f, admin_role: e.target.value }))} className={inputCls}>
            <option value="content_editor">Content editor – questions, modules, PDFs, announcements</option>
            <option value="super_admin">Super admin – everything</option>
          </select>
        </div>
        <button onClick={create} disabled={saving || !form.email || form.password.length < 8 || form.name.length < 2} className={`${btnPrimary} mt-4`}>
          {saving ? <Loader className="w-4 h-4 animate-spin" /> : <UserPlus className="w-4 h-4" />} Create admin
        </button>
      </Card>

      {loading ? <Spinner /> : error ? <ErrorBox message={error} onRetry={reload} /> : (
        <div className="space-y-2">
          {data.map(a => (
            <div key={a.id} className="bg-stone-800 border border-stone-700 rounded-xl px-4 py-3 flex items-center gap-3">
              <div className="flex-1 min-w-0">
                <p className="text-white text-sm font-medium">{a.name || a.email}</p>
                <p className="text-stone-500 text-xs">{a.email} · added {fmtDate(a.created_at)}</p>
              </div>
              <Pill tone={a.admin_role === 'super_admin' ? 'amber' : 'blue'}>{a.admin_role.replace('_', ' ')}</Pill>
              {a.email !== currentEmail && <button onClick={() => setTarget(a)} className="text-stone-400 hover:text-red-400"><Trash2 className="w-4 h-4" /></button>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// Announcements
// ═══════════════════════════════════════════════════════════════════════════════
export function AnnouncementsTab({ token, showToast }) {
  const { data, loading, error, reload } = useFetch(token, '/admin/announcements');
  const empty = { title: '', message: '', level: 'info', active: true };
  const [form, setForm] = useState(empty);
  const [saving, setSaving] = useState(false);

  const create = async () => {
    setSaving(true);
    try { await apiCall(token, '/admin/announcements', { method: 'POST', body: form }); showToast('Announcement published.'); setForm(empty); reload(); }
    catch (e) { showToast(e.message, 'error'); }
    finally { setSaving(false); }
  };
  const toggle = async (a) => {
    try {
      await apiCall(token, `/admin/announcements/${a.id}`, { method: 'PUT', body: { title: a.title, message: a.message, level: a.level, active: !a.active, expires_at: a.expires_at } });
      reload();
    } catch (e) { showToast(e.message, 'error'); }
  };
  const remove = async (a) => {
    try { await apiCall(token, `/admin/announcements/${a.id}`, { method: 'DELETE' }); showToast('Announcement deleted.'); reload(); }
    catch (e) { showToast(e.message, 'error'); }
  };

  return (
    <div className="space-y-6">
      <Card title="New announcement (shown as a banner to learners)">
        <div className="grid sm:grid-cols-3 gap-3">
          <input placeholder="Title" value={form.title} maxLength={80} onChange={e => setForm(f => ({ ...f, title: e.target.value }))} className={`${inputCls} sm:col-span-2`} />
          <select value={form.level} onChange={e => setForm(f => ({ ...f, level: e.target.value }))} className={inputCls}>
            <option value="info">Info</option><option value="success">Success</option><option value="warning">Warning</option>
          </select>
          <textarea placeholder="Message" rows={2} value={form.message} maxLength={400} onChange={e => setForm(f => ({ ...f, message: e.target.value }))}
            className={`${inputCls} sm:col-span-3 resize-none`} />
        </div>
        <button onClick={create} disabled={saving || form.title.length < 2 || form.message.length < 2} className={`${btnPrimary} mt-4`}>
          {saving ? <Loader className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />} Publish
        </button>
      </Card>

      {loading ? <Spinner /> : error ? <ErrorBox message={error} onRetry={reload} /> : (
        <div className="space-y-2">
          {data.length === 0 && <p className="text-stone-500 text-sm text-center py-8">No announcements yet.</p>}
          {data.map(a => (
            <div key={a.id} className="bg-stone-800 border border-stone-700 rounded-xl px-4 py-3 flex items-start gap-3">
              <Megaphone className="w-4 h-4 text-amber-500 mt-1 shrink-0" />
              <div className="flex-1 min-w-0">
                <p className="text-white text-sm font-medium">{a.title} <Pill tone={a.level === 'warning' ? 'red' : a.level === 'success' ? 'green' : 'blue'}>{a.level}</Pill></p>
                <p className="text-stone-400 text-xs mt-0.5">{a.message}</p>
              </div>
              <button onClick={() => toggle(a)} className={`text-xs px-3 py-1 rounded-full border ${a.active ? 'border-green-700 text-green-400' : 'border-stone-600 text-stone-500'}`}>
                {a.active ? 'Live' : 'Hidden'}
              </button>
              <button onClick={() => remove(a)} className="text-stone-400 hover:text-red-400"><Trash2 className="w-4 h-4" /></button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
