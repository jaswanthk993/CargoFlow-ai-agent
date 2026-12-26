import { useQuery } from '@tanstack/react-query';
import { AlertTriangle } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { formatDateTime } from '@/components/ui/status-badge';
import { exceptionsApi } from '@/lib/api';

const SEVERITY_TONE: Record<string, 'danger' | 'warning' | 'info' | 'neutral'> = {
  critical: 'danger',
  high: 'warning',
  medium: 'info',
  low: 'neutral',
};

const STATUS_TONE: Record<string, 'danger' | 'warning' | 'info' | 'success' | 'neutral'> = {
  open: 'danger',
  investigating: 'info',
  plan_pending: 'warning',
  in_progress: 'info',
  verification_pending: 'warning',
  resolved: 'success',
  dismissed: 'neutral',
};

export function ExceptionsPage() {
  const [statusFilter, setStatusFilter] = useState('');
  const [severityFilter, setSeverityFilter] = useState('');
  const [page, setPage] = useState(1);

  const exceptionsQuery = useQuery({
    queryKey: ['exceptions', { statusFilter, severityFilter, page }],
    queryFn: () =>
      exceptionsApi.list({
        status: statusFilter || undefined,
        severity: severityFilter || undefined,
        page,
      }),
  });

  const total = exceptionsQuery.data?.total ?? 0;
  const pageSize = exceptionsQuery.data?.page_size ?? 20;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Exception Management</h1>
          <p className="mt-1 text-sm text-slate-500">
            Detected shipment discrepancies, delays, and customs issues awaiting investigation or verification.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by severity"
            className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-700"
            value={severityFilter}
            onChange={(e) => {
              setSeverityFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
          <select
            aria-label="Filter by status"
            className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-700"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Statuses</option>
            <option value="open">Open</option>
            <option value="investigating">Investigating</option>
            <option value="plan_pending">Plan Pending</option>
            <option value="in_progress">In Progress</option>
            <option value="verification_pending">Verification Pending</option>
            <option value="resolved">Resolved</option>
            <option value="dismissed">Dismissed</option>
          </select>
        </div>
      </div>

      <Card>
        <CardContent className="p-0">
          {exceptionsQuery.isLoading ? (
            <p className="p-6 text-sm text-slate-500">Loading exceptions...</p>
          ) : exceptionsQuery.isError ? (
            <div className="p-6 text-sm text-rose-700">
              {exceptionsQuery.error instanceof Error
                ? exceptionsQuery.error.message
                : 'Failed to load exceptions.'}
            </div>
          ) : !exceptionsQuery.data?.items.length ? (
            <div className="p-8 text-center text-sm text-slate-500">
              No exceptions found. Run Cross-Document Validation or Monitoring on a shipment to detect discrepancies.
            </div>
          ) : (
            <>
              <div className="divide-y divide-slate-100">
                {exceptionsQuery.data.items.map((exc) => (
                  <div
                    key={exc.id}
                    className="flex flex-wrap items-center justify-between gap-4 px-5 py-4 hover:bg-slate-50"
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <AlertTriangle className="h-4 w-4 text-amber-600" />
                        <Link
                          to={`/exceptions/${exc.id}`}
                          className="text-sm font-semibold text-slate-900 hover:text-indigo-600"
                        >
                          {exc.title}
                        </Link>
                        <Badge tone={SEVERITY_TONE[exc.severity] ?? 'neutral'}>{exc.severity}</Badge>
                        <Badge tone={STATUS_TONE[exc.status] ?? 'neutral'}>
                          {exc.status.replace(/_/g, ' ')}
                        </Badge>
                      </div>
                      <p className="text-xs text-slate-600">{exc.description}</p>
                      <p className="text-[11px] text-slate-400">
                        Category: {exc.exception_type.replace(/_/g, ' ')} • Evidence items:{' '}
                        {exc.supporting_evidence.length} • Detected {formatDateTime(exc.detected_at)}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-3">
                      <Link
                        to={`/shipments/${exc.shipment_id}`}
                        className="text-xs font-medium text-slate-500 hover:text-slate-900"
                      >
                        Shipment
                      </Link>
                      <Link
                        to={`/exceptions/${exc.id}`}
                        className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
                      >
                        Investigate &rarr;
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
              {totalPages > 1 ? (
                <div className="flex items-center justify-between border-t border-slate-200 px-5 py-3 text-xs text-slate-600">
                  <span>
                    Page {page} of {totalPages} ({total} total)
                  </span>
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                    >
                      Previous
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={page >= totalPages}
                      onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    >
                      Next
                    </Button>
                  </div>
                </div>
              ) : null}
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
