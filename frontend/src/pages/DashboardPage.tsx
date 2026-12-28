import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Package,
  Play,
  RotateCcw,
  ShieldAlert,
  Truck,
} from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { ShipmentStatusBadge, formatDateTime } from '@/components/ui/status-badge';
import { useAuth } from '@/context/AuthContext';
import { dashboardApi, demoApi, enterpriseApi, shipmentsApi } from '@/lib/api';

export function DashboardPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canRunDemo = user?.role === 'admin' || user?.role === 'ops_manager' || user?.role === 'coordinator';

  const summaryQuery = useQuery({
    queryKey: ['dashboard', 'summary'],
    queryFn: dashboardApi.summary,
  });
  const activityQuery = useQuery({
    queryKey: ['dashboard', 'activity'],
    queryFn: () => dashboardApi.activity(12),
  });
  const shipmentsQuery = useQuery({
    queryKey: ['shipments', 'recent'],
    queryFn: () => shipmentsApi.list({ page: 1, page_size: 5 }),
  });
  const analyticsQuery = useQuery({
    queryKey: ['dashboard', 'analytics'],
    queryFn: dashboardApi.analytics,
  });
  const enterpriseQuery = useQuery({
    queryKey: ['enterprise', 'analytics'],
    queryFn: enterpriseApi.analytics,
  });
  const demoStatusQuery = useQuery({
    queryKey: ['demo', 'status'],
    queryFn: demoApi.status,
  });

  const invalidateDashboard = () => {
    void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
    void queryClient.invalidateQueries({ queryKey: ['shipments'] });
    void queryClient.invalidateQueries({ queryKey: ['exceptions'] });
    void queryClient.invalidateQueries({ queryKey: ['demo'] });
    void queryClient.invalidateQueries({ queryKey: ['enterprise'] });
    void queryClient.invalidateQueries({ queryKey: ['notifications'] });
  };

  const [demoNotice, setDemoNotice] = useState<string | null>(null);

  const resetDemoMutation = useMutation({
    mutationFn: demoApi.reset,
    onSuccess: (res) => {
      setDemoNotice(res.message || 'Demo shipment reset and seeded.');
      invalidateDashboard();
    },
  });

  const submitCorrectedMutation = useMutation({
    mutationFn: demoApi.submitCorrectedEvidence,
    onSuccess: (res) => {
      setDemoNotice(res.message || 'Corrected 450-unit invoice uploaded.');
      invalidateDashboard();
    },
  });

  const summary = summaryQuery.data;
  const analytics = analyticsQuery.data;
  const enterprise = enterpriseQuery.data;
  const demoStatus = demoStatusQuery.data;

  const kpis = [
    {
      label: 'Total Shipments',
      value: summary?.total_shipments ?? '—',
      icon: Package,
      accent: 'bg-slate-100 text-slate-700',
    },
    {
      label: 'Active Shipments',
      value: summary?.active_shipments ?? '—',
      icon: Truck,
      accent: 'bg-indigo-50 text-indigo-700',
    },
    {
      label: 'Delayed / Hold',
      value: summary?.delayed_shipments ?? '—',
      icon: Clock,
      accent: 'bg-amber-50 text-amber-700',
    },
    {
      label: 'Delivered',
      value: summary?.delivered_shipments ?? '—',
      icon: CheckCircle2,
      accent: 'bg-emerald-50 text-emerald-700',
    },
    {
      label: 'Open Exceptions',
      value: summary?.open_exceptions ?? '—',
      icon: AlertTriangle,
      accent: 'bg-orange-50 text-orange-700',
    },
    {
      label: 'Critical Exceptions',
      value: summary?.critical_exceptions ?? '—',
      icon: AlertOctagon,
      accent: 'bg-rose-50 text-rose-700',
    },
    {
      label: 'Pending Approvals',
      value: summary?.pending_approvals ?? '—',
      icon: ShieldAlert,
      accent: 'bg-violet-50 text-violet-700',
    },
    {
      label: 'Resolved Exceptions',
      value: summary?.resolved_exceptions_recent ?? '—',
      icon: CheckCircle2,
      accent: 'bg-teal-50 text-teal-700',
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Operations Dashboard</h1>
          <p className="mt-1 text-sm text-slate-500">
            Real-time shipment KPIs and organization audit activity.
          </p>
        </div>
        <Link
          to="/shipments"
          className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
        >
          Manage Shipments
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>

      {summaryQuery.isError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          Failed to load dashboard summary. Please refresh or verify backend connectivity.
        </div>
      ) : null}

      <Card className="border-indigo-200 bg-indigo-50/40">
        <CardContent className="flex flex-wrap items-center justify-between gap-4 py-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-semibold text-slate-900">
                Dubai Logistics Demo ({demoStatus?.shipment_reference ?? 'CF-DXB-2026-001'})
              </span>
              <Badge tone={demoStatus?.is_deterministic_mode ? 'neutral' : 'info'}>
                {demoStatus?.is_deterministic_mode
                  ? 'Offline Deterministic Mode'
                  : `AI Provider: ${demoStatus?.ai_provider ?? 'local'}`}
              </Badge>
            </div>
            <p className="text-xs text-slate-600">
              Shanghai &rarr; Jebel Ali Port, Dubai • Industrial precision valves (500 vs 450 units + ETA 28 Nov &rarr; 30 Nov)
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {canRunDemo ? (
              <>
                <Button
                  size="sm"
                  variant="primary"
                  disabled={resetDemoMutation.isPending}
                  onClick={() => {
                    if (
                      window.confirm(
                        'Reset and seed the isolated CF-DXB-2026-001 demo shipment? Other shipments will not be affected.'
                      )
                    ) {
                      setDemoNotice(null);
                      resetDemoMutation.mutate();
                    }
                  }}
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  {resetDemoMutation.isPending ? 'Resetting Demo...' : 'Reset / Seed Dubai Demo'}
                </Button>
                {demoStatus?.exists ? (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={submitCorrectedMutation.isPending}
                    onClick={() => {
                      setDemoNotice(null);
                      submitCorrectedMutation.mutate();
                    }}
                  >
                    <Play className="h-3.5 w-3.5" />
                    {submitCorrectedMutation.isPending ? 'Uploading...' : 'Submit Corrected 450-Unit Invoice'}
                  </Button>
                ) : null}
              </>
            ) : null}
            {demoStatus?.latest_exception_id ? (
              <Link
                to={`/exceptions/${demoStatus.latest_exception_id}`}
                className="inline-flex items-center gap-1 rounded-lg bg-white px-3 py-1.5 text-xs font-medium text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-50"
              >
                Open Demo Exception
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            ) : null}
          </div>
          {demoNotice ? (
            <p className="w-full text-xs font-medium text-emerald-700">{demoNotice}</p>
          ) : null}
          {resetDemoMutation.isError || submitCorrectedMutation.isError ? (
            <p className="w-full text-xs text-rose-600">
              {(resetDemoMutation.error ?? submitCorrectedMutation.error) instanceof Error
                ? (resetDemoMutation.error ?? submitCorrectedMutation.error)?.message
                : 'Demo action failed.'}
            </p>
          ) : null}
        </CardContent>
      </Card>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <Card key={kpi.label}>
              <CardContent className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-medium text-slate-500">{kpi.label}</p>
                  <p className="mt-1.5 text-2xl font-semibold text-slate-900">{kpi.value}</p>
                </div>
                <div className={`rounded-lg p-2 ${kpi.accent}`}>
                  <Icon className="h-4 w-4" />
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        <Card className="min-w-0 lg:col-span-3">
          <CardHeader className="flex flex-row items-center justify-between gap-2">
            <CardTitle>Recent Shipments</CardTitle>
            <Link to="/shipments" className="shrink-0 text-xs font-medium text-indigo-600 hover:text-indigo-700">
              View all
            </Link>
          </CardHeader>
          <CardContent className="p-0">
            {shipmentsQuery.isLoading ? (
              <p className="p-5 text-sm text-slate-500">Loading shipments...</p>
            ) : shipmentsQuery.isError ? (
              <p className="p-5 text-sm text-rose-700">Failed to load recent shipments.</p>
            ) : !shipmentsQuery.data?.items.length ? (
              <p className="p-5 text-sm text-slate-500">
                No shipments recorded yet. Create your first shipment from the Shipments console.
              </p>
            ) : (
              <div className="divide-y divide-slate-100">
                {shipmentsQuery.data.items.map((ship) => (
                  <Link
                    key={ship.id}
                    to={`/shipments/${ship.id}`}
                    className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-5 py-3.5 transition-colors hover:bg-slate-50 sm:flex-nowrap"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="truncate text-sm font-semibold text-slate-900">
                          {ship.shipment_reference}
                        </span>
                        <Badge tone="neutral" className="uppercase">
                          {ship.transport_mode}
                        </Badge>
                      </div>
                      <p className="mt-0.5 truncate text-xs text-slate-500">
                        {ship.origin} &rarr; {ship.destination}
                      </p>
                    </div>
                    <div className="flex shrink-0 flex-col items-start gap-1 sm:items-end">
                      <ShipmentStatusBadge status={ship.status} />
                      <span className="text-[11px] text-slate-400">
                        ETA {formatDateTime(ship.expected_arrival)}
                      </span>
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="min-w-0 lg:col-span-2">
          <CardHeader className="flex flex-row items-center gap-2">
            <Activity className="h-4 w-4 shrink-0 text-slate-500" />
            <CardTitle>Operational Activity Feed</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            {activityQuery.isLoading ? (
              <p className="p-5 text-sm text-slate-500">Loading activity...</p>
            ) : activityQuery.isError ? (
              <p className="p-5 text-sm text-rose-700">Failed to load activity feed.</p>
            ) : !activityQuery.data?.length ? (
              <p className="p-5 text-sm text-slate-500">No audit activity recorded yet.</p>
            ) : (
              <div className="max-h-96 divide-y divide-slate-100 overflow-y-auto">
                {activityQuery.data.map((item) => (
                  <div key={item.id} className="min-w-0 px-5 py-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="min-w-0 truncate text-xs font-semibold text-slate-800">{item.event_type}</span>
                      <Badge tone="neutral" className="shrink-0">{item.actor_type}</Badge>
                    </div>
                    <p className="mt-0.5 truncate text-xs text-slate-500">
                      {item.entity_type}: {String(item.event_payload?.shipment_reference ?? item.entity_id.slice(0, 8))}
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-400">
                      {formatDateTime(item.created_at)}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Operational Analytics</CardTitle>
        </CardHeader>
        <CardContent>
          {analyticsQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading operational analytics...</p>
          ) : analyticsQuery.isError ? (
            <p className="text-sm text-rose-700">Failed to load operational analytics.</p>
          ) : !analytics ? (
            <p className="text-sm text-slate-500">Analytics unavailable.</p>
          ) : (
            <div className="grid gap-6 md:grid-cols-3">
              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Exceptions by Severity
                </p>
                {(['critical', 'high', 'medium', 'low'] as const).map((sev) => {
                  const count = analytics.exceptions_by_severity[sev] ?? 0;
                  const total = Math.max(
                    1,
                    Object.values(analytics.exceptions_by_severity).reduce((a, b) => a + b, 0)
                  );
                  const pct = Math.round((count / total) * 100);
                  return (
                    <div key={sev} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="capitalize text-slate-700">{sev}</span>
                        <span className="font-medium text-slate-900">{count}</span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-indigo-600"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Agent & Action Performance
                </p>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-lg border border-slate-200 p-3">
                    <p className="text-slate-500">Agent Runs</p>
                    <p className="mt-1 text-lg font-semibold text-slate-900">
                      {analytics.agent_runs_succeeded}/{analytics.agent_runs_total}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      Avg {analytics.avg_agent_latency_ms} ms
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3">
                    <p className="text-slate-500">Action Completion</p>
                    <p className="mt-1 text-lg font-semibold text-slate-900">
                      {analytics.corrective_action_completion_rate}%
                    </p>
                    <p className="text-[11px] text-slate-400">
                      {analytics.corrective_actions_completed}/{analytics.corrective_actions_total} done
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3">
                    <p className="text-slate-500">Approvals</p>
                    <p className="mt-1 text-lg font-semibold text-slate-900">
                      {analytics.approvals_approved}/{analytics.approvals_total}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      {analytics.approvals_pending} pending
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3">
                    <p className="text-slate-500">Avg Resolution</p>
                    <p className="mt-1 text-lg font-semibold text-slate-900">
                      {analytics.avg_resolution_hours !== null
                        ? `${analytics.avg_resolution_hours}h`
                        : '—'}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      Success {analytics.resolution_success_rate ?? 0}% • Failed verifications:{' '}
                      {analytics.failed_verification_attempts ?? 0}
                    </p>
                  </div>
                </div>
                <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-[11px] text-slate-600">
                  <p className="font-semibold text-slate-800">
                    Doc Discrepancy Rate: {analytics.document_discrepancy_rate ?? 0}% • Human Intervention:{' '}
                    {analytics.human_intervention_rate ?? 0}%
                  </p>
                  {analytics.financial_impact ? (
                    <p className="mt-1 text-slate-500">
                      Financial Impact:{' '}
                      {analytics.financial_impact.has_measured_values
                        ? `Measured $${analytics.financial_impact.measured_invoice_exposure_usd}`
                        : analytics.financial_impact.basis_note}
                    </p>
                  ) : null}
                </div>
              </div>

              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Top Exception Categories
                </p>
                {analytics.exceptions_by_category.length === 0 ? (
                  <p className="text-xs text-slate-500">No exceptions recorded yet.</p>
                ) : (
                  <div className="space-y-2">
                    {analytics.exceptions_by_category.slice(0, 5).map((cat) => (
                      <div
                        key={cat.category}
                        className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-xs"
                      >
                        <span className="truncate font-medium text-slate-700">
                          {cat.category.replace(/_/g, ' ')}
                        </span>
                        <Badge tone="neutral">{cat.count}</Badge>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {enterpriseQuery.isError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          Failed to load enterprise SLA &amp; policy health.
        </div>
      ) : enterprise ? (
        <Card>
          <CardHeader>
            <CardTitle>Enterprise SLA &amp; Policy Health</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 text-xs sm:grid-cols-4">
            <div className="rounded-lg border border-slate-200 p-3">
              <p className="text-slate-500">SLA Compliance</p>
              <p className="mt-1 text-lg font-semibold text-slate-900">
                {enterprise.sla_compliance_rate}%
              </p>
              <p className="text-[11px] text-slate-400">
                Target ≤ {enterprise.sla_target_hours}h
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <p className="text-slate-500">Open SLA Breaches</p>
              <p className="mt-1 text-lg font-semibold text-slate-900">
                {enterprise.open_sla_breaches}
              </p>
              <p className="text-[11px] text-slate-400">Exceeding {enterprise.sla_target_hours}h</p>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <p className="text-slate-500">Organization Users</p>
              <p className="mt-1 text-lg font-semibold text-slate-900">
                {enterprise.active_users}/{enterprise.total_users}
              </p>
              <p className="text-[11px] text-slate-400">Active seats</p>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <p className="text-slate-500">Transport Modes</p>
              <p className="mt-1 text-sm font-semibold text-slate-900">
                {Object.entries(enterprise.shipments_by_mode)
                  .map(([m, c]) => `${m}: ${c}`)
                  .join(' • ') || '—'}
              </p>
            </div>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
