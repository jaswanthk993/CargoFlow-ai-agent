import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, Download, FileText, RefreshCw, Upload } from 'lucide-react';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { formatDateTime } from '@/components/ui/status-badge';
import { useAuth } from '@/context/AuthContext';
import { ApiError, documentsApi } from '@/lib/api';
import type { ExtractedField } from '@/types/document';

const REVIEW_ROLES = new Set(['admin', 'ops_manager', 'coordinator']);

export function ShipmentDocumentsSection({ shipmentId }: { shipmentId: string }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canReview = REVIEW_ROLES.has(user?.role ?? '');
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [declaredType, setDeclaredType] = useState('');
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [selectedDocId, setSelectedDocId] = useState<string | null>(null);
  const [editingFieldId, setEditingFieldId] = useState<string | null>(null);
  const [editValue, setEditValue] = useState('');
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    setSelectedDocId(null);
    setEditingFieldId(null);
    setActionError(null);
  }, [shipmentId]);

  const docsQuery = useQuery({
    queryKey: ['shipments', shipmentId, 'documents'],
    queryFn: () => documentsApi.listForShipment(shipmentId),
  });

  const docDetailQuery = useQuery({
    queryKey: ['documents', selectedDocId],
    queryFn: () => documentsApi.get(selectedDocId!),
    enabled: Boolean(selectedDocId),
  });

  const uploadMutation = useMutation({
    mutationFn: () =>
      documentsApi.uploadForShipment(shipmentId, selectedFile!, declaredType || undefined),
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: ['shipments', shipmentId, 'documents'] });
      void queryClient.invalidateQueries({ queryKey: ['documents'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      setSelectedFile(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
      setDeclaredType('');
      setUploadError(null);
      setSelectedDocId(created.id);
    },
    onError: (err) => {
      setUploadError(err instanceof ApiError ? err.message : 'Document upload failed.');
    },
  });

  const reviewMutation = useMutation({
    mutationFn: (vars: {
      documentId: string;
      fieldId: string;
      extracted_value?: string;
      review_status: string;
    }) =>
      documentsApi.reviewField(vars.documentId, vars.fieldId, {
        extracted_value: vars.extracted_value,
        review_status: vars.review_status,
      }),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({ queryKey: ['documents', selectedDocId] });
      setEditingFieldId(null);
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : 'Failed to save field review.');
    },
  });

  const reprocessMutation = useMutation({
    mutationFn: (docId: string) => documentsApi.reprocess(docId),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({ queryKey: ['documents', selectedDocId] });
      void queryClient.invalidateQueries({ queryKey: ['shipments', shipmentId, 'documents'] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : 'Document re-processing failed.');
    },
  });

  const downloadMutation = useMutation({
    mutationFn: (vars: { docId: string; filename: string }) =>
      documentsApi.download(vars.docId, vars.filename),
    onSuccess: () => setActionError(null),
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : 'Document download failed.');
    },
  });

  function handleUpload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!selectedFile) return;
    setUploadError(null);
    uploadMutation.mutate();
  }

  function startEditField(field: ExtractedField) {
    setEditingFieldId(field.id);
    setEditValue(field.extracted_value ?? '');
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Shipping Documents &amp; Extracted Fields</CardTitle>
      </CardHeader>
      <CardContent className="space-y-5">
        <form onSubmit={handleUpload} className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
          <div className="min-w-52 flex-1">
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Upload Document (PDF, DOCX, XLSX, PNG, JPEG, CSV)
            </label>
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.docx,.xlsx,.png,.jpg,.jpeg,.csv"
              onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              className="block w-full text-xs text-slate-600 file:mr-3 file:rounded-md file:border-0 file:bg-slate-900 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-white hover:file:bg-slate-800"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Document Type (optional)
            </label>
            <select
              className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-xs text-slate-700"
              value={declaredType}
              onChange={(e) => setDeclaredType(e.target.value)}
            >
              <option value="">Auto-classify</option>
              <option value="commercial_invoice">Commercial Invoice</option>
              <option value="packing_list">Packing List</option>
              <option value="bill_of_lading">Bill of Lading</option>
              <option value="purchase_order">Purchase Order</option>
              <option value="shipping_instructions">Shipping Instructions</option>
              <option value="delivery_order">Delivery Order</option>
              <option value="supporting_document">Supporting Document</option>
            </select>
          </div>
          <Button type="submit" variant="secondary" disabled={!selectedFile || uploadMutation.isPending}>
            <Upload className="h-4 w-4" />
            {uploadMutation.isPending ? 'Uploading & Extracting...' : 'Upload & Extract'}
          </Button>
          {uploadError ? (
            <p className="w-full text-xs text-rose-700">{uploadError}</p>
          ) : null}
        </form>

        <div className="grid gap-5 lg:grid-cols-5">
          <div className="space-y-2 lg:col-span-2">
            {docsQuery.isLoading ? (
              <p className="text-xs text-slate-500">Loading documents...</p>
            ) : docsQuery.isError ? (
              <p className="text-xs text-rose-700">Failed to load shipment documents.</p>
            ) : !docsQuery.data?.length ? (
              <p className="text-xs text-slate-500">No documents linked to this shipment yet.</p>
            ) : (
              docsQuery.data.map((doc) => (
                <button
                  key={doc.id}
                  type="button"
                  onClick={() => setSelectedDocId(doc.id)}
                  className={`w-full rounded-lg border p-3 text-left transition-colors ${
                    selectedDocId === doc.id
                      ? 'border-indigo-500 bg-indigo-50/50'
                      : 'border-slate-200 bg-white hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 truncate text-xs font-semibold text-slate-900">
                      <FileText className="h-3.5 w-3.5 shrink-0 text-slate-500" />
                      {doc.original_filename}
                    </span>
                    <div className="flex items-center gap-1">
                      {doc.scan_status && doc.scan_status !== 'not_scanned' ? (
                        <Badge
                          tone={
                            doc.scan_status === 'clean'
                              ? 'success'
                              : doc.scan_status === 'quarantined'
                                ? 'danger'
                                : 'warning'
                          }
                        >
                          AV: {doc.scan_status}
                        </Badge>
                      ) : null}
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
                    </div>
                  </div>
                  <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-500">
                    <span>{doc.document_type.replace(/_/g, ' ')}</span>
                    <span>{formatDateTime(doc.created_at)}</span>
                  </div>
                  {doc.processing_error ? (
                    <p className="mt-1 text-[11px] text-rose-600">{doc.processing_error}</p>
                  ) : null}
                </button>
              ))
            )}
          </div>

          <div className="lg:col-span-3">
            {!selectedDocId ? (
              <div className="rounded-lg border border-dashed border-slate-200 p-6 text-center text-xs text-slate-500">
                Select a document to inspect extracted fields, provenance, and confidence.
              </div>
            ) : docDetailQuery.isLoading ? (
              <p className="text-xs text-slate-500">Loading extracted fields...</p>
            ) : docDetailQuery.isError ? (
              <p className="text-xs text-rose-700">Failed to load document details.</p>
            ) : docDetailQuery.data ? (
              <div className="space-y-3 rounded-lg border border-slate-200 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      {docDetailQuery.data.original_filename}
                    </p>
                    <p className="text-[11px] text-slate-500">
                      SHA-256: {docDetailQuery.data.checksum.slice(0, 16)}...
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={downloadMutation.isPending}
                      onClick={() =>
                        downloadMutation.mutate({
                          docId: docDetailQuery.data!.id,
                          filename: docDetailQuery.data!.original_filename,
                        })
                      }
                    >
                      <Download className="h-3.5 w-3.5" />
                      {downloadMutation.isPending ? 'Downloading...' : 'Download'}
                    </Button>
                    {canReview ? (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={reprocessMutation.isPending}
                        onClick={() => reprocessMutation.mutate(docDetailQuery.data!.id)}
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        Re-process
                      </Button>
                    ) : null}
                  </div>
                </div>
                {actionError ? (
                  <p className="rounded-md border border-rose-200 bg-rose-50 p-2 text-xs text-rose-700">
                    {actionError}
                  </p>
                ) : null}

                {!docDetailQuery.data.extracted_fields.length ? (
                  <p className="text-xs text-slate-500">
                    No structured fields extracted.{docDetailQuery.data.processing_error ? ` Error: ${docDetailQuery.data.processing_error}` : ''}
                  </p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {docDetailQuery.data.extracted_fields.map((field) => (
                      <div key={field.id} className="py-2.5 first:pt-0 last:pb-0">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-slate-800">
                            {field.field_name}
                          </span>
                          <div className="flex items-center gap-1.5">
                            <Badge tone={field.confidence >= 0.8 ? 'success' : 'warning'}>
                              {Math.round(field.confidence * 100)}% conf
                            </Badge>
                            <Badge tone={field.review_status === 'confirmed' || field.review_status === 'corrected' ? 'info' : 'neutral'}>
                              {field.review_status.replace(/_/g, ' ')}
                            </Badge>
                          </div>
                        </div>

                        {editingFieldId === field.id ? (
                          <div className="mt-2 flex items-center gap-2">
                            <Input
                              value={editValue}
                              onChange={(e) => setEditValue(e.target.value)}
                              className="h-8 text-xs"
                            />
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() =>
                                reviewMutation.mutate({
                                  documentId: docDetailQuery.data!.id,
                                  fieldId: field.id,
                                  extracted_value: editValue,
                                  review_status: 'corrected',
                                })
                              }
                            >
                              Save
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => setEditingFieldId(null)}
                            >
                              Cancel
                            </Button>
                          </div>
                        ) : (
                          <div className="mt-1 flex items-center justify-between gap-2">
                            <div className="text-xs text-slate-700">
                              <span className="font-medium">{field.extracted_value ?? '—'}</span>
                              {field.normalized_value && field.normalized_value !== field.extracted_value ? (
                                <span className="ml-2 text-slate-400">
                                  (norm: {field.normalized_value})
                                </span>
                              ) : null}
                            </div>
                            {canReview ? (
                              <div className="flex items-center gap-1">
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  onClick={() =>
                                    reviewMutation.mutate({
                                      documentId: docDetailQuery.data!.id,
                                      fieldId: field.id,
                                      review_status: 'confirmed',
                                    })
                                  }
                                >
                                  <Check className="h-3.5 w-3.5" />
                                  Confirm
                                </Button>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  onClick={() => startEditField(field)}
                                >
                                  Edit
                                </Button>
                              </div>
                            ) : null}
                          </div>
                        )}
                        {field.source_text ? (
                          <p className="mt-1 text-[11px] text-slate-400">
                            Page {field.page_number ?? 1}: &ldquo;{field.source_text}&rdquo;
                          </p>
                        ) : null}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : null}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
