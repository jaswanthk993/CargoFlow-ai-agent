import { useQuery } from '@tanstack/react-query';
import { FileText } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { formatDateTime } from '@/components/ui/status-badge';
import { documentsApi } from '@/lib/api';

export function DocumentsPage() {
  const [docType, setDocType] = useState('');
  const [page, setPage] = useState(1);

  const docsQuery = useQuery({
    queryKey: ['documents', { docType, page }],
    queryFn: () => documentsApi.list({ document_type: docType || undefined, page }),
  });

  const total = docsQuery.data?.total ?? 0;
  const pageSize = docsQuery.data?.page_size ?? 20;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Document Intelligence</h1>
          <p className="mt-1 text-sm text-slate-500">
            Uploaded shipping documents across your organization. Open a shipment to upload or review extracted fields.
          </p>
        </div>
        <select
          aria-label="Filter by document type"
          className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-700"
          value={docType}
          onChange={(e) => {
            setDocType(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All Document Types</option>
          <option value="commercial_invoice">Commercial Invoice</option>
          <option value="packing_list">Packing List</option>
          <option value="bill_of_lading">Bill of Lading</option>
          <option value="purchase_order">Purchase Order</option>
          <option value="shipping_instructions">Shipping Instructions</option>
          <option value="delivery_order">Delivery Order</option>
          <option value="supporting_document">Supporting Document</option>
          <option value="unknown">Unknown</option>
        </select>
      </div>

      <Card>
        <CardContent className="p-0">
          {docsQuery.isLoading ? (
            <p className="p-6 text-sm text-slate-500">Loading documents...</p>
          ) : docsQuery.isError ? (
            <div className="p-6 text-sm text-rose-700">
              {docsQuery.error instanceof Error
                ? docsQuery.error.message
                : 'Failed to load documents.'}
            </div>
          ) : !docsQuery.data?.items.length ? (
            <div className="p-8 text-center text-sm text-slate-500">
              No documents uploaded yet. Select a shipment in Shipments to upload Commercial Invoices, Packing Lists, or Bills of Lading.
            </div>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-5 py-3">Filename</th>
                      <th className="px-5 py-3">Type</th>
                      <th className="px-5 py-3">Processing</th>
                      <th className="px-5 py-3">Security Scan</th>
                      <th className="px-5 py-3">Uploaded</th>
                      <th className="px-5 py-3 text-right">Shipment</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {docsQuery.data.items.map((doc) => {
                      const scanStatus = doc.scan_status ?? 'not_scanned';
                      const scanTone =
                        scanStatus === 'clean'
                          ? 'success'
                          : scanStatus === 'quarantined' || scanStatus === 'scan_failed'
                            ? 'danger'
                            : 'neutral';
                      return (
                        <tr key={doc.id} className="hover:bg-slate-50">
                          <td className="px-5 py-3.5 font-medium text-slate-900">
                            <span className="inline-flex items-center gap-2">
                              <FileText className="h-4 w-4 text-slate-400" />
                              {doc.original_filename}
                            </span>
                          </td>
                          <td className="px-5 py-3.5 text-xs text-slate-600">
                            {doc.document_type.replace(/_/g, ' ')}
                          </td>
                          <td className="px-5 py-3.5">
                            <Badge
                              tone={
                                doc.processing_status === 'completed'
                                  ? 'success'
                                  : doc.processing_status === 'failed'
                                    ? 'danger'
                                    : 'warning'
                              }
                            >
                              {doc.processing_status}
                            </Badge>
                          </td>
                          <td className="px-5 py-3.5">
                            <Badge tone={scanTone}>{scanStatus.replace(/_/g, ' ')}</Badge>
                          </td>
                          <td className="px-5 py-3.5 text-xs text-slate-500">
                            {formatDateTime(doc.created_at)}
                          </td>
                          <td className="px-5 py-3.5 text-right">
                            <Link
                              to={`/shipments/${doc.shipment_id}`}
                              className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
                            >
                              Open Shipment &rarr;
                            </Link>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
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
