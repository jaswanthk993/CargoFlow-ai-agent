import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Search, X } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { ShipmentStatusBadge, formatDateTime } from '@/components/ui/status-badge';
import { useAuth } from '@/context/AuthContext';
import { ApiError, shipmentsApi } from '@/lib/api';
import type { ShipmentCreateInput, ShipmentStatus, TransportMode } from '@/types/shipment';

const CAN_MUTATE_ROLES = new Set(['admin', 'ops_manager', 'coordinator']);

export function ShipmentsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canMutate = CAN_MUTATE_ROLES.has(user?.role ?? '');

  const [search, setSearch] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [modeFilter, setModeFilter] = useState('');
  const [page, setPage] = useState(1);
  const [showCreate, setShowCreate] = useState(false);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(search);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [search]);

  const [formState, setFormState] = useState<ShipmentCreateInput>({
    shipment_reference: '',
    customer_reference: '',
    origin: '',
    destination: '',
    carrier_name: '',
    transport_mode: 'ocean',
    expected_arrival: '',
    status: 'planned',
  });
  const [formError, setFormError] = useState<string | null>(null);

  const shipmentsQuery = useQuery({
    queryKey: ['shipments', { search: debouncedSearch, statusFilter, modeFilter, page }],
    queryFn: () =>
      shipmentsApi.list({
        search: debouncedSearch || undefined,
        status: statusFilter || undefined,
        transport_mode: modeFilter || undefined,
        page,
        page_size: 10,
      }),
  });

  const createMutation = useMutation({
    mutationFn: (payload: ShipmentCreateInput) => shipmentsApi.create(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['shipments'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      void queryClient.invalidateQueries({ queryKey: ['enterprise', 'analytics'] });
      setShowCreate(false);
      setFormError(null);
      setFormState({
        shipment_reference: '',
        customer_reference: '',
        origin: '',
        destination: '',
        carrier_name: '',
        transport_mode: 'ocean',
        expected_arrival: '',
        status: 'planned',
      });
    },
    onError: (err) => {
      setFormError(err instanceof ApiError ? err.message : 'Failed to create shipment.');
    },
  });

  function handleCreateSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    createMutation.mutate({
      ...formState,
      customer_reference: formState.customer_reference || null,
      carrier_name: formState.carrier_name || null,
      expected_arrival: formState.expected_arrival
        ? new Date(formState.expected_arrival).toISOString()
        : null,
    });
  }

  const total = shipmentsQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / 10));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Shipments</h1>
          <p className="mt-1 text-sm text-slate-500">
            Track active freight movements, milestones, and ETA status.
          </p>
        </div>
        {canMutate ? (
          <Button variant="secondary" onClick={() => setShowCreate((prev) => !prev)}>
            {showCreate ? <X className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
            {showCreate ? 'Cancel' : 'New Shipment'}
          </Button>
        ) : null}
      </div>

      {showCreate && canMutate ? (
        <Card>
          <CardHeader>
            <CardTitle>Create Shipment</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateSubmit} className="grid gap-4 md:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Shipment Reference *
                </label>
                <Input
                  required
                  value={formState.shipment_reference}
                  onChange={(e) =>
                    setFormState((s) => ({ ...s, shipment_reference: e.target.value }))
                  }
                  placeholder="CF-2026-2001"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Customer Reference / PO
                </label>
                <Input
                  value={formState.customer_reference ?? ''}
                  onChange={(e) =>
                    setFormState((s) => ({ ...s, customer_reference: e.target.value }))
                  }
                  placeholder="PO-ACME-1204"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Carrier</label>
                <Input
                  value={formState.carrier_name ?? ''}
                  onChange={(e) => setFormState((s) => ({ ...s, carrier_name: e.target.value }))}
                  placeholder="Maersk / Carrier Name"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Origin *</label>
                <Input
                  required
                  value={formState.origin}
                  onChange={(e) => setFormState((s) => ({ ...s, origin: e.target.value }))}
                  placeholder="Shanghai, CN"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Destination *
                </label>
                <Input
                  required
                  value={formState.destination}
                  onChange={(e) => setFormState((s) => ({ ...s, destination: e.target.value }))}
                  placeholder="Los Angeles, US"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Mode</label>
                <select
                  className="flex h-9 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900"
                  value={formState.transport_mode}
                  onChange={(e) =>
                    setFormState((s) => ({
                      ...s,
                      transport_mode: e.target.value as TransportMode,
                    }))
                  }
                >
                  <option value="ocean">Ocean</option>
                  <option value="air">Air</option>
                  <option value="road">Road</option>
                  <option value="rail">Rail</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Initial Status
                </label>
                <select
                  className="flex h-9 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900"
                  value={formState.status}
                  onChange={(e) =>
                    setFormState((s) => ({ ...s, status: e.target.value as ShipmentStatus }))
                  }
                >
                  <option value="planned">Planned</option>
                  <option value="in_transit">In Transit</option>
                  <option value="delayed">Delayed</option>
                  <option value="customs_hold">Customs Hold</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Expected Arrival (ETA)
                </label>
                <Input
                  type="datetime-local"
                  value={formState.expected_arrival ?? ''}
                  onChange={(e) =>
                    setFormState((s) => ({ ...s, expected_arrival: e.target.value }))
                  }
                />
              </div>
              <div className="flex items-end">
                <Button type="submit" variant="primary" disabled={createMutation.isPending}>
                  {createMutation.isPending ? 'Creating...' : 'Create Shipment'}
                </Button>
              </div>
              {formError ? (
                <div className="md:col-span-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                  {formError}
                </div>
              ) : null}
            </form>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardContent className="flex flex-wrap items-center gap-3 py-4">
          <div className="relative min-w-60 flex-1">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <Input
              aria-label="Search shipments"
              className="pl-9"
              placeholder="Search by reference, PO, origin, destination, carrier..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>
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
            <option value="planned">Planned</option>
            <option value="in_transit">In Transit</option>
            <option value="delayed">Delayed</option>
            <option value="customs_hold">Customs Hold</option>
            <option value="delivered">Delivered</option>
            <option value="cancelled">Cancelled</option>
          </select>
          <select
            aria-label="Filter by transport mode"
            className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-700"
            value={modeFilter}
            onChange={(e) => {
              setModeFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Modes</option>
            <option value="ocean">Ocean</option>
            <option value="air">Air</option>
            <option value="road">Road</option>
            <option value="rail">Rail</option>
          </select>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="p-0">
          {shipmentsQuery.isLoading ? (
            <p className="p-6 text-sm text-slate-500">Loading shipments...</p>
          ) : shipmentsQuery.isError ? (
            <div className="p-6 text-sm text-rose-700">
              Unable to load shipments. Please try again.
            </div>
          ) : !shipmentsQuery.data?.items.length ? (
            <div className="p-8 text-center text-sm text-slate-500">
              No shipments matched your filters.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-5 py-3">Reference</th>
                    <th className="px-5 py-3">Route</th>
                    <th className="px-5 py-3">Carrier / Mode</th>
                    <th className="px-5 py-3">Expected Arrival</th>
                    <th className="px-5 py-3">Status</th>
                    <th className="px-5 py-3 text-right">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {shipmentsQuery.data.items.map((ship) => (
                    <tr key={ship.id} className="hover:bg-slate-50">
                      <td className="px-5 py-3.5">
                        <Link
                          to={`/shipments/${ship.id}`}
                          className="font-semibold text-indigo-600 hover:text-indigo-700"
                        >
                          {ship.shipment_reference}
                        </Link>
                        {ship.customer_reference ? (
                          <p className="text-xs text-slate-500">PO: {ship.customer_reference}</p>
                        ) : null}
                      </td>
                      <td className="px-5 py-3.5 text-slate-700">
                        <p className="font-medium">{ship.origin}</p>
                        <p className="text-xs text-slate-500">&rarr; {ship.destination}</p>
                      </td>
                      <td className="px-5 py-3.5">
                        <p className="text-slate-800">{ship.carrier_name ?? 'Unassigned'}</p>
                        <Badge tone="neutral" className="mt-1 uppercase">
                          {ship.transport_mode}
                        </Badge>
                      </td>
                      <td className="px-5 py-3.5 text-xs text-slate-600">
                        {formatDateTime(ship.expected_arrival)}
                      </td>
                      <td className="px-5 py-3.5">
                        <ShipmentStatusBadge status={ship.status} />
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        <Link
                          to={`/shipments/${ship.id}`}
                          className="text-xs font-medium text-slate-700 hover:text-indigo-600"
                        >
                          Inspect &rarr;
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {total > 0 ? (
            <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
              <span>
                Showing page {page} of {totalPages} ({total} total shipments)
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
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
