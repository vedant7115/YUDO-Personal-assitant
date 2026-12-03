import { useEffect, useState } from 'react';
import { Activity, Check, ChevronLeft, ChevronRight, Flame, Pencil } from 'lucide-react';
import { getMeter, getPlan, setMeterCheckin, setMeterTasks, type MeterView, errorMessage } from '../lib/api';
import { Card, PageHeader, Spinner, EmptyState } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Input } from '../components/ui/Field';
import { Modal } from '../components/ui/Modal';
import { useToast } from '../components/ui/toastContext';

const MAX_TASKS = 10; // the most any plan allows; the user's own limit comes from /api/plan

/** "2026-11" + 3 -> "2026-11-03" */
const dayKey = (month: string, day: number) => `${month}-${String(day).padStart(2, '0')}`;

/** Move a "YYYY-MM" string forward or back by whole months. */
function shiftMonth(month: string, by: number) {
  const [y, m] = month.split('-').map(Number);
  const d = new Date(y, m - 1 + by, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

const monthLabel = (month: string) =>
  new Date(`${month}-01T00:00:00`).toLocaleDateString(undefined, { month: 'long', year: 'numeric' });

/** Line graph: one point per day so far, height = how many tasks were done that day. */
function MeterChart({ view, lastDay }: { view: MeterView; lastDay: number }) {
  const W = 720, H = 200, PAD = 28;
  const max = Math.max(view.tasks.length, 1);
  const x = (day: number) => PAD + ((day - 1) / Math.max(view.days_in_month - 1, 1)) * (W - PAD * 2);
  const y = (count: number) => H - PAD - (count / max) * (H - PAD * 2);
  const points = Array.from({ length: lastDay }, (_, i) => {
    const day = i + 1;
    return { day, count: (view.days[dayKey(view.month, day)] || []).length };
  });

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Tasks completed per day this month">
      {/* horizontal guides at 0, half and all tasks */}
      {[0, max / 2, max].map((v) => (
        <g key={v}>
          <line x1={PAD} x2={W - PAD} y1={y(v)} y2={y(v)} className="stroke-line" strokeWidth="1" />
          <text x={PAD - 8} y={y(v) + 4} textAnchor="end" className="fill-muted text-[10px]">{Math.round(v)}</text>
        </g>
      ))}
      {[1, 8, 15, 22, view.days_in_month].map((d) => (
        <text key={d} x={x(d)} y={H - 8} textAnchor="middle" className="fill-muted text-[10px]">{d}</text>
      ))}
      {points.length > 1 && (
        <polyline fill="none" className="stroke-accent" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"
          points={points.map((p) => `${x(p.day)},${y(p.count)}`).join(' ')} />
      )}
      {points.map((p) => (
        // A full day (every task done) gets the warm "ember" colour.
        <circle key={p.day} cx={x(p.day)} cy={y(p.count)} r="3.5" className={p.count === max ? 'fill-ember' : 'fill-accent'}>
          <title>{`Day ${p.day}: ${p.count} of ${max}`}</title>
        </circle>
      ))}
    </svg>
  );
}

export function DailyMeter() {
  const toast = useToast();
  const [view, setView] = useState<MeterView | null>(null);
  const [error, setError] = useState('');
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [maxTasks, setMaxTasks] = useState(MAX_TASKS);

  // How many tasks this user's plan allows (Free: 5, paid: 10).
  useEffect(() => {
    getPlan().then((p) => setMaxTasks(p.plan.meter_tasks)).catch(() => {});
  }, []);

  const load = (month?: string) => {
    setError('');
    getMeter(month).then(setView).catch((e) => setError(errorMessage(e)));
  };
  useEffect(() => load(), []);

  if (error) return <><PageHeader title="Daily Meter" /><Card className="p-5 text-sm text-danger">Couldn't load the Daily Meter: {error}</Card></>;
  if (!view) return <><PageHeader title="Daily Meter" /><Spinner label="Loading your month" /></>;

  const currentMonth = view.today.slice(0, 7);
  const isCurrent = view.month === currentMonth;
  // Last day the user may tick: today in the current month, the whole month for past months.
  const lastDay = isCurrent ? Number(view.today.slice(8)) : view.month < currentMonth ? view.days_in_month : 0;
  const doneOn = (day: number) => view.days[dayKey(view.month, day)] || [];

  const toggle = async (taskIndex: number, day: number) => {
    const done = !doneOn(day).includes(taskIndex);
    try {
      setView(await setMeterCheckin(taskIndex, done, dayKey(view.month, day)));
    } catch (e) {
      toast(errorMessage(e), 'error');
    }
  };

  const openEditor = () => {
    const slots = Math.max(maxTasks, view.tasks.length);
    setDraft([...view.tasks, ...Array(slots).fill('')].slice(0, slots));
    setEditing(true);
  };

  const saveTasks = async () => {
    setSaving(true);
    try {
      setView(await setMeterTasks(draft, view.month));
      setEditing(false);
      toast('Tasks saved');
    } catch (e) {
      toast(errorMessage(e), 'error');
    } finally {
      setSaving(false);
    }
  };

  const stats = [
    { label: 'Streak', value: `${view.stats.streak} day${view.stats.streak === 1 ? '' : 's'}`, ember: view.stats.streak > 0 },
    { label: 'Average per day', value: `${view.stats.average_per_day} / ${view.tasks.length}` },
    { label: 'Best day', value: view.stats.best_weekday || '—' },
    { label: 'Most skipped', value: view.stats.most_skipped_task || '—' },
  ];

  return (
    <div>
      <PageHeader
        title="Daily Meter"
        description="Pick your daily tasks for the month. Tick what you did. Watch the line."
        action={view.tasks.length > 0 && <Button variant="secondary" icon={<Pencil size={16} />} onClick={openEditor}>Edit tasks</Button>}
      />

      <div className="mb-5 flex items-center gap-2">
        <button onClick={() => load(shiftMonth(view.month, -1))} className="rounded-lg border border-line bg-surface p-2 text-muted hover:text-ink" aria-label="Previous month"><ChevronLeft size={16} /></button>
        <span className="min-w-36 text-center text-sm font-medium">{monthLabel(view.month)}</span>
        <button onClick={() => load(shiftMonth(view.month, 1))} disabled={isCurrent} className="rounded-lg border border-line bg-surface p-2 text-muted hover:text-ink disabled:opacity-40" aria-label="Next month"><ChevronRight size={16} /></button>
      </div>

      {view.tasks.length === 0 ? (
        <Card>
          <EmptyState
            icon={<Activity size={22} />}
            title={`No tasks set for ${monthLabel(view.month)}`}
            body={`Choose up to ${maxTasks} things you want to do every day, like “Gym” or “3 DSA problems”. You can also tell YUDO in chat.`}
            action={isCurrent && <Button onClick={openEditor}>Set this month's tasks</Button>}
          />
        </Card>
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {stats.map((s) => (
              <Card key={s.label} className="p-4">
                <p className="text-sm text-muted">{s.label}</p>
                <p className={`mt-2 flex items-center gap-1.5 truncate text-xl font-semibold ${s.ember ? 'text-ember' : 'text-ink'}`}>
                  {s.ember && <Flame size={18} />} {s.value}
                </p>
              </Card>
            ))}
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            {isCurrent && (
              <Card className="p-5">
                <div className="mb-3 flex items-baseline justify-between">
                  <h2 className="text-base font-semibold">Today</h2>
                  <span className="font-mono text-sm text-muted">{doneOn(lastDay).length}/{view.tasks.length}</span>
                </div>
                <ul className="space-y-1">
                  {view.tasks.map((task, i) => {
                    const done = doneOn(lastDay).includes(i);
                    return (
                      <li key={i}>
                        <button onClick={() => toggle(i, lastDay)} className="flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left text-sm hover:bg-surface-2" aria-pressed={done}>
                          <span className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-md border transition-colors ${done ? 'border-accent bg-accent text-accent-ink' : 'border-line'}`}>
                            {done && <Check size={14} />}
                          </span>
                          <span className={done ? 'text-muted line-through' : 'text-ink'}>{task}</span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </Card>
            )}
            <Card className={`p-5 ${isCurrent ? 'lg:col-span-2' : 'lg:col-span-3'}`}>
              <h2 className="mb-2 text-base font-semibold">Tasks done per day</h2>
              <MeterChart view={view} lastDay={lastDay} />
            </Card>
          </div>

          <Card className="p-5">
            <h2 className="mb-3 text-base font-semibold">Month grid</h2>
            <div className="overflow-x-auto">
              <table className="border-separate border-spacing-1 text-xs">
                <thead>
                  <tr>
                    <th className="sticky left-0 bg-surface" />
                    {Array.from({ length: view.days_in_month }, (_, i) => (
                      <th key={i} className={`w-6 font-normal ${isCurrent && i + 1 === lastDay ? 'font-semibold text-accent' : 'text-muted'}`}>{i + 1}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {view.tasks.map((task, t) => (
                    <tr key={t}>
                      <td className="sticky left-0 max-w-40 truncate bg-surface pr-3 text-sm text-ink">{task}</td>
                      {Array.from({ length: view.days_in_month }, (_, i) => {
                        const day = i + 1;
                        const done = doneOn(day).includes(t);
                        const locked = day > lastDay; // future days can't be ticked
                        return (
                          <td key={day}>
                            <button
                              disabled={locked}
                              onClick={() => toggle(t, day)}
                              aria-label={`${task}, day ${day}: ${done ? 'done' : 'not done'}`}
                              className={`block h-6 w-6 rounded-md transition-colors ${done ? 'bg-accent' : locked ? 'bg-surface-2/50' : 'bg-surface-2 hover:bg-accent/30'}`}
                            />
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      <Modal open={editing} title={`Tasks for ${monthLabel(view.month)}`} onClose={() => setEditing(false)}>
        <p className="mb-4 text-sm text-muted">Up to {maxTasks} short daily tasks. Rename freely; clearing a task at the end removes it and its ticks.</p>
        <div className="grid max-h-[50vh] gap-2 overflow-y-auto pr-1">
          {draft.map((value, i) => (
            <div key={i} className="flex items-center gap-2">
              <span className="w-5 text-right font-mono text-xs text-muted">{i + 1}</span>
              <Input value={value} maxLength={40} placeholder={i === 0 ? 'e.g. Gym' : i === 1 ? 'e.g. 3 DSA problems' : ''}
                onChange={(e) => setDraft(draft.map((d, j) => (j === i ? e.target.value : d)))} />
            </div>
          ))}
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setEditing(false)}>Cancel</Button>
          <Button loading={saving} onClick={saveTasks} disabled={!draft.some((d) => d.trim())}>Save tasks</Button>
        </div>
      </Modal>
    </div>
  );
}
