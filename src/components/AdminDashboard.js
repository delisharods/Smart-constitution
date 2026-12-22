import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { useNavigate } from 'react-router-dom';
import {
  ShieldCheck, LogOut, Brain, BookOpen, Users,
  Plus, Pencil, Trash2, ChevronDown, ChevronUp,
  AlertCircle, CheckCircle, X, Loader, Search,
  BarChart3, ClipboardCheck, FileSpreadsheet, Library, Bot, ScrollText, KeyRound, Megaphone,
} from 'lucide-react';
import { useUser } from '../contexts/UserContext';
import {
  AnalyticsTab, ModerationTab, ImportExportTab, PdfTab, RagTab,
  UsersTab, AuditTab, AdminsTab, AnnouncementsTab,
} from './AdminExtras';

const API = 'http://127.0.0.1:8000';

// ── Reusable helpers ──────────────────────────────────────────────────────────

function Toast({ message, type, onClose }) {
  useEffect(() => {
    const t = setTimeout(onClose, 3500);
    return () => clearTimeout(t);
  }, []);
  const colors = type === 'success'
    ? 'bg-green-900/80 border-green-700 text-green-300'
    : 'bg-red-900/80 border-red-700 text-red-300';
  return (
    <motion.div
      initial={{ opacity: 0, y: -16 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -16 }}
      className={`fixed top-5 right-5 z-50 flex items-center gap-3 px-4 py-3 rounded-xl border text-sm shadow-xl ${colors}`}
    >
      {type === 'success' ? <CheckCircle className="w-4 h-4" /> : <AlertCircle className="w-4 h-4" />}
      <span>{message}</span>
      <button onClick={onClose}><X className="w-4 h-4 opacity-60 hover:opacity-100" /></button>
    </motion.div>
  );
}

