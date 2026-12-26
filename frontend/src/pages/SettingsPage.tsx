import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { KeyRound, Plus, Sliders, Users, Webhook } from 'lucide-react';
import { FormEvent, useEffect, useState } from 'react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { formatDateTime } from '@/components/ui/status-badge';
import { useAuth } from '@/context/AuthContext';
import { authApi, enterpriseApi, integrationsApi } from '@/lib/api';

export function SettingsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canManageIntegrations = user?.role === 'admin' || user?.role === 'ops_manager';
  const isAdmin = user?.role === 'admin';

  const [epName, setEpName] = useState('');
  const [epType, setEpType] = useState('webhook');
  const [epProvider, setEpProvider] = useState('');
  const [createdSecret, setCreatedSecret] = useState<string | null>(null);

  const [delayDays, setDelayDays] = useState(14);
  const [qtyTol, setQtyTol] = useState(0);
  const [weightTol, setWeightTol] = useState(1);
  const [slaHours, setSlaHours] = useState(48);
  const [autoInvestigate, setAutoInvestigate] = useState(true);

  const [newUserName, setNewUserName] = useState('');
  const [newUserEmail, setNewUserEmail] = useState('');
  const [newUserPassword, setNewUserPassword] = useState('');
  const [newUserRole, setNewUserRole] = useState('coordinator');

  const ssoQuery = useQuery({
    queryKey: ['auth', 'sso-config'],
    queryFn: authApi.ssoConfig,
  });

  const endpointsQuery = useQuery({
    queryKey: ['integrations', 'endpoints'],
    queryFn: integrationsApi.listEndpoints,
    enabled: canManageIntegrations,
  });

  const eventsQuery = useQuery({
    queryKey: ['integrations', 'webhook-events'],
    queryFn: () => integrationsApi.listWebhookEvents(10),
    enabled: canManageIntegrations,
  });

  const policyQuery = useQuery({
    queryKey: ['enterprise', 'policy'],
    queryFn: enterpriseApi.getPolicy,
  });

  const usersQuery = useQuery({
    queryKey: ['enterprise', 'users'],
    queryFn: enterpriseApi.listUsers,
    enabled: canManageIntegrations,
  });

  useEffect(() => {
    if (policyQuery.data) {
      setDelayDays(policyQuery.data.delay_threshold_days);
      setQtyTol(policyQuery.data.quantity_tolerance_pct);
      setWeightTol(policyQuery.data.weight_tolerance_pct);
      setSlaHours(policyQuery.data.sla_target_hours);
      setAutoInvestigate(policyQuery.data.auto_investigate_on_exception);
    }
  }, [policyQuery.data]);

  const [notice, setNotice] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  const savePolicyMutation = useMutation({
    mutationFn: () =>
      enterpriseApi.updatePolicy({
        delay_threshold_days: delayDays,
        quantity_tolerance_pct: qtyTol,
        weight_tolerance_pct: weightTol,
        sla_target_hours: slaHours,
        auto_investigate_on_exception: autoInvestigate,
      }),
    onSuccess: () => {
      setFormError(null);
      setNotice('Automation policy saved.');
      void queryClient.invalidateQueries({ queryKey: ['enterprise', 'policy'] });
      void queryClient.invalidateQueries({ queryKey: ['enterprise', 'analytics'] });
    },
  });

  const createUserMutation = useMutation({
    mutationFn: () =>
      enterpriseApi.createUser({
        name: newUserName.trim(),
        email: newUserEmail.trim(),
        password: newUserPassword,
        role: newUserRole,
      }),
    onSuccess: () => {
      setFormError(null);
      setNotice('Organization user created.');
      setNewUserName('');
      setNewUserEmail('');
      setNewUserPassword('');
      void queryClient.invalidateQueries({ queryKey: ['enterprise', 'users'] });
      void queryClient.invalidateQueries({ queryKey: ['enterprise', 'analytics'] });
    },
  });

  const toggleUserMutation = useMutation({
    mutationFn: ({ id, active }: { id: string; active: boolean }) =>
      enterpriseApi.updateUser(id, { is_active: active }),
    onSuccess: (_, vars) => {
      setFormError(null);
      setNotice(vars.active ? 'User activated.' : 'User deactivated.');
      void queryClient.invalidateQueries({ queryKey: ['enterprise', 'users'] });
      void queryClient.invalidateQueries({ queryKey: ['enterprise', 'analytics'] });
    },
  });

  const createEndpointMutation = useMutation({
    mutationFn: () =>
      integrationsApi.createEndpoint({
        name: epName.trim(),
        provider_type: epType,
        provider_name: epProvider.trim(),
      }),
    onSuccess: (created) => {
      setFormError(null);
      setNotice('Integration endpoint created. Copy the signing secret below.');
      setCreatedSecret(created.signing_secret);
      setEpName('');
      setEpProvider('');
      void queryClient.invalidateQueries({ queryKey: ['integrations', 'endpoints'] });
    },
  });

  const toggleMutation = useMutation({
    mutationFn: ({ id, active }: { id: string; active: boolean }) =>
      integrationsApi.toggleEndpoint(id, active),
    onSuccess: (_, vars) => {
      setFormError(null);
      setNotice(vars.active ? 'Integration endpoint enabled.' : 'Integration endpoint disabled.');
      void queryClient.invalidateQueries({ queryKey: ['integrations', 'endpoints'] });
    },
  });

  function handleCreateEndpoint(e: FormEvent) {
    e.preventDefault();
    setNotice(null);
    if (!epName.trim() || !epProvider.trim()) {
      setFormError('Endpoint name and provider name are required.');
      return;
    }
    setFormError(null);
    createEndpointMutation.mutate();
  }

  function handleCreateUser(e: FormEvent) {
    e.preventDefault();
    setNotice(null);
    if (!newUserName.trim() || !newUserEmail.trim()) {
      setFormError('Full name and email address are required.');
      return;
    }
    if (newUserPassword.length < 8) {
      setFormError('Temporary password must be at least 8 characters.');
      return;
    }
    setFormError(null);
    createUserMutation.mutate();
  }

  const mutationError =
    savePolicyMutation.error ??
    createUserMutation.error ??
    toggleUserMutation.error ??
    createEndpointMutation.error ??
    toggleMutation.error;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Account &amp; Workspace Settings</h1>
        <p className="mt-1 text-sm text-slate-500">
          Authenticated session profile, enterprise SSO status, and carrier/webhook integrations.
        </p>
      </div>

      {notice && !formError && !mutationError ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-700">
          {notice}
        </div>
      ) : null}

      {formError || mutationError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700">
          {formError ??
            (mutationError instanceof Error
              ? mutationError.message
              : 'Settings update failed.')}
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Authenticated User Profile</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 text-sm sm:grid-cols-2">
          <div>
            <p className="text-xs font-medium text-slate-500">Full Name</p>
            <p className="mt-1 font-medium text-slate-900">{user?.name}</p>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">Email</p>
            <p className="mt-1 font-medium text-slate-900">{user?.email}</p>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">RBAC Role</p>
            <div className="mt-1">
              <Badge tone="info">{user?.role}</Badge>
            </div>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">Organization</p>
            <p className="mt-1 font-medium text-slate-900">
              {user?.organization?.name} ({user?.organization?.organization_type})
            </p>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center gap-2">
          <KeyRound className="h-4 w-4 text-slate-500" />
          <CardTitle>Enterprise Identity (OIDC / SSO)</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center justify-between gap-4 text-sm">
          <div>
            <p className="font-medium text-slate-900">
              {ssoQuery.data?.provider_name ?? 'Enterprise SSO'}
            </p>
            <p className="text-xs text-slate-500">
              Configure <code>OIDC_ENABLED=true</code> and IdP endpoints in environment variables to enable SSO login.
            </p>
          </div>
          <Badge tone={ssoQuery.data?.enabled ? 'success' : 'neutral'}>
            {ssoQuery.data?.enabled ? 'OIDC Enabled' : 'Local Password Auth'}
          </Badge>
        </CardContent>
      </Card>

      {canManageIntegrations ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader className="flex flex-row items-center gap-2">
              <Webhook className="h-4 w-4 text-slate-500" />
              <CardTitle>Carrier, TMS, ERP &amp; Webhook Endpoints</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <form onSubmit={handleCreateEndpoint} className="grid gap-2 sm:grid-cols-3">
                <Input
                  placeholder="Endpoint name"
                  value={epName}
                  onChange={(e) => setEpName(e.target.value)}
                />
                <Input
                  placeholder="Provider (e.g. maersk)"
                  value={epProvider}
                  onChange={(e) => setEpProvider(e.target.value)}
                />
                <div className="flex gap-2">
                  <select
                    value={epType}
                    onChange={(e) => setEpType(e.target.value)}
                    className="h-9 rounded-lg border border-slate-300 bg-white px-2 text-xs text-slate-700"
                  >
                    <option value="webhook">Webhook</option>
                    <option value="carrier">Carrier</option>
                    <option value="tms">TMS</option>
                    <option value="erp">ERP</option>
                  </select>
                  <Button type="submit" size="sm" disabled={createEndpointMutation.isPending}>
                    <Plus className="h-3.5 w-3.5" />
                    Add
                  </Button>
                </div>
              </form>

              {createdSecret ? (
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-semibold">Copy Signing Secret (shown once):</p>
                    <div className="flex gap-1.5">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          if (navigator.clipboard) {
                            void navigator.clipboard.writeText(createdSecret);
                            setNotice('Signing secret copied to clipboard.');
                          }
                        }}
                      >
                        Copy
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        onClick={() => setCreatedSecret(null)}
                      >
                        Dismiss
                      </Button>
                    </div>
                  </div>
                  <code className="mt-1 block break-all font-mono">{createdSecret}</code>
                </div>
              ) : null}

              <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                {endpointsQuery.isLoading ? (
                  <p className="p-4 text-xs text-slate-500">Loading endpoints...</p>
                ) : endpointsQuery.isError ? (
                  <p className="p-4 text-xs text-rose-700">Failed to load integration endpoints.</p>
                ) : !endpointsQuery.data?.length ? (
                  <p className="p-4 text-xs text-slate-500">No integration endpoints configured yet.</p>
                ) : (
                  endpointsQuery.data.map((ep) => (
                    <div key={ep.id} className="flex items-center justify-between gap-3 p-3 text-xs">
                      <div className="min-w-0">
                        <p className="font-semibold text-slate-900">
                          {ep.name}{' '}
                          <span className="font-normal text-slate-500">({ep.provider_type}/{ep.provider_name})</span>
                        </p>
                        <p className="text-[11px] text-slate-400">
                          Secret: {ep.secret_preview} • ID: {ep.id.slice(0, 8)}
                        </p>
                      </div>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={toggleMutation.isPending && toggleMutation.variables?.id === ep.id}
                        onClick={() => {
                          if (
                            !ep.is_active ||
                            window.confirm(`Disable integration endpoint "${ep.name}"? Inbound webhooks will be rejected.`)
                          ) {
                            toggleMutation.mutate({ id: ep.id, active: !ep.is_active });
                          }
                        }}
                      >
                        {ep.is_active ? 'Disable' : 'Enable'}
                      </Button>
                    </div>
                  ))
                )}
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Recent Inbound Webhook Events</CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              {eventsQuery.isLoading ? (
                <p className="p-5 text-xs text-slate-500">Loading webhook events...</p>
              ) : eventsQuery.isError ? (
                <p className="p-5 text-xs text-rose-700">Failed to load webhook events.</p>
              ) : !eventsQuery.data?.length ? (
                <p className="p-5 text-xs text-slate-500">No inbound webhook events received yet.</p>
              ) : (
                <div className="max-h-80 divide-y divide-slate-100 overflow-y-auto">
                  {eventsQuery.data.map((ev) => (
                    <div key={ev.id} className="px-5 py-3 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-800">
                          {ev.provider} • {ev.event_type}
                        </span>
                        <Badge tone={ev.status === 'processed' ? 'success' : 'danger'}>
                          {ev.status}
                        </Badge>
                      </div>
                      <p className="mt-0.5 text-slate-500">
                        Ref: {ev.shipment_reference ?? '—'} • Event ID: {ev.external_event_id}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-400">
                        {formatDateTime(ev.created_at)}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row items-center gap-2">
            <Sliders className="h-4 w-4 text-slate-500" />
            <CardTitle>Automation Policy &amp; Validation Thresholds</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Date Variance Threshold (days)</span>
                <Input
                  type="number"
                  min={1}
                  max={90}
                  disabled={!isAdmin}
                  value={delayDays}
                  onChange={(e) => setDelayDays(Number(e.target.value))}
                />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Quantity Tolerance (%)</span>
                <Input
                  type="number"
                  step="0.5"
                  min={0}
                  max={50}
                  disabled={!isAdmin}
                  value={qtyTol}
                  onChange={(e) => setQtyTol(Number(e.target.value))}
                />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Weight Tolerance (%)</span>
                <Input
                  type="number"
                  step="0.5"
                  min={0}
                  max={50}
                  disabled={!isAdmin}
                  value={weightTol}
                  onChange={(e) => setWeightTol(Number(e.target.value))}
                />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Resolution SLA Target (hours)</span>
                <Input
                  type="number"
                  min={1}
                  max={720}
                  disabled={!isAdmin}
                  value={slaHours}
                  onChange={(e) => setSlaHours(Number(e.target.value))}
                />
              </label>
            </div>
            <label className="flex items-center gap-2 text-slate-700">
              <input
                type="checkbox"
                disabled={!isAdmin}
                checked={autoInvestigate}
                onChange={(e) => setAutoInvestigate(e.target.checked)}
              />
              <span>Auto-investigate newly detected exceptions</span>
            </label>
            <p className="text-[11px] text-slate-400">
              Human approval gates remain enforced for all resolution plans and external communications.
            </p>
            {isAdmin ? (
              <Button
                size="sm"
                onClick={() => savePolicyMutation.mutate()}
                disabled={savePolicyMutation.isPending}
              >
                {savePolicyMutation.isPending ? 'Saving...' : 'Save Policy'}
              </Button>
            ) : null}
          </CardContent>
        </Card>

        {canManageIntegrations ? (
          <Card>
            <CardHeader className="flex flex-row items-center gap-2">
              <Users className="h-4 w-4 text-slate-500" />
              <CardTitle>Organization Users</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              {isAdmin ? (
                <form onSubmit={handleCreateUser} className="grid gap-2 sm:grid-cols-2">
                  <Input
                    placeholder="Full name"
                    value={newUserName}
                    onChange={(e) => setNewUserName(e.target.value)}
                  />
                  <Input
                    type="email"
                    placeholder="Email address"
                    value={newUserEmail}
                    onChange={(e) => setNewUserEmail(e.target.value)}
                  />
                  <Input
                    type="password"
                    placeholder="Temp password (8+ chars)"
                    value={newUserPassword}
                    onChange={(e) => setNewUserPassword(e.target.value)}
                  />
                  <div className="flex gap-2">
                    <select
                      aria-label="New user role"
                      value={newUserRole}
                      onChange={(e) => setNewUserRole(e.target.value)}
                      className="h-9 flex-1 rounded-lg border border-slate-300 bg-white px-2 text-xs text-slate-700"
                    >
                      <option value="coordinator">Coordinator</option>
                      <option value="ops_manager">Ops Manager</option>
                      <option value="customer">Importer/Exporter</option>
                      <option value="admin">Admin</option>
                    </select>
                    <Button type="submit" size="sm" disabled={createUserMutation.isPending}>
                      Add
                    </Button>
                  </div>
                </form>
              ) : null}

              <div className="max-h-64 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
                {usersQuery.isLoading ? (
                  <p className="p-3 text-slate-500">Loading users...</p>
                ) : usersQuery.isError ? (
                  <p className="p-3 text-rose-700">Failed to load organization users.</p>
                ) : !usersQuery.data?.length ? (
                  <p className="p-3 text-slate-500">No users found.</p>
                ) : (
                  usersQuery.data.map((u) => (
                    <div key={u.id} className="flex items-center justify-between gap-2 p-3">
                      <div className="min-w-0">
                        <p className="truncate font-semibold text-slate-900">{u.name}</p>
                        <p className="truncate text-[11px] text-slate-500">
                          {u.email} • {u.role}
                        </p>
                      </div>
                      {isAdmin && u.id !== user?.id ? (
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={toggleUserMutation.isPending && toggleUserMutation.variables?.id === u.id}
                          onClick={() => {
                            if (
                              !u.is_active ||
                              window.confirm(`Deactivate user "${u.name}" (${u.email})? They will no longer be able to sign in.`)
                            ) {
                              toggleUserMutation.mutate({ id: u.id, active: !u.is_active });
                            }
                          }}
                        >
                          {u.is_active ? 'Deactivate' : 'Activate'}
                        </Button>
                      ) : (
                        <Badge tone={u.is_active ? 'success' : 'neutral'}>
                          {u.is_active ? 'Active' : 'Inactive'}
                        </Badge>
                      )}
                    </div>
                  ))
                )}
              </div>
            </CardContent>
          </Card>
        ) : null}
      </div>
    </div>
  );
}
