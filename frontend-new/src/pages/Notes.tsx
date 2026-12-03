import { useEffect, useState } from 'react';
import { StickyNote, Pencil, Trash2, Check, X } from 'lucide-react';
import { addNote, deleteNote, getNotes, updateNote, type Note, errorMessage } from '../lib/api';
import { Card, PageHeader, Spinner, EmptyState } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Textarea } from '../components/ui/Field';
import { Modal } from '../components/ui/Modal';
import { useToast } from '../components/ui/toastContext';
import { formatDate } from '../lib/format';

export function Notes() {
  const toast = useToast();
  const [notes, setNotes] = useState<Note[] | null>(null);
  const [draft, setDraft] = useState('');
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editText, setEditText] = useState('');
  const [toDelete, setToDelete] = useState<Note | null>(null);

  const load = () => getNotes().then(setNotes).catch((e) => { toast(errorMessage(e), 'error'); setNotes([]); });
  useEffect(() => { load(); }, []);

  const save = async () => {
    if (!draft.trim()) return;
    setSaving(true);
    try {
      await addNote(draft.trim());
      setDraft('');
      toast('Note saved');
      await load();
    } catch (e) {
      toast(errorMessage(e), 'error');
    } finally {
      setSaving(false);
    }
  };

  const saveEdit = async (id: string) => {
    if (!editText.trim()) return;
    try {
      await updateNote(id, editText.trim());
      setNotes((prev) => prev?.map((n) => (n.id === id ? { ...n, content: editText.trim() } : n)) || null);
      setEditingId(null);
      toast('Note updated');
    } catch (e) {
      toast(errorMessage(e), 'error');
    }
  };

  const confirmDelete = async () => {
    if (!toDelete) return;
    try {
      await deleteNote(toDelete.id);
      setNotes((prev) => prev?.filter((n) => n.id !== toDelete.id) || null);
      toast('Note deleted');
    } catch (e) {
      toast(errorMessage(e), 'error');
    } finally {
      setToDelete(null);
    }
  };

  return (
    <div>
      <PageHeader title="Notes" description="Jot anything down. YUDO remembers it and can do the maths later." />

      <Card className="mb-6 p-4">
        <Textarea
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) save(); }}
          rows={3}
          placeholder={'e.g. "Gave Rahul ₹500, he returned ₹300" or "Passport renewal due in March"'}
          className="border-0 px-0 focus:ring-0"
        />
        <div className="mt-2 flex items-center justify-between border-t border-line pt-3">
          <span className="hidden text-xs text-muted sm:inline">Ctrl + Enter to save</span>
          <Button onClick={save} loading={saving} disabled={!draft.trim()} className="ml-auto">Save note</Button>
        </div>
      </Card>

      {notes === null ? (
        <Spinner label="Loading notes" />
      ) : notes.length === 0 ? (
        <Card>
          <EmptyState icon={<StickyNote size={22} />} title="No notes yet" body="Your first note will show up here. Later, ask YUDO things like “who owes me money?”" />
        </Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {notes.map((n) => (
            <Card key={n.id} className="group flex flex-col p-4">
              {editingId === n.id ? (
                <>
                  <Textarea value={editText} onChange={(e) => setEditText(e.target.value)} rows={4} autoFocus />
                  <div className="mt-3 flex justify-end gap-2">
                    <Button size="sm" variant="ghost" icon={<X size={14} />} onClick={() => setEditingId(null)}>Cancel</Button>
                    <Button size="sm" icon={<Check size={14} />} onClick={() => saveEdit(n.id)} disabled={!editText.trim()}>Save</Button>
                  </div>
                </>
              ) : (
                <>
                  <p className="flex-1 whitespace-pre-wrap text-sm leading-relaxed text-ink">{n.content}</p>
                  <div className="mt-4 flex items-center justify-between">
                    <span className="text-xs text-muted">{formatDate(n.date)}</span>
                    <div className="flex gap-1 opacity-100 transition-opacity sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100">
                      <button onClick={() => { setEditingId(n.id); setEditText(n.content); }} className="rounded-md p-1.5 text-muted hover:bg-surface-2 hover:text-ink" aria-label="Edit note">
                        <Pencil size={14} />
                      </button>
                      <button onClick={() => setToDelete(n)} className="rounded-md p-1.5 text-muted hover:bg-danger/10 hover:text-danger" aria-label="Delete note">
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </div>
                </>
              )}
            </Card>
          ))}
        </div>
      )}

      <Modal open={!!toDelete} title="Delete note?" onClose={() => setToDelete(null)}>
        <p className="line-clamp-4 text-sm text-muted">“{toDelete?.content}”</p>
        <p className="mt-3 text-sm text-muted">YUDO will forget it. This can't be undone.</p>
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setToDelete(null)}>Cancel</Button>
          <Button variant="danger" icon={<Trash2 size={16} />} onClick={confirmDelete}>Delete</Button>
        </div>
      </Modal>
    </div>
  );
}
