import React, { useEffect, useState } from 'react';
import { Megaphone, X } from 'lucide-react';

const API = 'http://127.0.0.1:8000';
const TONES = {
  info: 'bg-sky-100 text-sky-900 border-sky-200',
  success: 'bg-green-100 text-green-900 border-green-200',
  warning: 'bg-amber-100 text-amber-900 border-amber-300',
};

export default function AnnouncementBanner() {
  const [items, setItems] = useState([]);
  const [dismissed, setDismissed] = useState(() => {
    try { return JSON.parse(sessionStorage.getItem('dismissed_announcements') || '[]'); } catch { return []; }
  });

  useEffect(() => {
    fetch(`${API}/announcements/active`).then(r => (r.ok ? r.json() : [])).then(setItems).catch(() => {});
  }, []);

  const dismiss = (id) => {
    const next = [...dismissed, id];
    setDismissed(next);
    try { sessionStorage.setItem('dismissed_announcements', JSON.stringify(next)); } catch { /* ignore */ }
  };

  const visible = items.filter(a => !dismissed.includes(a.id));
  if (visible.length === 0) return null;
  return (
    <div>
      {visible.map(a => (
        <div key={a.id} className={`flex items-center gap-3 px-4 py-2 text-sm border-b ${TONES[a.level] || TONES.info}`}>
          <Megaphone className="w-4 h-4 shrink-0" />
          <p className="flex-1"><b>{a.title}</b> — {a.message}</p>
          <button onClick={() => dismiss(a.id)} aria-label="Dismiss" className="opacity-60 hover:opacity-100"><X className="w-4 h-4" /></button>
        </div>
      ))}
    </div>
  );
}
