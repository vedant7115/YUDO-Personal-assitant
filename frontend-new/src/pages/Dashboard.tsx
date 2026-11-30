import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, CalendarDays, Check, Flame, Target } from 'lucide-react';
import { addNote, getDashboardStats, getMeter, setMeterCheckin, type DashboardStats, type MeterView, errorMessage } from '../lib/api';
import { supabase } from '../lib/supabase';
import { Card, PageHeader, Spinner, Badge } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Input } from '../components/ui/Field';
import { useToast } from '../components/ui/toastContext';
import { formatDate } from '../lib/format';

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening';
}

/** "today", "tomorrow" or "in 5 days" for an ISO date that is today or later. */
function daysAway(iso: string) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const days = Math.round((new Date(`${iso}T00:00:00`).getTime() - today.getTime()) / 86_400_000);
  return days <= 0 ? 'today' : days === 1 ? 'tomorrow' : `in ${days} days`;
}

/**
 * The "Today" view: what to do today (Daily Meter), what's coming up, and a
 * one-line capture box. It should be useful within ten seconds of opening.
 */
export function Dashboard() {
  const toast = useToast();
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [meter, setMeter] = useState<MeterView | null>(null);
  const [error, setError] = useState('');
  const [name, setName] = useState('');
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getDashboardStats().then(setStats).catch((e) => setError(errorMessage(e)));
    getMeter().then(setMeter).catch(() => setMeter(null)); // the meter card simply hides if it can't load
    supabase.auth.getUser().then(({ data }) => {
      const meta = data.user?.user_metadata || {};
      setName(String(meta.full_name || meta.name || '').split(' ')[0]);
    });
  }, []);

  const todayDone = meter ? meter.days[meter.today] || [] : [];

  const toggleTask = async (index: number) => {
    try {
      setMeter(await setMeterCheckin(index, !todayDone.includes(index)));
    } catch (e) {
      toast(errorMessage(e), 'error');
    }
  };

  const saveNote = async (e: FormEvent) => {
    e.preventDefault();
    if (!note.trim()) return;
    setSaving(true);
    try {
      await addNote(note.trim());
      setNote('');
      toast('Saved to your notes');
      setStats((s) => (s ? { ...s, notes: s.notes + 1 } : s));
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setSaving(false);
    }
  };

  const openGoals = stats ? stats.goals.pending + stats.goals.in_progress : 0;
  const counts = stats
    ? [
        { label: 'documents', value: stats.documents, to: '/app/documents' },
        { label: 'notes', value: stats.notes, to: '/app/notes' },
        { label: 'open goals', value: openGoals, to: '/app/goals' },
        { label: 'goals done', value: stats.goals.completed, to: '/app/goals' },
      ]
    : [];

  return (
    <div>
      <PageHeader
        title={`${greeting()}${name ? `, ${name}` : ''}`}
        description={new Date().toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })}
      />

      {error && <Card className="mb-6 p-4 text-sm text-danger">Couldn't load your dashboard: {error}</Card>}
      {!stats && !error && <Spinner label="Loading today" />}

      {stats && (
        <div className="space-y-4">
          {/* Quick capture: the fastest way to put something into memory */}
          <form onSubmit={saveNote}>
            <Card className="flex items-center gap-2 p-2 pl-4">
              <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Remember something… e.g. “Gave Rahul ₹500 for dinner”"
                className="border-0 px-0 focus:ring-0" aria-label="Quick note" />
              <Button type="submit" loading={saving} disabled={!note.trim()}>Save</Button>
            </Card>
          </form>

          <div className="grid gap-4 lg:grid-cols-2">
            {/* Today's Daily Meter */}
            <Card className="p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-base font-semibold">Today's tasks</h2>
                {meter && meter.stats.streak > 0 && (
                  <span className="flex items-center gap-1 text-sm font-medium text-ember"><Flame size={15} /> {meter.stats.streak}-day streak</span>
                )}
              </div>
              {meter && meter.tasks.length > 0 ? (
                <>
                  <ul className="space-y-1">
                    {meter.tasks.map((task, i) => {
                      const done = todayDone.includes(i);
                      return (
                        <li key={i}>
                          <button onClick={() => toggleTask(i)} aria-pressed={done} className="flex w-full items-center gap-3 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-surface-2">
                            <span className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-md border transition-colors ${done ? 'border-accent bg-accent text-accent-ink' : 'border-line'}`}>
                              {done && <Check size={14} />}
                            </span>
                            <span className={done ? 'text-muted line-through' : 'text-ink'}>{task}</span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                  <Link to="/app/meter" className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-accent hover:underline">
                    {todayDone.length}/{meter.tasks.length} done · see the month <ArrowRight size={14} />
                  </Link>
                </>
              ) : (
                <p className="text-sm text-muted">
                  Pick up to 10 things to do every day and watch your month take shape.{' '}
                  <Link to="/app/meter" className="font-medium text-accent hover:underline">Set up Daily Meter</Link>
                </p>
              )}
            </Card>

            {/* Coming up */}
            <Card className="p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-base font-semibold">Coming up</h2>
                <Link to="/app/timeline" className="text-sm font-medium text-accent hover:underline">Timeline</Link>
              </div>
              {stats.upcoming?.length ? (
                <ul className="divide-y divide-line">
                  {stats.upcoming.map((item, i) => (
                    <li key={i} className="flex items-center gap-3 py-2.5">
                      <span className="text-muted">{item.kind === 'goal' ? <Target size={16} /> : <CalendarDays size={16} />}</span>
                      <span className="min-w-0 flex-1 truncate text-sm font-medium text-ink">{item.title}</span>
                      <span className="shrink-0 text-xs text-muted">{formatDate(item.date, { day: 'numeric', month: 'short' })} · {daysAway(item.date)}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted">Nothing scheduled. Tell YUDO “my exam is on 12 December” and it lands here.</p>
              )}
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <Link to="/app/chat" className="group lg:col-span-2">
              <Card className="flex h-full items-center justify-between gap-4 p-5 transition-colors group-hover:border-accent/40">
                <div>
                  <h2 className="text-base font-semibold">Ask YUDO</h2>
                  <p className="mt-1 text-sm text-muted">“Who owes me money?” · “When is my next test?” · “What did I upload about Oracle?”</p>
                </div>
                <ArrowRight size={18} className="shrink-0 text-muted transition-transform group-hover:translate-x-0.5" />
              </Card>
            </Link>

            <Card className="p-5">
              <div className="mb-2 flex items-center justify-between">
                <h2 className="text-base font-semibold">Latest journal</h2>
                {stats.latest_journal && <Badge tone="accent">{stats.latest_journal.mood}</Badge>}
              </div>
              {stats.latest_journal ? (
                <>
                  <p className="line-clamp-2 text-sm text-ink">{stats.latest_journal.entry_text}</p>
                  <p className="mt-1 text-xs text-muted">{formatDate(stats.latest_journal.date)}</p>
                </>
              ) : (
                <p className="text-sm text-muted">
                  Nothing yet. <Link to="/app/journal" className="font-medium text-accent hover:underline">Write today's entry</Link>
                </p>
              )}
            </Card>
          </div>

          {/* What's in memory: one quiet row instead of four loud tiles */}
          <p className="flex flex-wrap gap-x-5 gap-y-1 pt-1 text-sm text-muted">
            <span>In your memory:</span>
            {counts.map((c) => (
              <Link key={c.label} to={c.to} className="hover:text-ink">
                <span className="font-mono font-medium text-ink">{c.value}</span> {c.label}
              </Link>
            ))}
          </p>
        </div>
      )}
    </div>
  );
}
