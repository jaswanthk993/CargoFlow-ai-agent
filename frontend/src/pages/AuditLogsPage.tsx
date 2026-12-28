import { useQuery } from '@tanstack/react-query';
import { History } from 'lucide-react';
import { useState } from 'react';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent } from '@/components/ui/card';
import { formatDateTime } from '@/components/ui/status-badge';
import { resolutionsApi } from '@/lib/api';

export function AuditLogsPage() {
  const [entityType, setEntityType] = useState('');
  const [actorType, setActorType] = useState('');

  const auditQuery = useQuery({
    queryKey: ['audit-events', { entityType, actorType }],
    queryFn: () =>
      resolutionsApi.listAuditEvents({
        entity_type: entityType || undefined,
        actor_type: actorType || undefined,
        limit: 150,
      }),
  });

  const filtered = auditQuery.data ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Audit Logs</h1>
          <p className="mt-1 text-sm text-slate-500">
            Traceable immutable history of user actions, agent executions, approvals, and verifications.
          </p>
        </div>
        <div className="flex gap-2">
          <select
            aria-label="Filter by actor type"
            className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm"
            value={actorType}
            onChange={(e) => setActorType(e.target.value)}
          >
            <option value="">All Actors</option>
            <option value="user">User</option>
            <option value="agent">AI Agent</option>
            <option value="system">System</option>
            <option value="integration">Integration</option>
          </select>
          <select
            aria-label="Filter by entity type"
            className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm"
            value={entityType}
            onChange={(e) => setEntityType(e.target.value)}
          >
            <option value="">All Entities</option>
            <option value="shipment">Shipment</option>
            <option value="document">Document</option>
            <option value="extracted_field">Extracted Field</option>
            <option value="exception">Exception</option>
            <option value="agent_run">Agent Run</option>
            <option value="resolution_plan">Resolution Plan</option>
            <option value="approval">Approval</option>
            <option value="corrective_action">Corrective Action</option>
            <option value="communication_draft">Communication Draft</option>
            <option value="background_job">Background Job</option>
            <option value="webhook_event">Webhook Event</option>
            <option value="integration_endpoint">Integration Endpoint</option>
            <option value="automation_policy">Automation Policy</option>
            <option value="user">User</option>
            <option value="organization">Organization</option>
          </select>
        </div>
      </div>

      <Card>
        <CardContent className="p-0">
          {auditQuery.isLoading ? (
            <p className="p-6 text-sm text-slate-500">Loading audit events...</p>
          ) : auditQuery.isError ? (
            <p className="p-6 text-sm text-rose-600">
              {auditQuery.error instanceof Error
                ? auditQuery.error.message
                : 'Failed to load audit events.'}
            </p>
          ) : !filtered.length ? (
            <p className="p-8 text-center text-sm text-slate-500">No audit events matched.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {filtered.map((ev) => (
                <div key={ev.id} className="space-y-1.5 px-5 py-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <History className="h-3.5 w-3.5 text-slate-400" />
                      <span className="text-sm font-semibold text-slate-900">{ev.event_type}</span>
                      <Badge tone={ev.actor_type === 'agent' ? 'info' : 'neutral'}>
                        {ev.actor_type}: {ev.actor_id}
                      </Badge>
                      <Badge tone="neutral">{ev.entity_type}</Badge>
                    </div>
                    <span className="text-[11px] text-slate-400">
                      {formatDateTime(ev.created_at)}
                    </span>
                  </div>
                  <pre className="overflow-x-auto rounded-md bg-slate-50 p-2 text-[11px] text-slate-600">
                    {JSON.stringify(ev.event_payload, null, 2)}
                  </pre>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
