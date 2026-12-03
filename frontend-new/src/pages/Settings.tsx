import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { LogOut, Monitor, Moon, Sun } from 'lucide-react';
import { supabase } from '../lib/supabase';
import { getPlan, type PlanSummary } from '../lib/api';
import { getSavedTheme, saveTheme, type Theme } from '../lib/theme';
import { Badge, Card, PageHeader } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Field, Input } from '../components/ui/Field';
import { useToast } from '../components/ui/toastContext';

const THEMES: { value: Theme; label: string; icon: typeof Sun }[] = [
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
  { value: 'system', label: 'System', icon: Monitor },
];

/** One "used / limit" row with a thin progress bar. */
function UsageRow({ label, used, limit, unit = '' }: { label: string; used: number; limit: number; unit?: string }) {
  const percent = limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 0;
  return (
    <div>
      <div className="mb-1 flex justify-between text-sm">
        <span className="text-muted">{label}</span>
        <span className="font-mono text-ink">{used.toLocaleString()} / {limit.toLocaleString()}{unit}</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-surface-2" role="progressbar" aria-label={label} aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
        <div className={`h-full rounded-full ${percent >= 100 ? 'bg-danger' : 'bg-accent'}`} style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

export function Settings() {
  const toast = useToast();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [name, setName] = useState('');
  const [savingName, setSavingName] = useState(false);
  const [password, setPassword] = useState('');
  const [savingPw, setSavingPw] = useState(false);
  const [theme, setTheme] = useState<Theme>(getSavedTheme());
  const [plan, setPlan] = useState<PlanSummary | null>(null);

  useEffect(() => {
    supabase.auth.getUser().then(({ data }) => {
      setEmail(data.user?.email || '');
      const meta = data.user?.user_metadata || {};
      setName(String(meta.full_name || meta.name || ''));
    });
    getPlan().then(setPlan).catch(() => {});
  }, []);

  const onSaveName = async (e: FormEvent) => {
    e.preventDefault();
    setSavingName(true);
    const { error } = await supabase.auth.updateUser({ data: { full_name: name.trim() } });
    setSavingName(false);
    toast(error ? error.message : 'Name updated', error ? 'error' : 'success');
  };

  const onSavePassword = async (e: FormEvent) => {
    e.preventDefault();
    setSavingPw(true);
    const { error } = await supabase.auth.updateUser({ password });
    setSavingPw(false);
    if (!error) setPassword('');
    toast(error ? error.message : 'Password changed', error ? 'error' : 'success');
  };

  const chooseTheme = (t: Theme) => {
    setTheme(t);
    saveTheme(t);
  };

  const logout = async () => {
    await supabase.auth.signOut();
    navigate('/login');
  };

  return (
    <div className="max-w-2xl">
      <PageHeader title="Settings" description="Your account and how YUDO looks." />

      <div className="space-y-4">
        <Card className="p-5">
          <h2 className="mb-4 text-base font-semibold">Profile</h2>
          <form onSubmit={onSaveName} className="space-y-4">
            <Field label="Email"><Input value={email} disabled /></Field>
            <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Your name" /></Field>
            <Button type="submit" loading={savingName} disabled={!name.trim()}>Save name</Button>
          </form>
        </Card>

        {plan && (
          <Card className="p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-semibold">Plan and usage</h2>
              <Badge tone="accent">{plan.plan.name}</Badge>
            </div>
            <p className="mb-4 text-sm text-muted">
              Your answers come from <span className="text-ink">{plan.plan.model_name}</span>. Chats reset every day at midnight.
            </p>
            <div className="space-y-4">
              <UsageRow label="Chats today" used={plan.usage.chats_today} limit={plan.plan.chats_per_day} />
              <UsageRow label="Documents" used={plan.usage.documents} limit={plan.plan.max_documents} />
              <UsageRow label="Storage" used={Math.round(plan.usage.storage_bytes / 1048576)} limit={plan.plan.max_storage_mb} unit=" MB" />
            </div>
            {plan.next_plan && (
              <p className="mt-4 border-t border-line pt-4 text-sm text-muted">
                {plan.next_plan.name} (₹{plan.next_plan.price_inr}/month): {plan.next_plan.chats_per_day} chats a day,{' '}
                {plan.next_plan.max_documents.toLocaleString()} documents, {plan.next_plan.meter_tasks} daily tasks. Paid plans are coming soon.
              </p>
            )}
          </Card>
        )}

        <Card className="p-5">
          <h2 className="mb-4 text-base font-semibold">Appearance</h2>
          <div className="grid grid-cols-3 gap-2">
            {THEMES.map(({ value, label, icon: Icon }) => (
              <button
                key={value}
                onClick={() => chooseTheme(value)}
                className={`flex flex-col items-center gap-2 rounded-lg border px-3 py-4 text-sm transition-colors ${theme === value ? 'border-accent bg-accent/10 text-accent' : 'border-line text-muted hover:text-ink'}`}
                aria-pressed={theme === value}
              >
                <Icon size={18} /> {label}
              </button>
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="mb-4 text-base font-semibold">Change password</h2>
          <form onSubmit={onSavePassword} className="space-y-4">
            <Field label="New password" hint="At least 8 characters.">
              <Input type="password" autoComplete="new-password" minLength={8} required value={password} onChange={(e) => setPassword(e.target.value)} />
            </Field>
            <Button type="submit" loading={savingPw}>Update password</Button>
          </form>
        </Card>

        <Card className="flex items-center justify-between p-5">
          <div>
            <h2 className="text-base font-semibold">Log out</h2>
            <p className="text-sm text-muted">Sign out of YUDO on this device.</p>
          </div>
          <Button variant="secondary" icon={<LogOut size={16} />} onClick={logout}>Log out</Button>
        </Card>
      </div>
    </div>
  );
}
