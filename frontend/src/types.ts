export interface UserOut {
  id: string
  firm_id: string
  full_name: string
  email: string
  role: string
  is_active: boolean
  created_at: string
}

export interface FirmOut {
  id: string
  firm_name: string
  ca_email: string
  plan_tier: string
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  user: UserOut
  firm: FirmOut
}

export interface ClientOut {
  id: string
  firm_id: string
  business_name: string
  gstin: string | null
  contact_name: string | null
  contact_phone: string | null
  filing_cycle: 'monthly' | 'quarterly'
  magic_token: string
  chase_enabled: boolean
  created_at: string
}

export interface ClientFilingRowOut {
  client_id: string
  business_name: string
  gstin: string | null
  contact_phone: string | null
  magic_token: string
  chase_enabled: boolean
  uploaded_count: number
  flagged_count: number
  verified_count: number
  pending_count: number
  last_chase_sent_at: string | null
}

export interface DashboardSummaryOut {
  filing_month: string
  total_clients: number
  clients_with_uploads: number
  clients_uploaded_pct: number
  pending_review_count: number
  verified_count: number
  clients: ClientFilingRowOut[]
}

export interface ReviewInvoiceOut {
  id: string
  document_id: string
  client_id: string
  client_name: string
  filing_month: string
  original_filename: string
  mime_type: string
  source: string
  document_status: string
  confidence_score: number | null
  presigned_url: string
  supplier_name: string | null
  supplier_gstin: string | null
  invoice_no: string | null
  invoice_date: string | null
  hsn_sac: string | null
  taxable_value: string | number
  cgst: string | number
  sgst: string | number
  igst: string | number
  grand_total: string | number
  validation_flags: string[]
  is_verified: boolean
  verified_by: string | null
  verified_at: string | null
  uploaded_at: string
}

export interface ReviewQueueResponse {
  total: number
  limit: number
  offset: number
  items: ReviewInvoiceOut[]
}

export interface MagicLinkInfoOut {
  firm_name: string
  client_name: string
  client_gstin: string | null
  filing_cycle: string
}

export interface MagicUploadFileResult {
  filename: string
  document_id: string | null
  invoice_id: string | null
  status: string
  validation_flags: string[]
  detail: string | null
}

export interface MagicUploadResponse {
  filing_month: string
  client_name: string
  accepted_count: number
  duplicate_count: number
  rejected_count: number
  results: MagicUploadFileResult[]
}

export interface ChaseTriggerResponse {
  filing_month: string
  reminder_day: number
  sent_count: number
  skipped_uploaded: number
  skipped_already_chased: number
  sent_client_ids: string[]
}

export interface BulkImportResult {
  created_count: number
  skipped_count: number
  errors: string[]
  clients: ClientOut[]
}
