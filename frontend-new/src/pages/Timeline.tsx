import { useEffect, useState, type FormEvent } from 'react';
import { CalendarDays, Plus, Trash2 } from 'lucide-react';
import { addTimelineEvent, deleteTimelineEvent, getTimeline, type TimelineEvent, errorMessage } from '../lib/api';
import { Card, PageHeader, Spinner, EmptyState, Badge } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Field, Input, Textarea } from '../components/ui/Field';
import { Modal } from '../components/ui/Modal';
import { useToast } from '../components/ui/toastContext';
import { formatDate, isPast } from '../lib/format';

export function Timeline() {
  const toast = useToast();
  const [events, setEvents] = useState<TimelineEvent[] | null>(null);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ event_title: '', description: '', event_date: '' });
  const [saving, setSaving] = useState(false);

  const load = () => getTimeline().then(setEvents).catch((e) => { toast(errorMessage(e), 'error'); setEvents([]); });
  useEffect(() => { load(); }, []);

  const onAdd = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await addTimelineEvent(form.event_title.trim(), form.description.trim(), form.event_date);
      setForm({ event_title: '', description: '', event_date: '' });
      setOpen(false);
      toast('Event added');
      await load();
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setSaving(false);
    }
  };

  const onDelete = async (ev: TimelineEvent) => {
    try {
      await deleteTimelineEvent(ev.id);
      setEvents((prev) => prev?.filter((x) => x.id !== ev.id) || null);
      toast('Event removed');
    } catch (err) {
      toast(errorMessage(err), 'error');
    }
  };

  const upcoming = (events || []).filter((e) => !isPast(e.event_date)).reverse();
  const past = (events || []).filter((e) => isPast(e.event_date));

  const renderList = (list: TimelineEvent[]) => (
    <ol className="relative ml-2 border-l border-line">
      {list.map((ev) => (
        <li key={ev.id} className="group relative pb-6 pl-6 last:pb-0">
          <span className="absolute -left-[5px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-bg bg-accent" />
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-xs font-medium text-muted">{formatDate(ev.event_date, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })}</p>
              <p className="mt-0.5 text-sm font-semibold text-ink">{ev.event_title}</p>
              {ev.description && <p className="mt-1 text-sm text-muted">{ev.description}</p>}
            </div>
            <button onClick={() => onDelete(ev)} className="rounded-md p-1.5 text-muted opacity-100 hover:bg-danger/10 hover:text-danger sm:opacity-0 sm:group-hover:opacity-100" aria-label={`Delete ${ev.event_title}`}>
              <Trash2 size={14} />
            </button>
          </div>
        </li>
      ))}
    </ol>
  );

  return (
    <div>
      <PageHeader
        title="Timeline"
        description="Deadlines, exams, interviews and milestones, in order."
        action={<Button icon={<Plus size={16} />} onClick={() => setOpen(true)}>Add event</Button>}
      />

      {events === null ? (
        <Spinner label="Loading timeline" />
      ) : events.length === 0 ? (
        <Card>
          <EmptyState
            icon={<CalendarDays size={22} />}
            title="Nothing on your timeline"
            body="Add an event here, or just tell YUDO in chat: “Capgemini test on 28 September”."
            action={<Button icon={<Plus size={16} />} onClick={() => setOpen(true)}>Add your first event</Button>}
          />
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card className="p-5">
            <div className="mb-4 flex items-center gap-2">
              <h2 className="text-base font-semibold">Upcoming</h2>
              <Badge tone="accent">{upcoming.length}</Badge>
            </div>
            {upcoming.length ? renderList(upcoming) : <p className="text-sm text-muted">Nothing coming up.</p>}
          </Card>
          <Card className="p-5">
            <div className="mb-4 flex items-center gap-2">
              <h2 className="text-base font-semibold">Past</h2>
              <Badge>{past.length}</Badge>
            </div>
            {past.length ? renderList(past) : <p className="text-sm text-muted">No past events.</p>}
          </Card>
        </div>
      )}

      <Modal open={open} title="Add timeline event" onClose={() => setOpen(false)}>
        <form onSubmit={onAdd} className="space-y-4">
          <Field label="Title">
            <Input required value={form.event_title} onChange={(e) => setForm({ ...form, event_title: e.target.value })} placeholder="e.g. TCS NQT exam" />
          </Field>
          <Field label="Date">
            <Input required type="date" value={form.event_date} onChange={(e) => setForm({ ...form, event_date: e.target.value })} />
          </Field>
          <Field label="Details (optional)">
            <Textarea rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="Time, place, what to prepare" />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" loading={saving}>Add event</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
