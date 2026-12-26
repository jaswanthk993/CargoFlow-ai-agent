import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, ShieldAlert, X } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { formatDateTime } from '@/components/ui/status-badge';
import { useAuth } from '@/context/AuthContext';
import { ApiError, resolutionsApi } from '@/lib/api';

const APPROVER_ROLES = new Set(['admin', 'ops_manager']);

export function ApprovalsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canApprove = APPROVER_ROLES.has(user?.role ?? '');

  const [statusFilter, setStatusFilter] = useState('pending');
  const [comments, setComments] = useState<Record<string, string>>({});
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [pendingId, setPendingId] = useState<string | null>(null);

  const approvalsQuery = useQuery({
    queryKey: ['approvals', { statusFilter }],
    queryFn: () => resolutionsApi.listApprovals(statusFilter || undefined),
  });

  const decideMutation = useMutation({
    mutationFn: (vars: { id: string; approve: boolean; comment?: string }) =>
      vars.approve
        ? resolutionsApi.approve(vars.id, vars.comment)
        : resolutionsApi.reject(vars.id, vars.comment),
    onMutate: (vars) => {
      setPendingId(vars.id);
    },
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ['approvals'] });
      void queryClient.invalidateQueries({ queryKey: ['exceptions'] });
      void queryClient.invalidateQueries({ queryKey: ['actions'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      void queryClient.invalidateQueries({ queryKey: ['notifications'] });
      void queryClient.invalidateQueries({ queryKey: ['workflows'] });
      void queryClient.invalidateQueries({ queryKey: ['agent-runs'] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiError ? err.message : 'Approval action failed.');
    },
    onSettled: () => {
      setPendingId(null);
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Approval Center</h1>
          <p className="mt-1 text-sm text-slate-500">
            Human-in-the-loop governance for resolution plans and external communications.
          </p>
        </div>
        <select
          aria-label="Filter approvals"
          className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="pending">Pending</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
          <option value="">All</option>
        </select>
      </div>

      {errorMsg ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {errorMsg}
        </div>
      ) : null}

      <Card>
        <CardContent className="p-0">
          {approvalsQuery.isLoading ? (
            <p className="p-6 text-sm text-slate-500">Loading approvals...</p>
          ) : approvalsQuery.isError ? (
            <div className="p-6 text-sm text-rose-700">
              {approvalsQuery.error instanceof Error
                ? approvalsQuery.error.message
                : 'Failed to load approvals.'}
            </div>
          ) : !approvalsQuery.data?.length ? (
            <div className="p-8 text-center text-sm text-slate-500">
              No {statusFilter || ''} approval requests found.
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {approvalsQuery.data.map((app) => {
                const isRowPending = pendingId === app.id;
                return (
                  <div key={app.id} className="space-y-3 px-5 py-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <ShieldAlert className="h-4 w-4 text-indigo-600" />
                        <span className="text-sm font-semibold text-slate-900">{app.title}</span>
                        <Badge
                          tone={
                            app.status === 'approved'
                              ? 'success'
                              : app.status === 'rejected'
                                ? 'danger'
                                : 'warning'
                          }
                        >
                          {app.status}
                        </Badge>
                      </div>
                      <Link
                        to={`/exceptions/${app.exception_id}`}
                        className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
                      >
                        Inspect Exception &rarr;
                      </Link>
                    </div>
                    <p className="text-xs text-slate-600">{app.summary}</p>
                    <p className="text-[11px] text-slate-400">
                      Type: {app.action_type} • Requested by: {app.requested_by} •{' '}
                      {formatDateTime(app.created_at)}
                    </p>
                    {app.status === 'pending' && canApprove ? (
                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <Input
                          className="h-8 max-w-sm text-xs"
                          placeholder="Approval comments (optional)"
                          value={comments[app.id] ?? ''}
                          onChange={(e) =>
                            setComments((prev) => ({ ...prev, [app.id]: e.target.value }))
                          }
                        />
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={isRowPending}
                          onClick={() =>
                            decideMutation.mutate({
                              id: app.id,
                              approve: true,
                              comment: comments[app.id],
                            })
                          }
                        >
                          <Check className="h-3.5 w-3.5" />
                          Approve
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={isRowPending}
                          onClick={() => {
                            if (window.confirm(`Reject approval request "${app.title}"?`)) {
                              decideMutation.mutate({
                                id: app.id,
                                approve: false,
                                comment: comments[app.id],
                              });
                            }
                          }}
                        >
                          <X className="h-3.5 w-3.5" />
                          Reject
                        </Button>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
