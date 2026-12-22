import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Brain, Target, Repeat, TrendingUp, CheckCircle, XCircle, Loader, ArrowRight, Info, Sparkles } from 'lucide-react';
import { useUser } from '../contexts/UserContext';

const API = 'http://127.0.0.1:8000';

const LEVEL_COLORS = {
  'Not started': 'bg-stone-200 text-stone-600',
  Beginner: 'bg-red-100 text-red-700',
  Developing: 'bg-orange-100 text-orange-700',
  Proficient: 'bg-yellow-100 text-yellow-800',
  Advanced: 'bg-lime-100 text-lime-800',
  Expert: 'bg-green-100 text-green-800',
};

function Sparkline({ history }) {
  if (!history || history.length < 2) return <p className="text-xs text-stone-400">Answer a few questions to see your progress curve.</p>;
  const pts = history.map((h, i) => {
    const mastery = 100 / (1 + Math.exp(-h.theta));
    return `${(i / (history.length - 1)) * 100},${100 - mastery}`;
  });
  return (
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="w-full h-16">
      <line x1="0" y1="50" x2="100" y2="50" stroke="#e7e5e4" strokeDasharray="2 2" strokeWidth="0.6" />
      <polyline fill="none" stroke="#d97706" strokeWidth="2" vectorEffect="non-scaling-stroke" points={pts.join(' ')} />
    </svg>
  );
}

