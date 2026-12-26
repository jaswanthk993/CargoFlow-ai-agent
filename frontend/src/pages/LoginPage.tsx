import { useState, type FormEvent } from 'react';
import { ShieldCheck } from 'lucide-react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { useAuth } from '@/context/AuthContext';
import { ApiError } from '@/lib/api';

const ENABLE_DEMO_LOGIN = import.meta.env.DEV
  ? import.meta.env.VITE_ENABLE_DEMO_LOGIN !== 'false'
  : import.meta.env.VITE_ENABLE_DEMO_LOGIN === 'true';
const DEMO_PASSWORD = import.meta.env.VITE_DEMO_PASSWORD || (ENABLE_DEMO_LOGIN ? 'DemoPassword123!' : '');

const DEMO_ACCOUNTS = [
  { label: 'Ops Manager', email: 'ops.manager@cargoflow.demo' },
  { label: 'Coordinator', email: 'coordinator@cargoflow.demo' },
  { label: 'Importer', email: 'importer@cargoflow.demo' },
  { label: 'Admin', email: 'admin@cargoflow.demo' },
];

function getSafeRedirectPath(raw: unknown): string {
  if (typeof raw === 'string' && raw.startsWith('/') && !raw.startsWith('//') && raw !== '/login') {
    return raw;
  }
  return '/dashboard';
}

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTarget = getSafeRedirectPath(
    (location.state as { from?: unknown } | null)?.from
  );

  const [email, setEmail] = useState(ENABLE_DEMO_LOGIN ? 'ops.manager@cargoflow.demo' : '');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (user) {
    return <Navigate to={redirectTarget} replace />;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate(redirectTarget, { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError('Unable to reach CargoFlow AI backend. Please verify the API server is running.');
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 px-4 py-12">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-600 text-white">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">CargoFlow AI</h1>
          <p className="mt-1 text-sm text-slate-400">
            Autonomous Logistics Exception Investigation &amp; Verification
          </p>
        </div>

        <Card className="border-slate-800 bg-white">
          <CardHeader>
            <CardTitle>Sign in to Operations Console</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
              <div>
                <label htmlFor="email" className="mb-1.5 block text-xs font-medium text-slate-700">
                  Work Email
                </label>
                <Input
                  id="email"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    if (error) setError(null);
                  }}
                  placeholder="name@company.com"
                />
              </div>

              <div>
                <label htmlFor="password" className="mb-1.5 block text-xs font-medium text-slate-700">
                  Password
                </label>
                <Input
                  id="password"
                  type="password"
                  required
                  minLength={6}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (error) setError(null);
                  }}
                />
              </div>

              {error ? (
                <div
                  role="alert"
                  className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700"
                >
                  {error}
                </div>
              ) : null}

              <Button type="submit" variant="secondary" className="w-full" disabled={submitting}>
                {submitting ? 'Signing in...' : 'Sign In'}
              </Button>
            </form>

            {ENABLE_DEMO_LOGIN ? (
              <div className="border-t border-slate-100 pt-4">
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-medium text-slate-600">
                    Synthetic Demo Accounts (Dev Only)
                  </span>
                  <Badge tone="warning">Demo</Badge>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {DEMO_ACCOUNTS.map((acct) => (
                    <button
                      key={acct.email}
                      type="button"
                      onClick={() => {
                        setEmail(acct.email);
                        setPassword(DEMO_PASSWORD);
                        setError(null);
                      }}
                      className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-left text-xs text-slate-700 transition-colors hover:bg-slate-100"
                    >
                      <span className="block font-medium">{acct.label}</span>
                      <span className="block truncate text-[11px] text-slate-500">{acct.email}</span>
                    </button>
                  ))}
                </div>
              </div>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
