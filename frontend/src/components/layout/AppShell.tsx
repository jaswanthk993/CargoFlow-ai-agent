import { useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  Bot,
  CheckSquare,
  ClipboardCheck,
  FileText,
  History,
  LayoutDashboard,
  LogOut,
  Package,
  Settings,
  ShieldCheck,
} from 'lucide-react';
import { NavLink, Outlet } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { useAuth } from '@/context/AuthContext';
import { authApi } from '@/lib/api';
import { cn } from '@/lib/utils';

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/shipments', label: 'Shipments', icon: Package },
  { to: '/documents', label: 'Documents', icon: FileText },
  { to: '/exceptions', label: 'Exceptions', icon: AlertTriangle },
  { to: '/agents', label: 'AI Agent Activity', icon: Bot },
  { to: '/approvals', label: 'Approvals', icon: CheckSquare },
  { to: '/actions', label: 'Corrective Actions', icon: ClipboardCheck },
  { to: '/audit', label: 'Audit Logs', icon: History },
  { to: '/settings', label: 'Settings', icon: Settings },
];

const ROLE_LABELS: Record<string, string> = {
  admin: 'Business Owner / Admin',
  ops_manager: 'Operations Manager',
  coordinator: 'Logistics Coordinator',
  customer: 'Importer / Exporter',
};

export function AppShell() {
  const { user, logout } = useAuth();
  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: authApi.health,
    refetchInterval: 30000,
  });

  const isHealthy = healthQuery.data?.status === 'ok';

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside className="flex w-64 shrink-0 flex-col border-r border-slate-200 bg-slate-950 text-slate-100">
        <div className="flex items-center gap-2.5 border-b border-slate-800 px-5 py-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500 text-white">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-tight text-white">CargoFlow AI</p>
            <p className="text-[11px] text-slate-400">Exception Resolution</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4" aria-label="Main navigation">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                  isActive
                    ? 'bg-indigo-600 text-white'
                    : 'text-slate-300 hover:bg-slate-900 hover:text-white'
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-slate-800 p-4">
          <div className="mb-3 rounded-lg bg-slate-900 p-3">
            <p className="truncate text-xs font-semibold text-white">{user?.name}</p>
            <p className="truncate text-[11px] text-slate-400">
              {user?.organization?.name ?? 'Organization'}
            </p>
            <div className="mt-2">
              <Badge tone="info" className="border-indigo-500/30 bg-indigo-500/15 text-indigo-200">
                {ROLE_LABELS[user?.role ?? ''] ?? user?.role}
              </Badge>
            </div>
          </div>
          <Button
            variant="ghost"
            size="sm"
            className="w-full justify-start text-slate-300 hover:bg-slate-900 hover:text-white"
            onClick={() => void logout()}
          >
            <LogOut className="h-4 w-4" />
            Sign out
          </Button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between border-b border-slate-200 bg-white px-6">
          <div className="flex items-center gap-3 text-xs text-slate-500">
            <span className="font-medium text-slate-700">
              {user?.organization?.name ?? 'CargoFlow Workspace'}
            </span>
            <span>•</span>
            <span>Evidence-Driven Operations</span>
          </div>
          <div className="flex items-center gap-2">
            <span
              className={cn(
                'h-2 w-2 rounded-full',
                healthQuery.isLoading
                  ? 'bg-amber-400'
                  : isHealthy
                    ? 'bg-emerald-500'
                    : 'bg-rose-500'
              )}
            />
            <span className="text-xs font-medium text-slate-600">
              {healthQuery.isLoading
                ? 'Checking API...'
                : isHealthy
                  ? `API & DB Connected (${healthQuery.data?.environment})`
                  : 'API Unavailable'}
            </span>
          </div>
        </header>

        <main className="flex-1 p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
