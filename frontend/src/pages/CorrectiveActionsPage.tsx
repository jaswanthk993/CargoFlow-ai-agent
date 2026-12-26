import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, ClipboardCheck } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { formatDateTime } from '@/components/ui/status-badge';
import { useAuth } from '@/context/AuthContext';
import { resolutionsApi } from '@/lib/api';

const MUTATE_ROLES = new Set(['admin', 'ops_manager', 'coordinator']);

export function CorrectiveActionsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canMutate = MUTATE_ROLES.has(user?.role ?? '');

  const actionsQuery = useQuery({
    queryKey: ['actions'],
    queryFn: () => resolutionsApi.listActions(),
  });

  const completeMutation = useMutation({
    mutationFn: (id: string) => resolutionsApi.updateAction(id, { status: 'completed' }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['actions'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      void queryClient.invalidateQueries({ queryKey: ['exceptions'] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Corrective Actions</h1>
        <p className="mt-1 text-sm text-slate-500">
          Operational tasks generated from approved resolution plans.
        </p>
      </div>

      {completeMutation.isError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700">
          {completeMutation.error instanceof Error
            ? completeMutation.error.message
            : 'Failed to complete corrective action.'}
        </div>
      ) : null}

      <Card>
        <CardContent className="p-0">
          {actionsQuery.isLoading ? (
            <p className="p-6 text-sm text-slate-500">Loading actions...</p>
          ) : actionsQuery.isError ? (
            <div className="p-6 text-sm text-rose-600">
              {actionsQuery.error instanceof Error
                ? actionsQuery.error.message
                : 'Failed to load corrective actions.'}
            </div>
          ) : !actionsQuery.data?.length ? (
            <div className="p-8 text-center text-sm text-slate-500">
              No corrective actions created yet. Approve a resolution plan to assign corrective tasks.
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {actionsQuery.data.map((act) => (
                <div
                  key={act.id}
                  className="flex flex-wrap items-center justify-between gap-4 px-5 py-4"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <ClipboardCheck className="h-4 w-4 text-indigo-600" />
                      <span className="text-sm font-semibold text-slate-900">{act.title}</span>
                      <Badge tone={act.status === 'completed' ? 'success' : 'warning'}>
                        {act.status.replace(/_/g, ' ')}
                      </Badge>
                    </div>
                    <p className="text-xs text-slate-600">{act.description}</p>
                    <p className="text-[11px] text-slate-400">
                      Assigned: {act.assigned_agent ?? act.assigned_to} • Due:{' '}
                      {formatDateTime(act.due_date)} • Evidence: {act.completion_evidence.length}
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <Link
                      to={`/exceptions/${act.exception_id}`}
                      className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
                    >
                      Exception &rarr;
                    </Link>
                    {canMutate && act.status !== 'completed' ? (
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={completeMutation.isPending && completeMutation.variables === act.id}
                        onClick={() => completeMutation.mutate(act.id)}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Complete
                      </Button>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