function ConfirmModal({ message, onConfirm, onCancel }) {
  return (
    <div className="fixed inset-0 z-40 bg-black/60 flex items-center justify-center px-4">
      <motion.div
        initial={{ scale: 0.9, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        className="bg-stone-800 border border-stone-700 rounded-2xl p-6 max-w-sm w-full shadow-2xl"
      >
        <p className="text-white text-sm mb-6">{message}</p>
        <div className="flex gap-3">
          <button onClick={onCancel} className="flex-1 py-2 rounded-lg border border-stone-600 text-stone-300 text-sm hover:bg-stone-700 transition">Cancel</button>
          <button onClick={onConfirm} className="flex-1 py-2 rounded-lg bg-red-700 hover:bg-red-600 text-white text-sm font-semibold transition">Delete</button>
        </div>
      </motion.div>
    </div>
  );
}

// ── Tab: Quiz Questions ───────────────────────────────────────────────────────

const CATEGORIES = [
  'Constitution Basics',  
  'Preamble',
  'Fundamental Rights',
  'DPSP',
  'Parliament',
  'Judiciary',
  'Amendments',
  'Emergency',
  'Citizenship'
];

const emptyQuestion = () => ({
  difficulty: 'medium',
  explanation: '',
  question: '', category: CATEGORIES[0],
  options: ['', '', '', ''], correct: 0,
});

function QuizTab({ token, showToast }) {
  const [questions, setQuestions]   = useState([]);
  const [loading, setLoading]       = useState(true);
  const [search, setSearch]         = useState('');
  const [filterCat, setFilterCat]   = useState('All');
  const [form, setForm]             = useState(emptyQuestion());
  const [editingId, setEditingId]   = useState(null);
  const [showForm, setShowForm]     = useState(false);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [saving, setSaving]         = useState(false);

  const fetchQuestions = async () => {
    setLoading(true);
    try {
      const res = await fetch(`${API}/admin/questions?status=approved`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) setQuestions(await res.json());
    } catch { showToast('Failed to load questions.', 'error'); }
    finally { setLoading(false); }
  };

  useEffect(() => { fetchQuestions(); }, []);

  const allCats = [...new Set([...CATEGORIES, ...questions.map(q => q.category)])].sort();

  const filtered = questions.filter(q => {
    const matchCat = filterCat === 'All' || q.category === filterCat;
    const matchSearch = q.question.toLowerCase().includes(search.toLowerCase());
    return matchCat && matchSearch;
  });

  const openAdd = () => { setForm(emptyQuestion()); setEditingId(null); setShowForm(true); };
  const openEdit = (q) => {
    setForm({ question: q.question, category: q.category, options: [...q.options], correct: q.correct, difficulty: q.difficulty || 'medium', explanation: q.explanation || '' });
    setEditingId(q.id);
    setShowForm(true);
  };

  const handleSave = async () => {
    if (!form.question.trim() || form.options.some(o => !o.trim())) {
      showToast('Fill in the question and all 4 options.', 'error'); return;
    }
    setSaving(true);
    try {
      const method = editingId ? 'PUT' : 'POST';
      const url    = editingId ? `${API}/admin/questions/${editingId}` : `${API}/admin/questions`;
      const res = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify(form),
      });
      if (!res.ok) throw new Error();
      showToast(editingId ? 'Question updated.' : 'Question added.', 'success');
      setShowForm(false);
      fetchQuestions();
    } catch { showToast('Failed to save question.', 'error'); }
    finally { setSaving(false); }
  };

  const handleDelete = async (id) => {
    try {
      const res = await fetch(`${API}/admin/questions/${id}`, {
        method: 'DELETE', headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error();
      showToast('Question deleted.', 'success');
      setQuestions(prev => prev.filter(q => q.id !== id));
    } catch { showToast('Failed to delete question.', 'error'); }
    finally { setDeleteTarget(null); }
  };

  return (
    <div>
      {deleteTarget && (
        <ConfirmModal
          message="Are you sure you want to delete this question? This cannot be undone."
          onConfirm={() => handleDelete(deleteTarget)}
          onCancel={() => setDeleteTarget(null)}
        />
      )}

      {/* Toolbar */}
      <div className="flex flex-wrap gap-3 mb-6">
        <div className="relative flex-1 min-w-[180px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-stone-500" />
          <input
            value={search} onChange={e => setSearch(e.target.value)}
            placeholder="Search questions…"
            className="w-full bg-stone-700 border border-stone-600 text-white text-sm rounded-lg pl-9 pr-3 py-2 focus:ring-amber-500 focus:border-amber-500 placeholder-stone-500"
          />
        </div>
        <select
          value={filterCat} onChange={e => setFilterCat(e.target.value)}
          className="bg-stone-700 border border-stone-600 text-white text-sm rounded-lg px-3 py-2 focus:ring-amber-500 focus:border-amber-500"
        >
          <option>All</option>
          {allCats.map(c => <option key={c}>{c}</option>)}
        </select>
        <button
          onClick={openAdd}
          className="flex items-center gap-2 bg-amber-600 hover:bg-amber-500 text-white text-sm font-semibold px-4 py-2 rounded-lg transition"
        >
          <Plus className="w-4 h-4" /> Add Question
        </button>
      </div>

      {/* Form */}
      <AnimatePresence>
        {showForm && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="overflow-hidden"
          >
            <div className="bg-stone-700 border border-stone-600 rounded-xl p-5 mb-6">
              <h3 className="text-white font-semibold mb-4">{editingId ? 'Edit Question' : 'New Question'}</h3>
              <div className="space-y-3">
                <textarea
                  rows={2}
                  value={form.question}
                  onChange={e => setForm(f => ({ ...f, question: e.target.value }))}
                  placeholder="Question text…"
                  className="w-full bg-stone-800 border border-stone-600 text-white text-sm rounded-lg p-3 resize-none focus:ring-amber-500 focus:border-amber-500 placeholder-stone-500"
                />
                <select
                  value={form.category}
                  onChange={e => setForm(f => ({ ...f, category: e.target.value }))}
                  className="bg-stone-800 border border-stone-600 text-white text-sm rounded-lg px-3 py-2 w-full focus:ring-amber-500 focus:border-amber-500"
                >
                  {allCats.map(c => <option key={c}>{c}</option>)}
                </select>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <select
                    value={form.difficulty}
                    onChange={e => setForm(f => ({ ...f, difficulty: e.target.value }))}
                    className="bg-stone-800 border border-stone-600 text-white text-sm rounded-lg px-3 py-2 focus:ring-amber-500 focus:border-amber-500"
                    title="Starting difficulty – the adaptive engine re-calibrates it from learner answers"
                  >
                    <option value="easy">Easy</option><option value="medium">Medium</option><option value="hard">Hard</option>
                  </select>
                  <input
                    value={form.explanation}
                    onChange={e => setForm(f => ({ ...f, explanation: e.target.value }))}
                    placeholder="Explanation shown after answering (optional)"
                    className="sm:col-span-2 bg-stone-800 border border-stone-600 text-white text-sm rounded-lg px-3 py-2 focus:ring-amber-500 focus:border-amber-500 placeholder-stone-500"
                  />
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {form.options.map((opt, i) => (
                    <div key={i} className="flex items-center gap-2">
                      <input
                        type="radio"
                        name="correct"
                        checked={form.correct === i}
                        onChange={() => setForm(f => ({ ...f, correct: i }))}
                        className="accent-amber-500"
                        title="Mark as correct answer"
                      />
                      <input
                        value={opt}
                        onChange={e => {
                          const opts = [...form.options];
                          opts[i] = e.target.value;
                          setForm(f => ({ ...f, options: opts }));
                        }}
                        placeholder={`Option ${String.fromCharCode(65 + i)}`}
                        className="flex-1 bg-stone-800 border border-stone-600 text-white text-sm rounded-lg px-3 py-2 focus:ring-amber-500 focus:border-amber-500 placeholder-stone-500"
                      />
                    </div>
                  ))}
                </div>
                <p className="text-stone-400 text-xs">Select the radio button next to the correct answer.</p>
                <div className="flex gap-3 pt-1">
                  <button onClick={handleSave} disabled={saving}
                    className="flex items-center gap-2 bg-amber-600 hover:bg-amber-500 disabled:opacity-50 text-white text-sm font-semibold px-4 py-2 rounded-lg transition">
                    {saving ? <Loader className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />}
                    {editingId ? 'Save Changes' : 'Add Question'}
                  </button>
                  <button onClick={() => setShowForm(false)} className="text-stone-400 text-sm hover:text-white transition px-2">Cancel</button>
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* List */}
      {loading ? (
        <div className="flex justify-center py-16"><Loader className="w-6 h-6 text-amber-500 animate-spin" /></div>
      ) : filtered.length === 0 ? (
        <p className="text-center text-stone-500 py-16 text-sm">No questions found.</p>
      ) : (
        <div className="space-y-3">
          {filtered.map((q, idx) => (
            <motion.div key={q.id || idx} layout
              className="bg-stone-700 border border-stone-600 rounded-xl px-4 py-3 flex items-start gap-4"
            >
              <div className="flex-1 min-w-0">
                <span className="inline-block text-[10px] font-bold uppercase tracking-wider text-amber-500 bg-amber-500/10 px-2 py-0.5 rounded mb-1">{q.category}</span>
                <span className="inline-block text-[10px] font-bold uppercase tracking-wider text-stone-300 bg-stone-600/40 px-2 py-0.5 rounded mb-1 ml-1">{q.difficulty}</span>
                {q.accuracy != null && <span className="inline-block text-[10px] text-stone-400 ml-2">{q.accuracy}% correct · {q.attempts} attempts</span>}
                <p className="text-white text-sm leading-snug">{q.question}</p>
                <p className="text-stone-400 text-xs mt-1">
                  Correct: <span className="text-green-400 font-medium">{q.options?.[q.correct]}</span>
                </p>
              </div>
              <div className="flex gap-2 shrink-0 pt-1">
                <button onClick={() => openEdit(q)} className="text-stone-400 hover:text-amber-400 transition" title="Edit">
                  <Pencil className="w-4 h-4" />
                </button>
                <button onClick={() => setDeleteTarget(q.id)} className="text-stone-400 hover:text-red-400 transition" title="Delete">
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </motion.div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Tab: Modules (Chapters) ───────────────────────────────────────────────────

const emptyModule = () => ({ title: '', description: '', order: 1, content: '' });

function ModulesTab({ token, showToast }) {
  const [modules, setModules]       = useState([]);
  const [loading, setLoading]       = useState(true);
  const [form, setForm]             = useState(emptyModule());
  const [editingId, setEditingId]   = useState(null);
  const [showForm, setShowForm]     = useState(false);
  const [expandedId, setExpandedId] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [saving, setSaving]         = useState(false);

  const fetchModules = async () => {
    setLoading(true);
    try {
      const res = await fetch(`${API}/admin/modules`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) setModules(await res.json());
    } catch { showToast('Failed to load modules.', 'error'); }
    finally { setLoading(false); }
  };

  useEffect(() => { fetchModules(); }, []);

  const openAdd  = () => { setForm(emptyModule()); setEditingId(null); setShowForm(true); };
  const openEdit = (m) => {
    setForm({ title: m.title, description: m.description, order: m.order, content: m.content || '' });
    setEditingId(m.id);
    setShowForm(true);
  };

  const handleSave = async () => {
    if (!form.title.trim()) { showToast('Module title is required.', 'error'); return; }
    setSaving(true);
    try {
      const method = editingId ? 'PUT' : 'POST';
      const url    = editingId ? `${API}/admin/modules/${editingId}` : `${API}/admin/modules`;
      const res = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify(form),
      });
      if (!res.ok) throw new Error();
      showToast(editingId ? 'Module updated.' : 'Module added.', 'success');
      setShowForm(false);
      fetchModules();
    } catch { showToast('Failed to save module.', 'error'); }
    finally { setSaving(false); }
  };

  const handleDelete = async (id) => {
    try {
      const res = await fetch(`${API}/admin/modules/${id}`, {
        method: 'DELETE', headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error();
      showToast('Module deleted.', 'success');
      setModules(prev => prev.filter(m => m.id !== id));
    } catch { showToast('Failed to delete module.', 'error'); }
    finally { setDeleteTarget(null); }
  };

  return (
    <div>
      {deleteTarget && (
        <ConfirmModal
          message="Delete this module? All associated content will be removed."
          onConfirm={() => handleDelete(deleteTarget)}
          onCancel={() => setDeleteTarget(null)}
        />
      )}

      <div className="flex justify-end mb-6">
        <button onClick={openAdd}
          className="flex items-center gap-2 bg-amber-600 hover:bg-amber-500 text-white text-sm font-semibold px-4 py-2 rounded-lg transition">
          <Plus className="w-4 h-4" /> Add Module
        </button>
      </div>

      {/* Form */}
      <AnimatePresence>
        {showForm && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }} className="overflow-hidden">
            <div className="bg-stone-700 border border-stone-600 rounded-xl p-5 mb-6">
              <h3 className="text-white font-semibold mb-4">{editingId ? 'Edit Module' : 'New Module'}</h3>
              <div className="space-y-3">
                <input
                  value={form.title} onChange={e => setForm(f => ({ ...f, title: e.target.value }))}
                  placeholder="Module title (e.g. Fundamental Rights)"
                  className="w-full bg-stone-800 border border-stone-600 text-white text-sm rounded-lg px-3 py-2 focus:ring-amber-500 focus:border-amber-500 placeholder-stone-500"
                />
                <input
                  value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))}
                  placeholder="Short description shown on the modules page"
                  className="w-full bg-stone-800 border border-stone-600 text-white text-sm rounded-lg px-3 py-2 focus:ring-amber-500 focus:border-amber-500 placeholder-stone-500"
                />
                <div className="flex items-center gap-3">
                  <label className="text-stone-300 text-sm">Order</label>
                  <input
                    type="number" min={1} value={form.order}
                    onChange={e => setForm(f => ({ ...f, order: Number(e.target.value) }))}
                    className="w-20 bg-stone-800 border border-stone-600 text-white text-sm rounded-lg px-3 py-2 focus:ring-amber-500 focus:border-amber-500"
                  />
                </div>
                <textarea
                  rows={5} value={form.content}
                  onChange={e => setForm(f => ({ ...f, content: e.target.value }))}
                  placeholder="Module content / lesson notes (markdown supported)…"
                  className="w-full bg-stone-800 border border-stone-600 text-white text-sm rounded-lg p-3 resize-y focus:ring-amber-500 focus:border-amber-500 placeholder-stone-500"
                />
                <div className="flex gap-3 pt-1">
                  <button onClick={handleSave} disabled={saving}
                    className="flex items-center gap-2 bg-amber-600 hover:bg-amber-500 disabled:opacity-50 text-white text-sm font-semibold px-4 py-2 rounded-lg transition">
                    {saving ? <Loader className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />}
                    {editingId ? 'Save Changes' : 'Add Module'}
                  </button>
                  <button onClick={() => setShowForm(false)} className="text-stone-400 text-sm hover:text-white transition px-2">Cancel</button>
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* List */}
      {loading ? (
        <div className="flex justify-center py-16"><Loader className="w-6 h-6 text-amber-500 animate-spin" /></div>
      ) : modules.length === 0 ? (
        <p className="text-center text-stone-500 py-16 text-sm">No modules yet. Add your first one!</p>
      ) : (
        <div className="space-y-3">
          {modules.sort((a, b) => a.order - b.order).map((m, idx) => (
            <motion.div key={m.id || idx} layout className="bg-stone-700 border border-stone-600 rounded-xl overflow-hidden">
              <div className="flex items-center gap-3 px-4 py-3">
                <span className="w-7 h-7 rounded-full bg-amber-600/20 text-amber-400 text-xs font-bold flex items-center justify-center shrink-0">
                  {m.order}
                </span>
                <div className="flex-1 min-w-0">
                  <p className="text-white text-sm font-semibold truncate">{m.title}</p>
                  <p className="text-stone-400 text-xs truncate">{m.description}</p>
                </div>
                <div className="flex gap-2 shrink-0">
                  <button onClick={() => setExpandedId(expandedId === m.id ? null : m.id)}
                    className="text-stone-400 hover:text-white transition" title="Preview content">
                    {expandedId === m.id ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                  </button>
                  <button onClick={() => openEdit(m)} className="text-stone-400 hover:text-amber-400 transition" title="Edit">
                    <Pencil className="w-4 h-4" />
                  </button>
                  <button onClick={() => setDeleteTarget(m.id)} className="text-stone-400 hover:text-red-400 transition" title="Delete">
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
              <AnimatePresence>
                {expandedId === m.id && m.content && (
                  <motion.div initial={{ height: 0 }} animate={{ height: 'auto' }} exit={{ height: 0 }} className="overflow-hidden">
                    <pre className="px-5 pb-4 text-stone-300 text-xs whitespace-pre-wrap font-mono border-t border-stone-600 pt-3">
                      {m.content}
                    </pre>
                  </motion.div>
                )}
              </AnimatePresence>
            </motion.div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Main Dashboard ────────────────────────────────────────────────────────────

const TABS = [
  { id: 'analytics',     label: 'Analytics',     icon: BarChart3,       group: 'insight' },
  { id: 'quiz',          label: 'Questions',     icon: Brain,           group: 'content' },
  { id: 'moderation',    label: 'Moderation',    icon: ClipboardCheck,  group: 'content' },
  { id: 'import',        label: 'Import/Export', icon: FileSpreadsheet, group: 'content' },
  { id: 'modules',       label: 'Modules',       icon: BookOpen,        group: 'content' },
  { id: 'pdfs',          label: 'PDF Library',   icon: Library,         group: 'content' },
  { id: 'rag',           label: 'Chatbot (RAG)', icon: Bot,             group: 'insight' },
  { id: 'announcements', label: 'Announcements', icon: Megaphone,       group: 'content' },
  { id: 'users',         label: 'Users',         icon: Users,           group: 'super' },
  { id: 'audit',         label: 'Audit Log',     icon: ScrollText,      group: 'super' },
  { id: 'admins',        label: 'Admins',        icon: KeyRound,        group: 'super' },
];

export default function AdminDashboard() {
  const [activeTab, setActiveTab] = useState('analytics');
  const [toast, setToast]         = useState(null);
  const { user, logout }          = useUser();
  const navigate                  = useNavigate();

  const showToast = (message, type = 'success') => setToast({ message, type });
  const isSuper = (user.adminRole || 'super_admin') === 'super_admin';
  const visibleTabs = TABS.filter(t => isSuper || t.group !== 'super');
  const [categories, setCategories] = useState(CATEGORIES);

  useEffect(() => {
    fetch(`${API}/admin/questions?status=approved`, { headers: { Authorization: `Bearer ${user.token}` } })
      .then(r => (r.ok ? r.json() : []))
      .then(qs => setCategories([...new Set([...CATEGORIES, ...qs.map(q => q.category)])].sort()))
      .catch(() => {});
  }, [user.token]);

  const handleLogout = () => {
    logout();
    navigate('/admin/login');
  };

  return (
    <div className="min-h-screen bg-stone-900 font-sans">
      <AnimatePresence>
        {toast && <Toast key="toast" message={toast.message} type={toast.type} onClose={() => setToast(null)} />}
      </AnimatePresence>

      {/* Top nav */}
      <div className="bg-stone-800 border-b border-stone-700 px-6 py-4 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-full bg-gradient-to-br from-amber-500 to-amber-700 flex items-center justify-center">
            <ShieldCheck className="w-5 h-5 text-white" />
          </div>
          <div>
            <p className="text-white font-bold text-sm leading-none">Admin Console</p>
            <p className="text-stone-400 text-xs mt-0.5">Game of Law · {isSuper ? 'Super admin' : 'Content editor'}</p>
          </div>
        </div>
        <div className="flex items-center gap-4">
          <span className="text-stone-400 text-sm hidden sm:block">{user.email}</span>
          <button
            onClick={handleLogout}
            className="flex items-center gap-2 text-stone-400 hover:text-white text-sm transition"
          >
            <LogOut className="w-4 h-4" /> Logout
          </button>
        </div>
      </div>

      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8">
        {/* Page title */}
        <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} className="mb-8">
          <h1 className="text-2xl font-black text-white">Admin Console</h1>
          <p className="text-stone-400 text-sm mt-1">Manage content, review AI drafts, monitor learning analytics, and keep the chatbot\'s knowledge base current.</p>
        </motion.div>

        {/* Tabs */}
        <div className="flex gap-1 mb-8 bg-stone-800 border border-stone-700 rounded-xl p-1 max-w-full overflow-x-auto">
          {visibleTabs.map(tab => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-semibold transition whitespace-nowrap
                ${activeTab === tab.id
                  ? 'bg-amber-600 text-white shadow'
                  : 'text-stone-400 hover:text-white'}`}
            >
              <tab.icon className="w-4 h-4" />
              <span className="hidden sm:inline">{tab.label}</span>
            </button>
          ))}
        </div>

        {/* Tab content */}
        <AnimatePresence mode="wait">
          <motion.div
            key={activeTab}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ duration: 0.2 }}
          >
            {activeTab === 'analytics'     && <AnalyticsTab token={user.token} />}
            {activeTab === 'quiz'          && <QuizTab token={user.token} showToast={showToast} />}
            {activeTab === 'moderation'    && <ModerationTab token={user.token} showToast={showToast} categories={categories} />}
            {activeTab === 'import'        && <ImportExportTab token={user.token} showToast={showToast} />}
            {activeTab === 'modules'       && <ModulesTab token={user.token} showToast={showToast} />}
            {activeTab === 'pdfs'          && <PdfTab token={user.token} showToast={showToast} isSuper={isSuper} />}
            {activeTab === 'rag'           && <RagTab token={user.token} showToast={showToast} />}
            {activeTab === 'announcements' && <AnnouncementsTab token={user.token} showToast={showToast} />}
            {isSuper && activeTab === 'users'  && <UsersTab token={user.token} showToast={showToast} />}
            {isSuper && activeTab === 'audit'  && <AuditTab token={user.token} />}
            {isSuper && activeTab === 'admins' && <AdminsTab token={user.token} showToast={showToast} currentEmail={user.email} />}
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}