export default function AdaptiveQuiz() {
  const { user } = useUser();
  const [topics, setTopics] = useState([]);
  const [topic, setTopic] = useState('auto');
  const [profile, setProfile] = useState(null);
  const [current, setCurrent] = useState(null);
  const [selected, setSelected] = useState(null);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [session, setSession] = useState([]);
  const shownAt = useRef(Date.now());

  const call = useCallback(async (path, body) => {
    const res = await fetch(`${API}${path}`, {
      method: body ? 'POST' : 'GET',
      headers: { Authorization: `Bearer ${user.token}`, ...(body ? { 'Content-Type': 'application/json' } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) {
      let msg = `Something went wrong (${res.status}).`;
      try { const d = await res.json(); if (d.detail) msg = d.detail; } catch { /* default */ }
      throw new Error(msg);
    }
    return res.json();
  }, [user.token]);

  const loadProfile = useCallback(async () => { setProfile(await call('/adaptive/profile')); }, [call]);

  const loadNext = useCallback(async (t) => {
    setLoading(true); setError(''); setSelected(null); setResult(null);
    try {
      const next = await call('/adaptive/next', { topic: t === 'auto' ? null : t });
      setCurrent(next);
      shownAt.current = Date.now();
    } catch (e) { setError(e.message); setCurrent(null); }
    finally { setLoading(false); }
  }, [call]);

  useEffect(() => {
    (async () => {
      try {
        setTopics(await call('/adaptive/topics'));
        await loadProfile();
      } catch (e) { setError(e.message); setLoading(false); return; }
      loadNext('auto');
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const answer = async (idx) => {
    if (result || !current) return;
    setSelected(idx);
    try {
      const r = await call('/adaptive/answer', {
        question_id: current.question.id, selected: idx, time_ms: Date.now() - shownAt.current,
      });
      setResult(r);
      setSession(s => [...s, r.correct]);
      loadProfile();
    } catch (e) { setError(e.message); }
  };

  const changeTopic = (t) => { setTopic(t); loadNext(t); };
  const sessionAcc = useMemo(() => (session.length ? Math.round(100 * session.filter(Boolean).length / session.length) : null), [session]);
  const q = current?.question;

  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      <div className="mb-6">
        <h1 className="text-3xl font-black text-stone-800 flex items-center gap-3"><Brain className="w-8 h-8 text-amber-600" /> Adaptive Quiz</h1>
        <p className="text-stone-600 mt-1 text-sm">
          Questions are picked for <b>you</b>: the engine estimates your ability per topic and serves questions you should get right
          about 70% of the time – hard enough to learn from, easy enough to stay motivated. Missed questions return on a spaced schedule.
        </p>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        {/* Question column */}
        <div className="lg:col-span-2">
          <div className="flex flex-wrap items-center gap-3 mb-4">
            <label className="text-sm text-stone-600 font-medium">Topic</label>
            <select value={topic} onChange={e => changeTopic(e.target.value)}
              className="bg-white border border-stone-300 rounded-lg px-3 py-2 text-sm focus:ring-amber-500 focus:border-amber-500">
              <option value="auto">Auto – focus on my weak spots</option>
              {topics.map(t => <option key={t.topic} value={t.topic}>{t.topic} ({t.questions})</option>)}
            </select>
            {session.length > 0 && <span className="ml-auto text-sm text-stone-600">This session: <b>{session.filter(Boolean).length}/{session.length}</b> ({sessionAcc}%)</span>}
          </div>

          <div className="bg-white rounded-2xl border border-stone-200 shadow-sm p-6 min-h-[340px]">
            {loading ? (
              <div className="flex justify-center items-center h-64"><Loader className="w-7 h-7 text-amber-600 animate-spin" /></div>
            ) : error ? (
              <div className="text-center py-12">
                <p className="text-red-600 text-sm mb-4">{error}</p>
                <button onClick={() => loadNext(topic)} className="px-4 py-2 bg-amber-600 text-white rounded-lg text-sm font-semibold hover:bg-amber-500">Try again</button>
              </div>
            ) : q ? (
              <AnimatePresence mode="wait">
                <motion.div key={q.id + String(!!result)} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                  <div className="flex flex-wrap items-center gap-2 mb-4 text-xs">
                    <span className="px-2 py-1 rounded-full bg-amber-100 text-amber-800 font-semibold">{q.topic}</span>
                    <span className="px-2 py-1 rounded-full bg-stone-100 text-stone-600 capitalize">{q.difficulty}</span>
                    {current.mode === 'review' && <span className="px-2 py-1 rounded-full bg-sky-100 text-sky-700 font-semibold flex items-center gap-1"><Repeat className="w-3 h-3" /> Review</span>}
                    <span className="ml-auto text-stone-500 flex items-center gap-1" title="The model's estimate that you will answer correctly">
                      <Target className="w-3 h-3" /> predicted {Math.round(current.expected_p * 100)}% chance
                    </span>
                  </div>
                  <h2 className="text-lg font-bold text-stone-800 mb-5 leading-snug">{q.question}</h2>
                  <div className="space-y-3">
                    {q.options.map((opt, i) => {
                      let cls = 'border-stone-200 hover:border-amber-400 hover:bg-amber-50';
                      if (result) {
                        if (i === result.correct_index) cls = 'border-green-500 bg-green-50';
                        else if (i === selected) cls = 'border-red-400 bg-red-50';
                        else cls = 'border-stone-200 opacity-60';
                      }
                      return (
                        <button key={i} disabled={!!result} onClick={() => answer(i)}
                          className={`w-full text-left px-4 py-3 rounded-xl border-2 transition flex items-center gap-3 ${cls}`}>
                          <span className="w-7 h-7 shrink-0 rounded-full bg-stone-100 text-stone-600 text-xs font-bold flex items-center justify-center">{'ABCD'[i]}</span>
                          <span className="text-sm text-stone-800 flex-1">{opt}</span>
                          {result && i === result.correct_index && <CheckCircle className="w-5 h-5 text-green-600" />}
                          {result && i === selected && i !== result.correct_index && <XCircle className="w-5 h-5 text-red-500" />}
                        </button>
                      );
                    })}
                  </div>

                  {result && (
                    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="mt-5">
                      <div className={`rounded-xl p-4 text-sm ${result.correct ? 'bg-green-50 text-green-900' : 'bg-red-50 text-red-900'}`}>
                        <p className="font-bold mb-1">{result.correct ? 'Correct!' : 'Not quite.'}</p>
                        {result.explanation && <p>{result.explanation}</p>}
                        <p className="mt-2 text-xs opacity-80">
                          {result.topic}: mastery now <b>{result.mastery}%</b> ({result.level}) ·{' '}
                          {result.ability_delta >= 0 ? '+' : ''}{(result.ability_delta * 100).toFixed(0)} ability points
                          {result.review ? ` · ${result.review}` : ''}
                        </p>
                      </div>
                      <button onClick={() => loadNext(topic)}
                        className="mt-4 flex items-center gap-2 bg-amber-600 hover:bg-amber-500 text-white font-semibold text-sm px-5 py-2.5 rounded-xl transition">
                        Next question <ArrowRight className="w-4 h-4" />
                      </button>
                    </motion.div>
                  )}
                </motion.div>
              </AnimatePresence>
            ) : null}
          </div>
        </div>

        {/* Progress column */}
        <div className="space-y-5">
          <div className="bg-white rounded-2xl border border-stone-200 shadow-sm p-5">
            <h3 className="font-bold text-stone-800 text-sm mb-3 flex items-center gap-2"><TrendingUp className="w-4 h-4 text-amber-600" /> Your mastery</h3>
            {!profile ? <Loader className="w-5 h-5 animate-spin text-amber-600" /> : (
              <div className="space-y-3">
                {profile.topics.map(t => (
                  <div key={t.topic}>
                    <div className="flex items-center justify-between text-xs mb-1">
                      <span className="text-stone-700 font-medium">{t.topic}</span>
                      <span className={`px-2 py-0.5 rounded-full ${LEVEL_COLORS[t.level] || LEVEL_COLORS['Not started']}`}>{t.level}</span>
                    </div>
                    <div className="h-2 bg-stone-100 rounded-full overflow-hidden">
                      <div className="h-full bg-gradient-to-r from-amber-400 to-amber-600 transition-all duration-700"
                        style={{ width: `${t.attempts ? t.mastery : 0}%` }} />
                    </div>
                    <p className="text-[10px] text-stone-400 mt-0.5">{t.attempts ? `${t.attempts} answered · ${t.accuracy}% accuracy` : 'not started'}</p>
                  </div>
                ))}
              </div>
            )}
          </div>

          {profile && (
            <div className="bg-white rounded-2xl border border-stone-200 shadow-sm p-5">
              <div className="flex items-center justify-between mb-2">
                <h3 className="font-bold text-stone-800 text-sm flex items-center gap-2"><Sparkles className="w-4 h-4 text-amber-600" /> Overall</h3>
                <span className="text-xs text-stone-500">{profile.attempts} answers{profile.accuracy != null ? ` · ${profile.accuracy}%` : ''}</span>
              </div>
              <Sparkline history={profile.history} />
              <div className="mt-3 flex items-center justify-between text-xs bg-sky-50 text-sky-800 rounded-lg px-3 py-2">
                <span className="flex items-center gap-1"><Repeat className="w-3 h-3" /> Reviews due</span>
                <b>{profile.reviews_due}</b>
              </div>
            </div>
          )}

          <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 text-xs text-amber-900 flex gap-2">
            <Info className="w-4 h-4 shrink-0 mt-0.5" />
            <p>Mastery is the expected accuracy on an average-difficulty question. Each answer also re-calibrates that question's difficulty for everyone.</p>
          </div>
        </div>
      </div>
    </div>
  );
}
