import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { FileText, StickyNote, Target, CheckCircle2, MessageSquare, Upload, PenLine, BookOpen, ArrowRight } from 'lucide-react';
import { getDashboardStats, type DashboardStats } from '../lib/api';
import { supabase } from '../lib/supabase';
import { Card, PageHeader, Spinner, Badge } from '../components/ui/Card';
import { formatDate } from '../lib/format';

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening';
}

export function Dashboard() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [error, setError] = useState('');
  const [name, setName] = useState('');

  useEffect(() => {
    getDashboardStats().then(setStats).catch((e) => setError(e.message));
    supabase.auth.getUser().then(({ data }) => {
      const meta = data.user?.user_metadata || {};
      setName(String(meta.full_name || meta.name || '').split(' ')[0]);
    });
  }, []);

  const openGoals = stats ? stats.goals.pending + stats.goals.in_progress : 0;
  const completion = stats?.goals.total ? Math.round((stats.goals.completed / stats.goals.total) * 100) : 0;

  const tiles = stats
    ? [
        { label: 'Documents', value: stats.documents, icon: FileText, to: '/app/documents' },
        { label: 'Notes', value: stats.notes, icon: StickyNote, to: '/app/notes' },
        { label: 'Open goals', value: openGoals, icon: Target, to: '/app/goals' },
        { label: 'Goals done', value: stats.goals.completed, icon: CheckCircle2, to: '/app/goals' },
      ]
    : [];

  const actions = [
    { label: 'Ask YUDO', body: 'Question anything you have stored', icon: MessageSquare, to: '/app/chat' },
    { label: 'Upload a document', body: 'Certificates, IDs, PDFs, notes', icon: Upload, to: '/app/documents?upload=1' },
    { label: 'Write a note', body: 'Expenses, ideas, reminders', icon: PenLine, to: '/app/notes' },
  ];

  return (
    <div>
      <PageHeader title={`${greeting()}${name ? `, ${name}` : ''}`} description="Here's what's in your second brain today." />

      {error && <Card className="mb-6 p-4 text-sm text-danger">Couldn't load your dashboard: {error}</Card>}
      {!stats && !error && <Spinner label="Loading your dashboard" />}

      {stats && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 lg:gap-4">
            {tiles.map(({ label, value, icon: Icon, to }) => (
              <Link key={label} to={to}>
                <Card className="p-4 transition-colors hover:border-accent/40 sm:p-5">
                  <div className="flex items-center justify-between text-muted">
                    <span className="text-sm">{label}</span>
                    <Icon size={18} />
                  </div>
                  <p className="mt-3 font-headline text-3xl font-bold text-ink">{value}</p>
                </Card>
              </Link>
            ))}
          </div>

          <div className="grid gap-3 sm:grid-cols-3 lg:gap-4">
            {actions.map(({ label, body, icon: Icon, to }) => (
              <Link key={label} to={to} className="group">
                <Card className="flex items-center gap-4 p-4 transition-colors group-hover:border-accent/40">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-accent/10 text-accent">
                    <Icon size={18} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold text-ink">{label}</p>
                    <p className="truncate text-xs text-muted">{body}</p>
                  </div>
                  <ArrowRight size={16} className="text-muted transition-transform group-hover:translate-x-0.5" />
                </Card>
              </Link>
            ))}
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="p-5 lg:col-span-2">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-base font-semibold">Latest timeline events</h2>
                <Link to="/app/timeline" className="text-sm font-medium text-accent hover:underline">View all</Link>
              </div>
              {stats.recent_timeline.length === 0 ? (
                <p className="text-sm text-muted">No events yet. Tell YUDO "my exam is on 12 Dec" and it will add it here.</p>
              ) : (
                <ul className="divide-y divide-line">
                  {stats.recent_timeline.map((ev, i) => (
                    <li key={i} className="flex items-center justify-between gap-4 py-3">
                      <span className="text-sm font-medium text-ink">{ev.event_title}</span>
                      <span className="shrink-0 text-xs text-muted">{formatDate(ev.event_date)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <div className="space-y-4">
              <Card className="p-5">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-base font-semibold">Goal progress</h2>
                  <span className="text-sm font-medium text-ink">{completion}%</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-surface-2">
                  <div className="h-full rounded-full bg-accent transition-all" style={{ width: `${completion}%` }} />
                </div>
                <p className="mt-3 text-xs text-muted">
                  {stats.goals.completed} of {stats.goals.total} goals completed
                </p>
              </Card>

              <Card className="p-5">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="flex items-center gap-2 text-base font-semibold"><BookOpen size={16} /> Latest journal</h2>
                  {stats.latest_journal && <Badge tone="accent">{stats.latest_journal.mood}</Badge>}
                </div>
                {stats.latest_journal ? (
                  <>
                    <p className="line-clamp-3 text-sm text-ink">{stats.latest_journal.entry_text}</p>
                    <p className="mt-2 text-xs text-muted">{formatDate(stats.latest_journal.date)}</p>
                  </>
                ) : (
                  <p className="text-sm text-muted">
                    Nothing yet. <Link to="/app/journal" className="font-medium text-accent hover:underline">Write today's entry</Link>
                  </p>
                )}
              </Card>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
