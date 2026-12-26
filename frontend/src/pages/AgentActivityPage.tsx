import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bot, GitBranch, RefreshCw, Wrench } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { formatDateTime } from '@/components/ui/status-badge';
import { useAuth } from '@/context/AuthContext';
import { agentsApi, jobsApi } from '@/lib/api';

const RETRY_ROLES = new Set(['admin', 'ops_manager', 'coordinator']);

export function AgentActivityPage() {
  const { user } = useAuth();
  const canRetry = RETRY_ROLES.has(user?.role ?? '');
  const queryClient = useQueryClient();
  const runsQuery = useQuery({
    queryKey: ['agent-runs'],
    queryFn: () => agentsApi.listRuns(),
  });
  const workflowsQuery = useQuery({
    queryKey: ['workflows'],
    queryFn: () => agentsApi.listWorkflows(),
  });
  const jobsQuery = useQuery({
    queryKey: ['background-jobs'],
    queryFn: () => jobsApi.list(),
  });
  const workerHealthQuery = useQuery({
    queryKey: ['worker-health'],
    queryFn: jobsApi.workerHealth,
  });

  const retryMutation = useMutation({
    mutationFn: (jobId: string) => jobsApi.retry(jobId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['background-jobs'] });
      void queryClient.invalidateQueries({ queryKey: ['worker-health'] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">AI Agent Activity</h1>
        <p className="mt-1 text-sm text-slate-500">
          Controlled agent executions, authorized tool calls, evidence references, and stateful workflow transitions.
        </p>
      </div>

      {retryMutation.isError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700">
          {retryMutation.error instanceof Error
            ? retryMutation.error.message
            : 'Failed to retry background job.'}
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center gap-2">
            <Bot className="h-4 w-4 text-indigo-600" />
            <CardTitle>Agent Executions ({runsQuery.data?.total ?? 0})</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            {runsQuery.isLoading ? (
              <p className="p-5 text-sm text-slate-500">Loading agent runs...</p>
            ) : runsQuery.isError ? (
              <p className="p-5 text-sm text-rose-700">Failed to load agent execution runs.</p>
            ) : !runsQuery.data?.items.length ? (
              <p className="p-6 text-sm text-slate-500">
                No agent runs recorded yet. Start a workflow or investigate an exception to observe agent activity.
              </p>
            ) : (
              <div className="divide-y divide-slate-100">
                {runsQuery.data.items.map((run) => (
                  <div key={run.id} className="space-y-2 px-5 py-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-slate-900">
                          {run.agent_name}
                        </span>
                        <Badge
                          tone={
                            run.status === 'completed'
                              ? 'success'
                              : run.status === 'failed'
                                ? 'danger'
                                : 'warning'
                          }
                        >
                          {run.status}
                        </Badge>
                      </div>
                      <span className="text-[11px] text-slate-400">
                        {formatDateTime(run.started_at)}
                      </span>
                    </div>
                    <p className="text-xs text-slate-700">{run.task}</p>
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                      <span className="inline-flex items-center gap-1">
                        <Wrench className="h-3 w-3" />
                        Tools: {run.tool_calls.map((t) => `${t.tool_name} (${t.duration_ms}ms)`).join(', ') || 'none'}
                      </span>
                      <span>•</span>
                      <span>Evidence refs: {run.evidence_ids.length}</span>
                      {run.model_name ? (
                        <>
                          <span>•</span>
                          <Badge tone={run.model_name.includes('gemini') ? 'info' : 'neutral'}>
                            {run.model_name.includes('gemini') ? 'Gemini' : 'Deterministic'}: {run.model_name}
                          </Badge>
                        </>
                      ) : null}
                    </div>
                    <details className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-[11px] text-slate-600">
                      <summary className="cursor-pointer font-medium text-slate-700">
                        Execution I/O &amp; Evidence Trace
                      </summary>
                      <div className="mt-2 grid gap-2 sm:grid-cols-2">
                        <div>
                          <p className="font-semibold text-slate-700">Input Received</p>
                          <pre className="mt-1 max-h-32 overflow-auto rounded bg-white p-2 text-[10px]">
                            {JSON.stringify(run.input_reference, null, 2)}
                          </pre>
                        </div>
                        <div>
                          <p className="font-semibold text-slate-700">Output Produced</p>
                          <pre className="mt-1 max-h-32 overflow-auto rounded bg-white p-2 text-[10px]">
                            {JSON.stringify(run.output_reference ?? {}, null, 2)}
                          </pre>
                        </div>
                      </div>
                      {run.evidence_ids.length > 0 ? (
                        <p className="mt-2 text-[10px] text-slate-500">
                          Evidence IDs: {run.evidence_ids.join(', ')}
                        </p>
                      ) : null}
                    </details>
                    {run.error_message ? (
                      <p className="text-xs text-rose-600">{run.error_message}</p>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center gap-2">
            <GitBranch className="h-4 w-4 text-slate-600" />
            <CardTitle>Persistent Workflows</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            {workflowsQuery.isLoading ? (
              <p className="p-5 text-sm text-slate-500">Loading workflows...</p>
            ) : workflowsQuery.isError ? (
              <p className="p-5 text-xs text-rose-700">Failed to load workflows.</p>
            ) : !workflowsQuery.data?.items.length ? (
              <p className="p-5 text-xs text-slate-500">No workflows initialized yet.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {workflowsQuery.data.items.map((wf) => (
                  <div key={wf.id} className="space-y-1.5 px-5 py-3.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold uppercase text-slate-800">
                        {wf.workflow_type}
                      </span>
                      <Badge
                        tone={
                          wf.current_state === 'RESOLVED'
                            ? 'success'
                            : wf.current_state === 'FAILED'
                              ? 'danger'
                              : 'info'
                        }
                      >
                        {wf.current_state}
                      </Badge>
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-slate-500">
                      <Link
                        to={`/shipments/${wf.shipment_id}`}
                        className="text-indigo-600 hover:text-indigo-700"
                      >
                        Shipment {wf.shipment_id.slice(0, 8)}
                      </Link>
                      <span>{wf.state_history.length} transitions</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-2">
          <CardTitle>Background Worker Queue &amp; Retries</CardTitle>
          {workerHealthQuery.data ? (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <Badge tone={workerHealthQuery.data.worker_alive ? 'success' : 'warning'}>
                Mode: {workerHealthQuery.data.mode}
              </Badge>
              <span className="text-slate-500">
                Queued: {workerHealthQuery.data.queued_count} • Processing:{' '}
                {workerHealthQuery.data.processing_count} • Failed: {workerHealthQuery.data.failed_count}{' '}
                • Dead Letter: {workerHealthQuery.data.dead_letter_count}
              </span>
            </div>
          ) : null}
        </CardHeader>
        <CardContent className="p-0">
          {jobsQuery.isLoading ? (
            <p className="p-5 text-xs text-slate-500">Loading background jobs...</p>
          ) : jobsQuery.isError ? (
            <p className="p-5 text-xs text-rose-700">Failed to load background jobs.</p>
          ) : !jobsQuery.data?.items.length ? (
            <p className="p-5 text-xs text-slate-500">
              No asynchronous background jobs enqueued yet (currently running in synchronous local mode or idle).
            </p>
          ) : (
            <div className="divide-y divide-slate-100">
              {jobsQuery.data.items.map((job) => (
                <div key={job.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 text-xs">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-slate-900">{job.job_type}</span>
                      <Badge
                        tone={
                          job.status === 'completed'
                            ? 'success'
                            : job.status === 'failed' || job.status === 'dead_letter'
                              ? 'danger'
                              : 'warning'
                        }
                      >
                        {job.status.replace(/_/g, ' ')}
                      </Badge>
                      <span className="text-slate-400">
                        Attempts: {job.attempts}/{job.max_retries}
                      </span>
                    </div>
                    {job.error_message ? (
                      <p className="text-rose-600">{job.error_message}</p>
                    ) : null}
                  </div>
                  {canRetry && (job.status === 'failed' || job.status === 'dead_letter') ? (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={retryMutation.isPending && retryMutation.variables === job.id}
                      onClick={() => retryMutation.mutate(job.id)}
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      Retry Job
                    </Button>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
