import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  Bot,
  CheckCircle2,
  ClipboardList,
  Mail,
  ShieldCheck,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { formatDateTime } from '@/components/ui/status-badge';
import { useAuth } from '@/context/AuthContext';
import { agentsApi, ApiError, exceptionsApi, resolutionsApi } from '@/lib/api';
import type { CommunicationDraft } from '@/types/resolution';

const MUTATE_ROLES = new Set(['admin', 'ops_manager', 'coordinator']);
const SEVERITY_TONE: Record<string, 'danger' | 'warning' | 'info' | 'neutral'> = {
  critical: 'danger',
  high: 'warning',
  medium: 'info',
  low: 'neutral',
};
const WORKFLOW_STEPS = [
  'CREATED',
  'DOCUMENT_PROCESSING',
  'VALIDATION',
  'EXCEPTION_CREATED',
  'INVESTIGATION',
  'PLAN_PENDING_APPROVAL',
  'PLAN_APPROVED',
  'ACTION_IN_PROGRESS',
  'VERIFICATION_PENDING',
  'RESOLVED',
] as const;

export function ExceptionDetailPage() {
  const { exceptionId = '' } = useParams();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canMutate = MUTATE_ROLES.has(user?.role ?? '');

  const [commChannel, setCommChannel] = useState('customer_email');
  const [commRecipient, setCommRecipient] = useState('');
  const [editingDraftId, setEditingDraftId] = useState<string | null>(null);
  const [draftSubject, setDraftSubject] = useState('');
  const [draftBody, setDraftBody] = useState('');
  const [evidenceNotes, setEvidenceNotes] = useState<Record<string, string>>({});

  const excQuery = useQuery({
    queryKey: ['exceptions', exceptionId],
    queryFn: () => exceptionsApi.get(exceptionId),
    enabled: Boolean(exceptionId),
  });
  const invQuery = useQuery({
    queryKey: ['exceptions', exceptionId, 'investigations'],
    queryFn: () => resolutionsApi.listInvestigations(exceptionId),
    enabled: Boolean(exceptionId),
  });
  const plansQuery = useQuery({
    queryKey: ['exceptions', exceptionId, 'plans'],
    queryFn: () => resolutionsApi.listPlans(exceptionId),
    enabled: Boolean(exceptionId),
  });
  const commsQuery = useQuery({
    queryKey: ['exceptions', exceptionId, 'communications'],
    queryFn: () => resolutionsApi.listCommunications(exceptionId),
    enabled: Boolean(exceptionId),
  });
  const actionsQuery = useQuery({
    queryKey: ['actions', { exceptionId }],
    queryFn: () => resolutionsApi.listActions({ exception_id: exceptionId }),
    enabled: Boolean(exceptionId),
  });
  const workflowsQuery = useQuery({
    queryKey: ['workflows', excQuery.data?.shipment_id],
    queryFn: () => agentsApi.listWorkflows(excQuery.data!.shipment_id),
    enabled: Boolean(excQuery.data?.shipment_id),
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['exceptions'] });
    void queryClient.invalidateQueries({ queryKey: ['actions'] });
    void queryClient.invalidateQueries({ queryKey: ['approvals'] });
    void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
    void queryClient.invalidateQueries({ queryKey: ['agent-runs'] });
    void queryClient.invalidateQueries({ queryKey: ['workflows'] });
    void queryClient.invalidateQueries({ queryKey: ['notifications'] });
  };

  const investigateMutation = useMutation({
    mutationFn: () => resolutionsApi.investigate(exceptionId),
    onSuccess: invalidateAll,
  });

  const planMutation = useMutation({
    mutationFn: () => resolutionsApi.generatePlan(exceptionId),
    onSuccess: invalidateAll,
  });

  const draftMutation = useMutation({
    mutationFn: () => resolutionsApi.draftCommunication(exceptionId, commChannel, commRecipient),
    onSuccess: () => {
      setCommRecipient('');
      invalidateAll();
    },
  });

  const editDraftMutation = useMutation({
    mutationFn: (vars: { id: string; subject: string; body: string }) =>
      resolutionsApi.editCommunication(vars.id, { subject: vars.subject, body: vars.body }),
    onSuccess: () => {
      setEditingDraftId(null);
      invalidateAll();
    },
  });

  const evidenceMutation = useMutation({
    mutationFn: (vars: { actionId: string; note: string }) =>
      resolutionsApi.attachActionEvidence(vars.actionId, vars.note),
    onSuccess: (_, vars) => {
      setEvidenceNotes((prev) => ({ ...prev, [vars.actionId]: '' }));
      invalidateAll();
    },
  });

  const completeActionMutation = useMutation({
    mutationFn: (actionId: string) =>
      resolutionsApi.updateAction(actionId, { status: 'completed' }),
    onSuccess: invalidateAll,
  });

  const verifyMutation = useMutation({
    mutationFn: () => resolutionsApi.verifyException(exceptionId),
    onSuccess: invalidateAll,
  });

  const executeActionMutation = useMutation({
    mutationFn: (actionId: string) => resolutionsApi.executeAction(actionId),
    onSuccess: invalidateAll,
  });

  const coordinateMutation = useMutation({
    mutationFn: () => resolutionsApi.coordinate(exceptionId),
    onSuccess: invalidateAll,
  });

  useEffect(() => {
    setEditingDraftId(null);
    setDraftSubject('');
    setDraftBody('');
    setEvidenceNotes({});
    investigateMutation.reset();
    planMutation.reset();
    draftMutation.reset();
    editDraftMutation.reset();
    evidenceMutation.reset();
    completeActionMutation.reset();
    executeActionMutation.reset();
    coordinateMutation.reset();
    verifyMutation.reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [exceptionId]);

  if (excQuery.isLoading) {
    return <p className="text-sm text-slate-500">Loading exception...</p>;
  }
  if (excQuery.isError || !excQuery.data) {
    return <p className="text-sm text-rose-700">Exception not found.</p>;
  }

  const exc = excQuery.data;
  const latestInv = invQuery.data?.[0];
  const activeWorkflow =
    workflowsQuery.data?.items.find((wf) => wf.exception_id === exc.id) ??
    workflowsQuery.data?.items[0] ??
    null;
  const mutationError =
    investigateMutation.error ??
    planMutation.error ??
    draftMutation.error ??
    editDraftMutation.error ??
    evidenceMutation.error ??
    completeActionMutation.error ??
    executeActionMutation.error ??
    coordinateMutation.error ??
    verifyMutation.error;

  function startEditDraft(draft: CommunicationDraft) {
    setEditingDraftId(draft.id);
    setDraftSubject(draft.subject);
    setDraftBody(draft.body);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <Link
            to="/exceptions"
            className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-indigo-600"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            All Exceptions
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl font-semibold text-slate-900">{exc.title}</h1>
            <Badge tone={SEVERITY_TONE[exc.severity] ?? 'neutral'}>{exc.severity}</Badge>
            <Badge tone={exc.status === 'resolved' ? 'success' : 'info'}>
              {exc.status.replace(/_/g, ' ')}
            </Badge>
          </div>
        </div>
        {canMutate ? (
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="secondary"
              disabled={investigateMutation.isPending}
              onClick={() => investigateMutation.mutate()}
            >
              <Bot className="h-4 w-4" />
              {investigateMutation.isPending ? 'Investigating...' : 'Run Investigation Agent'}
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={planMutation.isPending}
              onClick={() => planMutation.mutate()}
            >
              <ClipboardList className="h-4 w-4" />
              {planMutation.isPending ? 'Planning...' : 'Generate Resolution Plan'}
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={coordinateMutation.isPending}
              onClick={() => coordinateMutation.mutate()}
            >
              <Bot className="h-4 w-4" />
              {coordinateMutation.isPending ? 'Coordinating...' : 'Investigate & Plan'}
            </Button>
            <Button
              size="sm"
              variant="primary"
              disabled={verifyMutation.isPending}
              onClick={() => verifyMutation.mutate()}
            >
              <ShieldCheck className="h-4 w-4" />
              {verifyMutation.isPending ? 'Verifying...' : 'Verify Resolution'}
            </Button>
          </div>
        ) : null}
      </div>

      {mutationError ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          {mutationError instanceof ApiError ? mutationError.message : 'Operation failed. Please check inputs and permissions.'}
        </div>
      ) : null}

      {activeWorkflow ? (
        <Card>
          <CardContent className="pt-4">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold uppercase tracking-wide text-slate-500">
                Agentic Workflow Lifecycle
              </span>
              <Badge
                tone={
                  activeWorkflow.current_state === 'RESOLVED'
                    ? 'success'
                    : activeWorkflow.current_state === 'FAILED' ||
                        activeWorkflow.current_state === 'CANCELLED'
                      ? 'danger'
                      : 'info'
                }
              >
                {activeWorkflow.current_state}
              </Badge>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {WORKFLOW_STEPS.map((step, idx) => {
                const currentIdx = WORKFLOW_STEPS.indexOf(
                  activeWorkflow.current_state as (typeof WORKFLOW_STEPS)[number]
                );
                const isDone =
                  activeWorkflow.current_state === 'RESOLVED' ||
                  (currentIdx >= 0 && idx < currentIdx);
                const isCurrent = activeWorkflow.current_state === step;
                return (
                  <span
                    key={step}
                    className={`rounded-md px-2 py-1 text-[11px] font-medium ${
                      isCurrent
                        ? 'bg-indigo-600 text-white'
                        : isDone
                          ? 'bg-emerald-100 text-emerald-800'
                          : 'bg-slate-100 text-slate-500'
                    }`}
                  >
                    {step.replace(/_/g, ' ')}
                  </span>
                );
              })}
            </div>
          </CardContent>
        </Card>
      ) : null}

      {verifyMutation.data ? (
        <div
          className={`rounded-xl border p-4 text-sm ${
            verifyMutation.data.verified
              ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
              : 'border-amber-200 bg-amber-50 text-amber-900'
          }`}
        >
          <p className="font-semibold">
            Verification {verifyMutation.data.verified ? 'Passed — Exception Resolved' : 'Failed — Exception Kept Open'}
          </p>
          <p className="mt-1 text-xs">{verifyMutation.data.reason}</p>
          {verifyMutation.data.criteria_evaluated?.length ? (
            <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
              {verifyMutation.data.criteria_passed?.map((c) => (
                <Badge key={c} tone="success">
                  ✓ {c.replace(/_/g, ' ')}
                </Badge>
              ))}
              {verifyMutation.data.criteria_failed?.map((c) => (
                <Badge key={c} tone="danger">
                  ✗ {c.replace(/_/g, ' ')}
                </Badge>
              ))}
            </div>
          ) : null}
          {verifyMutation.data.remaining_discrepancies.length > 0 ? (
            <ul className="mt-2 list-disc pl-5 text-xs">
              {verifyMutation.data.remaining_discrepancies.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Exception Summary &amp; Supporting Evidence</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-sm">
            <p className="text-slate-700">{exc.description}</p>
            <div className="flex flex-wrap gap-4 text-xs text-slate-500">
              <span>Category: {exc.exception_type.replace(/_/g, ' ')}</span>
              <span>Detected: {formatDateTime(exc.detected_at)}</span>
              <Link to={`/shipments/${exc.shipment_id}`} className="font-medium text-indigo-600">
                View Shipment &rarr;
              </Link>
            </div>

            <div>
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                Evidence Citations ({exc.supporting_evidence.length})
              </p>
              {!exc.supporting_evidence.length ? (
                <p className="text-xs text-slate-500">No structured evidence items attached.</p>
              ) : (
                <div className="space-y-2">
                  {exc.supporting_evidence.map((ev, idx) => (
                    <div
                      key={String(ev.evidence_id ?? idx)}
                      className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-slate-800">
                          {String(ev.document_type ?? ev.event_type ?? 'Evidence')} (
                          {String(ev.filename ?? ev.title ?? '')})
                        </span>
                        <Badge tone="neutral">{String(ev.evidence_id ?? `ev-${idx}`)}</Badge>
                      </div>
                      {ev.field_name ? (
                        <p className="mt-1 text-slate-700">
                          {String(ev.field_name)}: <strong>{String(ev.extracted_value)}</strong>
                        </p>
                      ) : null}
                      {ev.source_text ? (
                        <p className="mt-0.5 text-[11px] text-slate-400">
                          Page {String(ev.page_number ?? 1)}: &ldquo;{String(ev.source_text)}&rdquo;
                        </p>
                      ) : null}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>AI Investigation Report</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            {invQuery.isLoading ? (
              <p className="text-slate-500">Loading investigation...</p>
            ) : invQuery.isError ? (
              <p className="text-rose-700">Failed to load investigation report.</p>
            ) : !latestInv ? (
              <p className="text-slate-500">
                No investigation run yet. Click &ldquo;Run Investigation Agent&rdquo; to examine shipment evidence.
              </p>
            ) : (
              <>
                <p className="font-medium text-slate-800">{latestInv.summary}</p>
                <div>
                  <p className="mb-1 font-semibold text-emerald-700">Confirmed Facts</p>
                  <ul className="space-y-1 text-slate-700">
                    {latestInv.confirmed_facts.map((fact, idx) => (
                      <li key={idx}>
                        • {fact.statement}{' '}
                        <span className="text-slate-400">[{fact.evidence_id}]</span>
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="mb-1 font-semibold text-amber-700">Hypotheses</p>
                  <ul className="space-y-1 text-slate-700">
                    {latestInv.hypotheses.map((hyp, idx) => (
                      <li key={idx}>
                        • {hyp.statement} ({Math.round(hyp.confidence * 100)}% conf)
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="mb-1 font-semibold text-rose-700">Missing Information</p>
                  <ul className="list-disc pl-4 text-slate-600">
                    {latestInv.missing_information.map((m, idx) => (
                      <li key={idx}>{m}</li>
                    ))}
                  </ul>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Resolution Plans &amp; Verification Criteria</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            {plansQuery.isLoading ? (
              <p className="text-slate-500">Loading resolution plans...</p>
            ) : plansQuery.isError ? (
              <p className="text-rose-700">Failed to load resolution plans.</p>
            ) : !plansQuery.data?.length ? (
              <p className="text-slate-500">No resolution plan generated yet.</p>
            ) : (
              plansQuery.data.map((plan) => (
                <div key={plan.id} className="space-y-2 rounded-lg border border-slate-200 p-3">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-900">Plan v{plan.plan_version}</span>
                    <Badge
                      tone={
                        plan.approval_status === 'approved'
                          ? 'success'
                          : plan.approval_status === 'rejected'
                            ? 'danger'
                            : 'warning'
                      }
                    >
                      {plan.approval_status}
                    </Badge>
                  </div>
                  <p className="text-slate-700">{plan.summary}</p>
                  <div>
                    <p className="font-semibold text-slate-700">Verification Criteria:</p>
                    <ul className="mt-1 list-disc pl-4 text-slate-600">
                      {plan.verification_criteria.map((c, i) => (
                        <li key={i}>{c}</li>
                      ))}
                    </ul>
                  </div>
                  {plan.approval_status === 'pending' ? (
                    <Link to="/approvals" className="inline-block font-medium text-indigo-600">
                      Review in Approval Center &rarr;
                    </Link>
                  ) : null}
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center gap-2">
            <Mail className="h-4 w-4 text-slate-500" />
            <CardTitle>Stakeholder Communication Drafts</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            {canMutate ? (
              <div className="flex flex-wrap gap-2">
                <select
                  className="h-9 rounded-lg border border-slate-300 bg-white px-2.5 text-xs"
                  value={commChannel}
                  onChange={(e) => setCommChannel(e.target.value)}
                >
                  <option value="customer_email">Customer Email</option>
                  <option value="carrier_followup">Carrier Follow-up</option>
                  <option value="internal_escalation">Internal Escalation</option>
                </select>
                <Input
                  className="min-w-44 flex-1"
                  placeholder="Recipient email (optional)"
                  value={commRecipient}
                  onChange={(e) => setCommRecipient(e.target.value)}
                />
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={draftMutation.isPending}
                  onClick={() => draftMutation.mutate()}
                >
                  {draftMutation.isPending ? 'Drafting...' : 'Draft Message'}
                </Button>
              </div>
            ) : null}

            {commsQuery.isLoading ? (
              <p className="text-slate-500">Loading communication drafts...</p>
            ) : commsQuery.isError ? (
              <p className="text-rose-700">Failed to load communication drafts.</p>
            ) : !commsQuery.data?.length ? (
              <p className="text-slate-500">No communication drafts generated yet.</p>
            ) : (
              commsQuery.data.map((draft) => (
                <div key={draft.id} className="space-y-2 rounded-lg border border-slate-200 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-800">
                      {draft.channel.replace(/_/g, ' ')} &rarr; {draft.recipient}
                    </span>
                    <Badge
                      tone={
                        draft.status === 'sent' || draft.status === 'sent_simulated'
                          ? 'success'
                          : draft.status === 'rejected'
                            ? 'danger'
                            : 'warning'
                      }
                    >
                      {draft.status.replace(/_/g, ' ')}
                    </Badge>
                  </div>
                  {editingDraftId === draft.id ? (
                    <div className="space-y-2">
                      <Input
                        value={draftSubject}
                        onChange={(e) => setDraftSubject(e.target.value)}
                      />
                      <textarea
                        rows={5}
                        className="w-full rounded-lg border border-slate-300 p-2 text-xs"
                        value={draftBody}
                        onChange={(e) => setDraftBody(e.target.value)}
                      />
                      <div className="flex gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={editDraftMutation.isPending}
                          onClick={() =>
                            editDraftMutation.mutate({
                              id: draft.id,
                              subject: draftSubject,
                              body: draftBody,
                            })
                          }
                        >
                          Save Edits
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => setEditingDraftId(null)}
                        >
                          Cancel
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <>
                      <p className="font-medium text-slate-900">{draft.subject}</p>
                      <pre className="whitespace-pre-wrap font-sans text-slate-600">
                        {draft.body}
                      </pre>
                      <div className="flex items-center gap-3">
                        {canMutate &&
                        !['approved', 'rejected', 'sent', 'sent_simulated', 'dispatching'].includes(
                          draft.status
                        ) ? (
                          <button
                            type="button"
                            onClick={() => startEditDraft(draft)}
                            className="font-medium text-indigo-600 hover:text-indigo-700"
                          >
                            Edit Draft
                          </button>
                        ) : null}
                        {draft.status === 'pending_approval' ? (
                          <Link to="/approvals" className="font-medium text-slate-600 hover:text-slate-900">
                            Approve in Approval Center &rarr;
                          </Link>
                        ) : null}
                      </div>
                    </>
                  )}
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Corrective Actions ({actionsQuery.data?.length ?? 0})</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          {actionsQuery.isLoading ? (
            <p className="text-slate-500">Loading corrective actions...</p>
          ) : actionsQuery.isError ? (
            <p className="text-rose-700">Failed to load corrective actions.</p>
          ) : !actionsQuery.data?.length ? (
            <p className="text-slate-500">
              Corrective actions are created once a Resolution Plan is approved in the Approval Center.
            </p>
          ) : (
            actionsQuery.data.map((act) => {
              const noteLen = (evidenceNotes[act.id] ?? '').trim().length;
              const isExecuting =
                executeActionMutation.isPending && executeActionMutation.variables === act.id;
              const isCompleting =
                completeActionMutation.isPending && completeActionMutation.variables === act.id;
              const isAttaching =
                evidenceMutation.isPending && evidenceMutation.variables?.actionId === act.id;
              return (
                <div key={act.id} className="space-y-2 rounded-lg border border-slate-200 p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="text-sm font-semibold text-slate-900">{act.title}</p>
                      <p className="text-slate-600">{act.description}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone={act.status === 'completed' ? 'success' : 'warning'}>
                        {act.status.replace(/_/g, ' ')}
                      </Badge>
                      {act.execution_status === 'executed' ? (
                        <Badge tone="info">
                          {act.is_simulated ? 'Executed (Simulated)' : 'Executed'}
                        </Badge>
                      ) : null}
                      {canMutate && act.execution_status !== 'executed' && act.status !== 'completed' ? (
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={isExecuting}
                          onClick={() => executeActionMutation.mutate(act.id)}
                        >
                          <Bot className="h-3.5 w-3.5" />
                          {isExecuting ? 'Executing...' : 'Execute Action (Simulated)'}
                        </Button>
                      ) : null}
                      {canMutate && act.status !== 'completed' ? (
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={isCompleting}
                          onClick={() => completeActionMutation.mutate(act.id)}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          {isCompleting ? 'Completing...' : 'Mark Completed'}
                        </Button>
                      ) : null}
                    </div>
                  </div>
                  <p className="text-[11px] text-slate-400">
                    Assigned: {act.assigned_agent ?? act.assigned_to} • Priority: {act.priority} • Evidence attached:{' '}
                    {act.completion_evidence.length}
                    {act.approval_reference ? ` • Approval Ref: ${act.approval_reference.slice(0, 8)}` : ''}
                  </p>
                  {act.output_evidence?.length ? (
                    <div className="rounded-md bg-slate-50 p-2 text-[11px] text-slate-600">
                      {act.output_evidence.map((oe, i) => (
                        <p key={i}>
                          <strong>{oe.agent_name}</strong> ({oe.is_simulated ? 'Simulated' : 'Live'}): {oe.summary}
                        </p>
                      ))}
                    </div>
                  ) : null}
                  {canMutate ? (
                    <div className="flex gap-2 pt-1">
                      <Input
                        className="h-8 text-xs"
                        placeholder="Attach completion evidence note..."
                        value={evidenceNotes[act.id] ?? ''}
                        onChange={(e) =>
                          setEvidenceNotes((prev) => ({ ...prev, [act.id]: e.target.value }))
                        }
                      />
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={noteLen < 2 || isAttaching}
                        onClick={() =>
                          evidenceMutation.mutate({
                            actionId: act.id,
                            note: (evidenceNotes[act.id] ?? '').trim(),
                          })
                        }
                      >
                        {isAttaching ? 'Attaching...' : 'Attach Evidence'}
                      </Button>
                    </div>
                  ) : null}
                </div>
              );
            })
          )}
        </CardContent>
      </Card>
    </div>
  );
}
