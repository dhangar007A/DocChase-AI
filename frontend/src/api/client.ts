import type {
  BulkImportResult,
  ChaseTriggerResponse,
  ClientOut,
  DashboardSummaryOut,
  MagicLinkInfoOut,
  MagicUploadResponse,
  ReviewInvoiceOut,
  ReviewQueueResponse,
  TokenResponse,
  UserOut,
} from '../types'

const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '')

export function resolveFileUrl(url: string): string {
  if (!url || /^https?:\/\//i.test(url)) return url
  return `${API_BASE}${url.startsWith('/') ? '' : '/'}${url}`
}

const TOKEN_KEY = 'docchase_token'
const FIRM_KEY = 'docchase_firm_name'
const USER_KEY = 'docchase_user_name'

export function getAuthToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setAuthSession(data: TokenResponse): void {
  localStorage.setItem(TOKEN_KEY, data.access_token)
  localStorage.setItem(FIRM_KEY, data.firm.firm_name)
  localStorage.setItem(USER_KEY, data.user.full_name)
}

export function clearAuthSession(): void {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(FIRM_KEY)
  localStorage.removeItem(USER_KEY)
}

export function getStoredFirmName(): string {
  return localStorage.getItem(FIRM_KEY) || 'DocChase AI'
}

export function getStoredUserName(): string {
  return localStorage.getItem(USER_KEY) || ''
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  const token = getAuthToken()
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const resp = await fetch(`${API_BASE}${path}`, { ...init, headers })

  if (resp.status === 401 && !path.startsWith('/api/auth/login') && !path.startsWith('/api/auth/register')) {
    clearAuthSession()
    if (!window.location.pathname.startsWith('/upload/')) {
      window.location.href = '/login'
    }
    throw new Error('Unauthorized')
  }

  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`
    try {
      const errBody = await resp.json()
      if (errBody?.detail) {
        detail = typeof errBody.detail === 'string' ? errBody.detail : JSON.stringify(errBody.detail)
      }
    } catch {
      // ignore non-JSON error bodies
    }
    throw new Error(detail)
  }

  if (resp.status === 204) {
    return undefined as T
  }
  return resp.json() as Promise<T>
}

export const api = {
  // Auth
  login: (email: string, password: string) =>
    request<TokenResponse>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  register: (payload: { firm_name: string; full_name: string; email: string; password: string }) =>
    request<TokenResponse>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  me: () => request<UserOut>('/api/auth/me'),

  // Dashboard & Review
  getDashboardSummary: (month: string) =>
    request<DashboardSummaryOut>(`/api/dashboard/summary?month=${encodeURIComponent(month)}`),
  getReviewQueue: (params: { month?: string; client_id?: string; status?: string }) => {
    const qs = new URLSearchParams()
    if (params.month) qs.set('month', params.month)
    if (params.client_id) qs.set('client_id', params.client_id)
    if (params.status) qs.set('status', params.status)
    return request<ReviewQueueResponse>(`/api/review-queue?${qs.toString()}`)
  },
  verifyInvoice: (invoiceId: string, payload: Record<string, unknown>) =>
    request<ReviewInvoiceOut>(`/api/invoices/${invoiceId}/verify`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteInvoice: (invoiceId: string) =>
    request<void>(`/api/invoices/${invoiceId}`, { method: 'DELETE' }),

  // Clients
  listClients: () => request<ClientOut[]>('/api/clients'),
  createClient: (payload: {
    business_name: string
    gstin?: string
    contact_name?: string
    contact_phone?: string
    filing_cycle: 'monthly' | 'quarterly'
    chase_enabled: boolean
  }) =>
    request<ClientOut>('/api/clients', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateClient: (clientId: string, payload: Record<string, unknown>) =>
    request<ClientOut>(`/api/clients/${clientId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  rotateMagicLink: (clientId: string) =>
    request<ClientOut>(`/api/clients/${clientId}/rotate-magic-link`, { method: 'POST' }),
  deleteClient: (clientId: string) =>
    request<void>(`/api/clients/${clientId}`, { method: 'DELETE' }),
  importClientsCsv: (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return request<BulkImportResult>('/api/clients/import-csv', { method: 'POST', body: fd })
  },

  // Chase
  triggerChase: (payload: { filing_month: string; reminder_day: 1 | 5 | 8; client_ids?: string[] }) =>
    request<ChaseTriggerResponse>('/api/chase/trigger', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Magic Upload (public, no JWT)
  getMagicInfo: (token: string) => request<MagicLinkInfoOut>(`/api/intake/magic/${encodeURIComponent(token)}`),
  uploadMagicFiles: (token: string, filingMonth: string, files: File[]) => {
    const fd = new FormData()
    fd.append('filing_month', filingMonth)
    files.forEach((f) => fd.append('files', f))
    return request<MagicUploadResponse>(`/api/intake/magic/${encodeURIComponent(token)}`, {
      method: 'POST',
      body: fd,
    })
  },

  // Export (downloads file with auth header)
  downloadExport: async (
    clientId: string,
    clientName: string,
    month: string,
    format: 'xlsx' | 'tally_xml',
    verifiedOnly = false,
  ) => {
    const token = getAuthToken()
    const qs = new URLSearchParams({
      month,
      format,
      verified_only: String(verifiedOnly),
    })
    const resp = await fetch(`${API_BASE}/api/clients/${clientId}/export?${qs.toString()}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!resp.ok) {
      throw new Error(`Export failed (${resp.status})`)
    }
    const blob = await resp.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    const ext = format === 'xlsx' ? 'xlsx' : 'xml'
    const safeName = clientName.replace(/[^A-Za-z0-9]+/g, '_')
    a.download = `DocChase_${safeName}_${month}.${ext}`
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
  },
}
