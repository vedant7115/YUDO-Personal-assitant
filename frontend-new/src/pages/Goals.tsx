import { useEffect, useState, type FormEvent } from 'react';
import { Target, Plus, Trash2 } from 'lucide-react';
import { addGoal, deleteGoal, getGoals, updateGoalStatus, type Goal, type GoalStatus, errorMessage } from '../lib/api';
import { Card, PageHeader, Spinner, EmptyState } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Field, Input, Textarea } from '../components/ui/Field';
import { Modal } from '../components/ui/Modal';
import { useToast } from '../components/ui/toastContext';
import { formatDate, isPast } from '../lib/format';

const COLUMNS: { status: GoalStatus; label: string; dot: string }[] = [
  { status: 'pending', label: 'To do', dot: 'bg-muted' },
  { status: 'in-progress', label: 'In progress', dot: 'bg-warning' },
  { status: 'completed', label: 'Done', dot: 'bg-success' },
];

export function Goals() {
  const toast = useToast();
  const [goals, setGoals] = useState<Goal[] | null>(null);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ goal_title: '', description: '', deadline: '' });
  const [saving, setSaving] = useState(false);

  const load = () => getGoals().then(setGoals).catch((e) => { toast(errorMessage(e), 'error'); setGoals([]); });
  useEffect(() => { load(); }, []);

  const onAdd = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await addGoal(form.goal_title.trim(), form.description.trim(), form.deadline || null);
      setForm({ goal_title: '', description: '', deadline: '' });
      setOpen(false);
      toast('Goal added');
      await load();
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setSaving(false);
    }
  };

  const setStatus = async (goal: Goal, status: GoalStatus) => {
    const previous = goal.status;
    setGoals((prev) => prev?.map((g) => (g.id === goal.id ? { ...g, status } : g)) || null);
    try {
      await updateGoalStatus(goal.id, status);
    } catch (err) {
      setGoals((prev) => prev?.map((g) => (g.id === goal.id ? { ...g, status: previous } : g)) || null);
      toast(errorMessage(err), 'error');
    }
  };

  const onDelete = async (goal: Goal) => {
    try {
      await deleteGoal(goal.id);
      setGoals((prev) => prev?.filter((g) => g.id !== goal.id) || null);
      toast('Goal removed');
    } catch (err) {
      toast(errorMessage(err), 'error');
    }
  };

  return (
    <div>
      <PageHeader
        title="Goals"
        description="What you're working towards, and how far you've got."
        action={<Button icon={<Plus size={16} />} onClick={() => setOpen(true)}>Add goal</Button>}
      />

      {goals === null ? (
        <Spinner label="Loading goals" />
      ) : goals.length === 0 ? (
        <Card>
          <EmptyState
            icon={<Target size={22} />}
            title="No goals yet"
            body="Add one here, or tell YUDO: “Goal: finish the EPAM course by 30 November”."
            action={<Button icon={<Plus size={16} />} onClick={() => setOpen(true)}>Add your first goal</Button>}
          />
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-3">
          {COLUMNS.map((col) => {
            const items = goals.filter((g) => g.status === col.status);
            return (
              <section key={col.status}>
                <div className="mb-3 flex items-center gap-2 px-1">
                  <span className={`h-2 w-2 rounded-full ${col.dot}`} />
                  <h2 className="text-sm font-semibold text-ink">{col.label}</h2>
                  <span className="text-sm text-muted">{items.length}</span>
                </div>
                <div className="space-y-3">
                  {items.map((g) => (
                    <Card key={g.id} className="group p-4">
                      <div className="flex items-start justify-between gap-2">
                        <p className={`text-sm font-semibold ${g.status === 'completed' ? 'text-muted line-through' : 'text-ink'}`}>{g.goal_title}</p>
                        <button onClick={() => onDelete(g)} className="rounded-md p-1 text-muted opacity-100 hover:bg-danger/10 hover:text-danger sm:opacity-0 sm:group-hover:opacity-100" aria-label={`Delete ${g.goal_title}`}>
                          <Trash2 size={14} />
                        </button>
                      </div>
                      {g.description && <p className="mt-1 text-sm text-muted">{g.description}</p>}
                      <div className="mt-3 flex items-center justify-between gap-2">
                        {g.deadline ? (
                          <span className={`text-xs ${isPast(g.deadline) && g.status !== 'completed' ? 'text-danger' : 'text-muted'}`}>
                            Due {formatDate(g.deadline)}
                          </span>
                        ) : <span />}
                        <select
                          value={g.status}
                          onChange={(e) => setStatus(g, e.target.value as GoalStatus)}
                          className="rounded-md border border-line bg-surface px-2 py-1 text-xs text-ink focus:border-accent focus:outline-none"
                          aria-label="Status"
                        >
                          {COLUMNS.map((c) => <option key={c.status} value={c.status}>{c.label}</option>)}
                        </select>
                      </div>
                    </Card>
                  ))}
                  {items.length === 0 && <p className="rounded-card border border-dashed border-line px-4 py-6 text-center text-xs text-muted">Nothing here</p>}
                </div>
              </section>
            );
          })}
        </div>
      )}

      <Modal open={open} title="Add a goal" onClose={() => setOpen(false)}>
        <form onSubmit={onAdd} className="space-y-4">
          <Field label="Goal">
            <Input required value={form.goal_title} onChange={(e) => setForm({ ...form, goal_title: e.target.value })} placeholder="e.g. Solve 100 DSA problems" />
          </Field>
          <Field label="Deadline (optional)">
            <Input type="date" value={form.deadline} onChange={(e) => setForm({ ...form, deadline: e.target.value })} />
          </Field>
          <Field label="Notes (optional)">
            <Textarea rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" loading={saving}>Add goal</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
