import { useEffect, useState, type FormEvent } from 'react';
import { BookOpen, Plus, Trash2 } from 'lucide-react';
import { addJournalEntry, deleteJournalEntry, getJournal, type JournalEntry, errorMessage } from '../lib/api';
import { Card, PageHeader, Spinner, EmptyState, Badge } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Field, Input, Textarea } from '../components/ui/Field';
import { Modal } from '../components/ui/Modal';
import { useToast } from '../components/ui/toastContext';
import { formatDate } from '../lib/format';

const MOODS = ['happy', 'motivated', 'neutral', 'tired', 'stressed', 'sad'] as const;
const MOOD_TONE: Record<string, 'success' | 'accent' | 'neutral' | 'warning' | 'danger'> = {
  happy: 'success', motivated: 'accent', neutral: 'neutral', tired: 'warning', stressed: 'danger', sad: 'neutral',
};

export function Journal() {
  const toast = useToast();
  const [entries, setEntries] = useState<JournalEntry[] | null>(null);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ entry_text: '', mood: 'neutral', entry_date: '' });
  const [saving, setSaving] = useState(false);
  const [toDelete, setToDelete] = useState<JournalEntry | null>(null);

  const load = () => getJournal().then(setEntries).catch((e) => { toast(errorMessage(e), 'error'); setEntries([]); });
  useEffect(() => { load(); }, []);

  const onSave = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await addJournalEntry(form.entry_text.trim(), form.mood, form.entry_date);
      setForm({ entry_text: '', mood: 'neutral', entry_date: '' });
      setOpen(false);
      toast('Entry saved');
      await load();
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setSaving(false);
    }
  };

  const onDelete = async () => {
    if (!toDelete) return;
    try {
      await deleteJournalEntry(toDelete.id);
      setEntries((prev) => prev?.filter((x) => x.id !== toDelete.id) || null);
      toast('Entry deleted');
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setToDelete(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="Journal"
        description="A few lines a day. YUDO can spot patterns in your mood over time."
        action={<Button icon={<Plus size={16} />} onClick={() => setOpen(true)}>New entry</Button>}
      />

      {entries === null ? (
        <Spinner label="Loading journal" />
      ) : entries.length === 0 ? (
        <Card>
          <EmptyState
            icon={<BookOpen size={22} />}
            title="Your journal is empty"
            body="Write how today went. Even one sentence is enough."
            action={<Button icon={<Plus size={16} />} onClick={() => setOpen(true)}>Write today's entry</Button>}
          />
        </Card>
      ) : (
        <div className="mx-auto max-w-3xl space-y-3">
          {entries.map((en) => (
            <Card key={en.id} className="group p-5">
              <div className="mb-2 flex items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-semibold text-ink">{formatDate(en.date, { weekday: 'long', day: 'numeric', month: 'long' })}</span>
                  <Badge tone={MOOD_TONE[en.mood] || 'neutral'}>{en.mood}</Badge>
                </div>
                <button onClick={() => setToDelete(en)} className="rounded-md p-1.5 text-muted opacity-100 hover:bg-danger/10 hover:text-danger sm:opacity-0 sm:group-hover:opacity-100" aria-label="Delete entry">
                  <Trash2 size={14} />
                </button>
              </div>
              <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">{en.entry_text}</p>
            </Card>
          ))}
        </div>
      )}

      <Modal open={open} title="New journal entry" onClose={() => setOpen(false)}>
        <form onSubmit={onSave} className="space-y-4">
          <Field label="How did today go?">
            <Textarea required rows={5} value={form.entry_text} onChange={(e) => setForm({ ...form, entry_text: e.target.value })} placeholder="Write freely…" />
          </Field>
          <div>
            <span className="text-sm font-medium text-ink">Mood</span>
            <div className="mt-2 flex flex-wrap gap-2">
              {MOODS.map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setForm({ ...form, mood: m })}
                  className={`rounded-lg border px-3 py-1.5 text-sm capitalize transition-colors ${form.mood === m ? 'border-accent bg-accent/10 text-accent' : 'border-line text-muted hover:text-ink'}`}
                >
                  {m}
                </button>
              ))}
            </div>
          </div>
          <Field label="Date" hint="Leave empty for today.">
            <Input type="date" value={form.entry_date} onChange={(e) => setForm({ ...form, entry_date: e.target.value })} />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" loading={saving}>Save entry</Button>
          </div>
        </form>
      </Modal>

      <Modal open={!!toDelete} title="Delete entry?" onClose={() => setToDelete(null)}>
        <p className="text-sm text-muted">This journal entry will be permanently removed.</p>
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setToDelete(null)}>Cancel</Button>
          <Button variant="danger" icon={<Trash2 size={16} />} onClick={onDelete}>Delete</Button>
        </div>
      </Modal>
    </div>
  );
}
