import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, Bot, Clock, MapPin, Pencil, PlusCircle } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ShipmentDocumentsSection } from '@/components/documents/ShipmentDocumentsSection';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { ShipmentStatusBadge, formatDateTime } from '@/components/ui/status-badge';
import { useAuth } from '@/context/AuthContext';
import { agentsApi, ApiError, exceptionsApi, shipmentsApi } from '@/lib/api';
import type { ShipmentEventCreateInput, ShipmentStatus, ShipmentUpdateInput } from '@/types/shipment';

const CAN_MUTATE_ROLES = new Set(['admin', 'ops_manager', 'coordinator']);

export function ShipmentDetailPage() {
  const { shipmentId = '' } = useParams();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canMutate = CAN_MUTATE_ROLES.has(user?.role ?? '');

  const [editing, setEditing] = useState(false);
  const [editStatus, setEditStatus] = useState<ShipmentStatus>('planned');
  const [editCarrier, setEditCarrier] = useState('');
  const [editError, setEditError] = useState<string | null>(null);

  const [eventForm, setEventForm] = useState<ShipmentEventCreateInput>({
    event_type: 'delay_reported',
    title: '',
    description: '',
    location: '',
    source: 'simulator',
    new_status: 'delayed',
    new_expected_arrival: '',
  });
  const [eventError, setEventError] = useState<string | null>(null);

  const shipmentQuery = useQuery({
    queryKey: ['shipments', shipmentId],
    queryFn: () => shipmentsApi.get(shipmentId),
    enabled: Boolean(shipmentId),
  });

  const timelineQuery = useQuery({
    queryKey: ['shipments', shipmentId, 'timeline'],
    queryFn: () => shipmentsApi.timeline(shipmentId),
    enabled: Boolean(shipmentId),
  });

  const exceptionsQuery = useQuery({
    queryKey: ['exceptions', { shipmentId }],
    queryFn: () => exceptionsApi.list({ shipment_id: shipmentId }),
    enabled: Boolean(shipmentId),
  });

  const validateMutation = useMutation({
    mutationFn: () => exceptionsApi.validateShipment(shipmentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['exceptions'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const monitorMutation = useMutation({
    mutationFn: () => exceptionsApi.monitorShipment(shipmentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['exceptions'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const workflowMutation = useMutation({
    mutationFn: () => agentsApi.startDiscrepancyWorkflow(shipmentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['exceptions'] });
      void queryClient.invalidateQueries({ queryKey: ['workflows'] });
      void queryClient.invalidateQueries({ queryKey: ['agent-runs'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const updateMutation = useMutation({
    mutationFn: (payload: ShipmentUpdateInput) => shipmentsApi.update(shipmentId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['shipments', shipmentId] });
      void queryClient.invalidateQueries({ queryKey: ['shipments', shipmentId, 'timeline'] });
      void queryClient.invalidateQueries({ queryKey: ['shipments'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      setEditing(false);
      setEditError(null);
    },
    onError: (err) => {
      setEditError(err instanceof ApiError ? err.message : 'Failed to update shipment.');
    },
  });

  const addEventMutation = useMutation({
    mutationFn: (payload: ShipmentEventCreateInput) => shipmentsApi.addEvent(shipmentId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['shipments', shipmentId] });
      void queryClient.invalidateQueries({ queryKey: ['shipments', shipmentId, 'timeline'] });
      void queryClient.invalidateQueries({ queryKey: ['shipments'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      setEventForm({
        event_type: 'delay_reported',
        title: '',
        description: '',
        location: '',
        source: 'simulator',
        new_status: 'delayed',
        new_expected_arrival: '',
      });
      setEventError(null);
    },
    onError: (err) => {
      setEventError(err instanceof ApiError ? err.message : 'Failed to record event.');
    },
  });

  useEffect(() => {
    setEditing(false);
    setEditError(null);
    setEventError(null);
    validateMutation.reset();
    monitorMutation.reset();
    workflowMutation.reset();
    updateMutation.reset();
    addEventMutation.reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shipmentId]);

  if (shipmentQuery.isLoading) {
    return <p className="text-sm text-slate-500">Loading shipment details...</p>;
  }

  if (shipmentQuery.isError || !shipmentQuery.data) {
    return (
      <div className="space-y-4">
        <Link to="/shipments" className="inline-flex items-center gap-1.5 text-sm text-indigo-600">
          <ArrowLeft className="h-4 w-4" />
          Back to Shipments
        </Link>
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          Shipment not found or unavailable in your organization scope.
        </div>
      </div>
    );
  }

  const shipment = shipmentQuery.data;

  function startEditing() {
    setEditStatus(shipment.status as ShipmentStatus);
    setEditCarrier(shipment.carrier_name ?? '');
    setEditError(null);
    setEditing(true);
  }

  function handleUpdateSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    updateMutation.mutate({
      status: editStatus,
      carrier_name: editCarrier || null,
    });
  }

  function handleAddEventSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setEventError(null);
    addEventMutation.mutate({
      ...eventForm,
      description: eventForm.description || null,
      location: eventForm.location || null,
      new_expected_arrival: eventForm.new_expected_arrival
        ? new Date(eventForm.new_expected_arrival).toISOString()
        : null,
    });
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <Link
            to="/shipments"
            className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-indigo-600"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            All Shipments
          </Link>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-semibold text-slate-900">
              {shipment.shipment_reference}
            </h1>
            <ShipmentStatusBadge status={shipment.status} />
            <Badge tone="neutral" className="uppercase">
              {shipment.transport_mode}
            </Badge>
          </div>
        </div>
        {canMutate && !editing ? (
          <Button variant="outline" size="sm" onClick={startEditing}>
            <Pencil className="h-3.5 w-3.5" />
            Edit Shipment
          </Button>
        ) : null}
      </div>

      {editing ? (
        <Card>
          <CardHeader>
            <CardTitle>Update Shipment</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleUpdateSubmit} className="grid gap-4 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Status</label>
                <select
                  className="flex h-9 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                  value={editStatus}
                  onChange={(e) => setEditStatus(e.target.value as ShipmentStatus)}
                >
                  <option value="planned">Planned</option>
                  <option value="in_transit">In Transit</option>
                  <option value="delayed">Delayed</option>
                  <option value="customs_hold">Customs Hold</option>
                  <option value="delivered">Delivered</option>
                  <option value="cancelled">Cancelled</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Carrier</label>
                <Input value={editCarrier} onChange={(e) => setEditCarrier(e.target.value)} />
              </div>
              <div className="flex items-end gap-2">
                <Button type="submit" variant="secondary" disabled={updateMutation.isPending}>
                  {updateMutation.isPending ? 'Saving...' : 'Save Changes'}
                </Button>
                <Button type="button" variant="outline" onClick={() => setEditing(false)}>
                  Cancel
                </Button>
              </div>
              {editError ? (
                <p className="sm:col-span-3 text-xs text-rose-700">{editError}</p>
              ) : null}
            </form>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Shipment Overview</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 text-sm sm:grid-cols-2">
            <div>
              <p className="text-xs font-medium text-slate-500">Origin</p>
              <p className="mt-1 font-medium text-slate-900">{shipment.origin}</p>
            </div>
            <div>
              <p className="text-xs font-medium text-slate-500">Destination</p>
              <p className="mt-1 font-medium text-slate-900">{shipment.destination}</p>
            </div>
            <div>
              <p className="text-xs font-medium text-slate-500">Customer / PO Reference</p>
              <p className="mt-1 font-medium text-slate-900">
                {shipment.customer_reference ?? '—'}
              </p>
            </div>
            <div>
              <p className="text-xs font-medium text-slate-500">Carrier</p>
              <p className="mt-1 font-medium text-slate-900">{shipment.carrier_name ?? '—'}</p>
            </div>
            <div>
              <p className="text-xs font-medium text-slate-500">Expected Departure</p>
              <p className="mt-1 text-slate-700">{formatDateTime(shipment.expected_departure)}</p>
            </div>
            <div>
              <p className="text-xs font-medium text-slate-500">Expected Arrival (ETA)</p>
              <p className="mt-1 text-slate-700">{formatDateTime(shipment.expected_arrival)}</p>
            </div>
            <div>
              <p className="text-xs font-medium text-slate-500">Actual Departure</p>
              <p className="mt-1 text-slate-700">{formatDateTime(shipment.actual_departure)}</p>
            </div>
            <div>
              <p className="text-xs font-medium text-slate-500">Actual Arrival</p>
              <p className="mt-1 text-slate-700">{formatDateTime(shipment.actual_arrival)}</p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Validation &amp; Exceptions ({exceptionsQuery.data?.total ?? 0})</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs text-slate-600">
            {canMutate ? (
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={validateMutation.isPending}
                  onClick={() => validateMutation.mutate()}
                >
                  {validateMutation.isPending ? 'Validating...' : 'Validate Documents'}
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={monitorMutation.isPending}
                  onClick={() => monitorMutation.mutate()}
                >
                  {monitorMutation.isPending ? 'Checking...' : 'Run Monitoring'}
                </Button>
                <Button
                  size="sm"
                  variant="primary"
                  disabled={workflowMutation.isPending}
                  onClick={() => workflowMutation.mutate()}
                >
                  <Bot className="h-3.5 w-3.5" />
                  {workflowMutation.isPending ? 'Running Agents...' : 'Run Discrepancy Workflow'}
                </Button>
              </div>
            ) : null}
            {validateMutation.isError || monitorMutation.isError || workflowMutation.isError ? (
              <p className="rounded-md border border-rose-200 bg-rose-50 p-2 text-rose-700">
                {(validateMutation.error ?? monitorMutation.error ?? workflowMutation.error) instanceof ApiError
                  ? ((validateMutation.error ?? monitorMutation.error ?? workflowMutation.error) as ApiError).message
                  : 'Agent or validation operation failed.'}
              </p>
            ) : null}
            {workflowMutation.data ? (
              <p className="rounded-md border border-indigo-200 bg-indigo-50 p-2 text-indigo-800">
                Workflow state: <strong>{workflowMutation.data.current_state}</strong>.{' '}
                <Link to="/agents" className="underline">
                  View Agent Execution Trace
                </Link>
              </p>
            ) : null}
            {validateMutation.data ? (
              <p className="rounded-md bg-slate-50 p-2 text-slate-700">
                Checked {validateMutation.data.documents_checked} document(s): found{' '}
                {validateMutation.data.discrepancies_found} discrepancy(ies).
              </p>
            ) : null}
            {exceptionsQuery.isLoading ? (
              <p className="text-slate-500">Loading exceptions...</p>
            ) : exceptionsQuery.isError ? (
              <p className="text-rose-700">Failed to load shipment exceptions.</p>
            ) : !exceptionsQuery.data?.items.length ? (
              <p className="text-slate-500">No exceptions detected for this shipment.</p>
            ) : (
              <div className="space-y-2">
                {exceptionsQuery.data.items.map((exc) => (
                  <Link
                    key={exc.id}
                    to={`/exceptions/${exc.id}`}
                    className="block rounded-lg border border-slate-200 p-2.5 hover:bg-slate-50"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900">{exc.title}</span>
                      <Badge
                        tone={
                          exc.severity === 'critical'
                            ? 'danger'
                            : exc.severity === 'high'
                              ? 'warning'
                              : exc.severity === 'medium'
                                ? 'info'
                                : 'neutral'
                        }
                      >
                        {exc.severity}
                      </Badge>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-500">
                      Status: {exc.status.replace(/_/g, ' ')}
                    </p>
                  </Link>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <ShipmentDocumentsSection shipmentId={shipment.id} />

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Shipment Timeline</CardTitle>
          </CardHeader>
          <CardContent>
            {timelineQuery.isLoading ? (
              <p className="text-sm text-slate-500">Loading timeline...</p>
            ) : timelineQuery.isError ? (
              <p className="text-sm text-rose-700">Failed to load shipment timeline.</p>
            ) : !timelineQuery.data?.length ? (
              <p className="text-sm text-slate-500">No timeline events recorded yet.</p>
            ) : (
              <ol className="space-y-4 border-l-2 border-slate-200 pl-4">
                {timelineQuery.data.map((ev) => (
                  <li key={ev.id} className="relative">
                    <span className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full bg-indigo-600" />
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-sm font-semibold text-slate-900">{ev.title}</p>
                      <div className="flex items-center gap-1.5">
                        <Badge tone="neutral">{ev.event_type}</Badge>
                        <Badge tone={ev.source === 'simulator' ? 'warning' : 'info'}>
                          {ev.source}
                        </Badge>
                      </div>
                    </div>
                    {ev.description ? (
                      <p className="mt-1 text-xs text-slate-600">{ev.description}</p>
                    ) : null}
                    <div className="mt-1.5 flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {formatDateTime(ev.event_time)}
                      </span>
                      {ev.location ? (
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="h-3 w-3" />
                          {ev.location}
                        </span>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </CardContent>
        </Card>

        {canMutate ? (
          <Card>
            <CardHeader>
              <CardTitle>Record Event / Simulate Delay</CardTitle>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleAddEventSubmit} className="space-y-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    Event Type
                  </label>
                  <select
                    className="flex h-9 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                    value={eventForm.event_type}
                    onChange={(e) => setEventForm((f) => ({ ...f, event_type: e.target.value }))}
                  >
                    <option value="delay_reported">Delay Reported</option>
                    <option value="eta_updated">ETA Updated</option>
                    <option value="departure">Departure</option>
                    <option value="in_transit">In Transit Milestone</option>
                    <option value="customs_hold">Customs Hold</option>
                    <option value="delivered">Delivered</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Title *</label>
                  <Input
                    required
                    value={eventForm.title}
                    onChange={(e) => setEventForm((f) => ({ ...f, title: e.target.value }))}
                    placeholder="Port congestion delay (+48h)"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Location</label>
                  <Input
                    value={eventForm.location ?? ''}
                    onChange={(e) => setEventForm((f) => ({ ...f, location: e.target.value }))}
                    placeholder="Port of Los Angeles"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    Update Status (optional)
                  </label>
                  <select
                    className="flex h-9 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                    value={eventForm.new_status ?? ''}
                    onChange={(e) =>
                      setEventForm((f) => ({
                        ...f,
                        new_status: (e.target.value || null) as ShipmentStatus | null,
                      }))
                    }
                  >
                    <option value="">Keep current status</option>
                    <option value="in_transit">In Transit</option>
                    <option value="delayed">Delayed</option>
                    <option value="customs_hold">Customs Hold</option>
                    <option value="delivered">Delivered</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    New ETA (optional)
                  </label>
                  <Input
                    type="datetime-local"
                    value={eventForm.new_expected_arrival ?? ''}
                    onChange={(e) =>
                      setEventForm((f) => ({ ...f, new_expected_arrival: e.target.value }))
                    }
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Notes</label>
                  <Input
                    value={eventForm.description ?? ''}
                    onChange={(e) => setEventForm((f) => ({ ...f, description: e.target.value }))}
                    placeholder="Supporting milestone details"
                  />
                </div>
                {eventError ? <p className="text-xs text-rose-700">{eventError}</p> : null}
                <Button
                  type="submit"
                  variant="secondary"
                  className="w-full"
                  disabled={addEventMutation.isPending}
                >
                  <PlusCircle className="h-4 w-4" />
                  {addEventMutation.isPending ? 'Recording...' : 'Record Timeline Event'}
                </Button>
              </form>
            </CardContent>
          </Card>
        ) : null}
      </div>
    </div>
  );
}
