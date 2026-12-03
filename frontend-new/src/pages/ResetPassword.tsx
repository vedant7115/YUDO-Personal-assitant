import { useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { supabase } from '../lib/supabase';
import { AuthShell } from '../components/AuthShell';
import { Button } from '../components/ui/Button';
import { Field, Input } from '../components/ui/Field';

/**
 * Landing page for the email reset link. Supabase reads the recovery token from
 * the URL and opens a temporary session; we then let the user set a new password.
 */
export function ResetPassword() {
  const navigate = useNavigate();
  const [ready, setReady] = useState(false);
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const { data } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === 'PASSWORD_RECOVERY' || session) setReady(true);
    });
    supabase.auth.getSession().then(({ data: s }) => s.session && setReady(true));
    return () => data.subscription.unsubscribe();
  }, []);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (password !== confirm) return setError("Passwords don't match.");
    setLoading(true);
    setError('');
    const { error } = await supabase.auth.updateUser({ password });
    setLoading(false);
    if (error) setError(error.message);
    else navigate('/app/dashboard');
  };

  return (
    <AuthShell
      title="Choose a new password"
      subtitle={ready ? 'Set a new password for your account.' : 'Checking your reset link…'}
      footer={<Link to="/login" className="font-medium text-accent hover:underline">Back to log in</Link>}
    >
      {ready ? (
        <form onSubmit={onSubmit} className="space-y-4">
          <Field label="New password" hint="At least 8 characters.">
            <Input type="password" autoComplete="new-password" minLength={8} required value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <Field label="Confirm password">
            <Input type="password" autoComplete="new-password" minLength={8} required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          </Field>
          {error && <p className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">{error}</p>}
          <Button type="submit" loading={loading} className="w-full">Save new password</Button>
        </form>
      ) : (
        <p className="text-sm text-muted">
          If nothing happens, the link may have expired. <Link to="/forgot-password" className="font-medium text-accent hover:underline">Request a new one</Link>.
        </p>
      )}
    </AuthShell>
  );
}
