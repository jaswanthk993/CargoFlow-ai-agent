export type DocumentType =
  | 'commercial_invoice'
  | 'packing_list'
  | 'bill_of_lading'
  | 'purchase_order'
  | 'shipping_instructions'
  | 'delivery_order'
  | 'supporting_document'
  | 'unknown';

export interface ExtractedField {
  id: string;
  document_id: string;
  field_name: string;
  extracted_value: string | null;
  normalized_value: string | null;
  confidence: number;
  page_number: number | null;
  source_text: string | null;
  review_status: string;
  reviewed_by: string | null;
  created_at: string;
}

export interface DocumentItem {
  id: string;
  shipment_id: string;
  organization_id: string;
  document_type: DocumentType | string;
  original_filename: string;
  mime_type: string;
  file_size: number;
  checksum: string;
  processing_status: string;
  processing_error: string | null;
  scan_status?: string;
  scan_result?: string | null;
  scanned_at?: string | null;
  job_id?: string | null;
  raw_text_excerpt: string | null;
  uploaded_by: string | null;
  created_at: string;
}

export interface DocumentDetail extends DocumentItem {
  extracted_fields: ExtractedField[];
}

export interface DocumentListResponse {
  items: DocumentItem[];
  total: number;
  page: number;
  page_size: number;
}
