import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, ChevronLeft, ChevronRight, Trash2 } from 'lucide-react'
import { api, resolveFileUrl } from '../api/client'
import { InvoiceViewer } from '../components/InvoiceViewer'
import { StatusPill, ValidationBadgeList } from '../components/ValidationBadge'
import { formatINR, getPreviousFilingMonth, getRecentMonths } from '../utils/format'
import type { ReviewInvoiceOut } from '../types'

interface EditableForm {
  supplier_name: string
  supplier_gstin: string
  invoice_no: string
  invoice_date: string
  hsn_sac: string
  taxable_value: string
  cgst: string
  sgst: string
  igst: string
  grand_total: string
}

function toForm(inv: ReviewInvoiceOut): EditableForm {
  return {
    supplier_name: inv.supplier_name || '',
    supplier_gstin: inv.supplier_gstin || '',
    invoice_no: inv.invoice_no || '',
    invoice_date: inv.invoice_date || '',
    hsn_sac: inv.hsn_sac || '',
    taxable_value: String(inv.taxable_value ?? '0.00'),
    cgst: String(inv.cgst ?? '0.00'),
    sgst: String(inv.sgst ?? '0.00'),
    igst: String(inv.igst ?? '0.00'),
    grand_total: String(inv.grand_total ?? '0.00'),
  }
}

export function ReviewWorkbenchPage() {
  const qc = useQueryClient()
  const [searchParams, setSearchParams] = useSearchParams()
  const month = searchParams.get('month') || getPreviousFilingMonth()
  const clientId = searchParams.get('client_id') || ''
  const statusFilter = searchParams.get('status') || ''

  const [activeIndex, setActiveIndex] = useState(0)
  const [form, setForm] = useState<EditableForm | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const { data: clients = [] } = useQuery({ queryKey: ['clients'], queryFn: api.listClients })
  const { data: queue, isLoading } = useQuery({
    queryKey: ['review-queue', month, clientId, statusFilter],
    queryFn: () =>
      api.getReviewQueue({
        month,
        client_id: clientId || undefined,
        status: statusFilter || undefined,
      }),
  })

  const items = queue?.items ?? []
  const current = items[activeIndex] ?? null

  useEffect(() => {
    if (items.length === 0) {
      setActiveIndex(0)
      setForm(null)
      return
    }
    const clamped = Math.min(activeIndex, items.length - 1)
    if (clamped !== activeIndex) setActiveIndex(clamped)
    setForm(toForm(items[clamped]))
  }, [items, activeIndex])

  const liveMath = useMemo(() => {
    if (!form) return { computed: 0, printed: 0, diff: 0, ok: true }
    const n = (v: string) => {
      const parsed = parseFloat(v)
      return Number.isFinite(parsed) ? parsed : 0
    }
    const computed = n(form.taxable_value) + n(form.cgst) + n(form.sgst) + n(form.igst)
    const printed = n(form.grand_total)
    const diff = Math.abs(computed - printed)
    return { computed, printed, diff, ok: diff <= 1.0 }
  }, [form])

  const verifyMutation = useMutation({
    mutationFn: () => {
      if (!current || !form) throw new Error('No invoice selected')
      return api.verifyInvoice(current.id, {
        ...form,
        supplier_gstin: form.supplier_gstin.replace(/\s+/g, '').toUpperCase(),
      })
    },
    onSuccess: (updated) => {
      setFeedback(`Verified ${updated.invoice_no || 'invoice'}.`)
      setTimeout(() => setFeedback(null), 2500)
      // When filtered to FLAGGED or EXTRACTED, verifying removes the item from the list
      // so keeping activeIndex naturally lands on the next unverified invoice.
      const removedByFilter = statusFilter === 'FLAGGED' || statusFilter === 'EXTRACTED'
      qc.invalidateQueries({ queryKey: ['review-queue'] })
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
      if (!removedByFilter && activeIndex < items.length - 1) {
        setActiveIndex((i) => i + 1)
      }
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteInvoice(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['review-queue'] })
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
    },
  })

  const handleSkipNext = useCallback(() => {
    if (activeIndex < items.length - 1) setActiveIndex((i) => i + 1)
  }, [activeIndex, items.length])

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && current && form && !verifyMutation.isPending) {
        e.preventDefault()
        verifyMutation.mutate()
      } else if (e.altKey && e.key === 'ArrowRight') {
        e.preventDefault()
        handleSkipNext()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [current, form, verifyMutation, handleSkipNext])

  const updateFilter = (key: string, value: string) => {
    const next = new URLSearchParams(searchParams)
    if (value) next.set(key, value)
    else next.delete(key)
    setActiveIndex(0)
    setSearchParams(next)
  }

  return (
    <div className="space-y-4">
      {/* Filter Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={month}
            onChange={(e) => updateFilter('month', e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium focus:border-brand focus:outline-none"
          >
            {getRecentMonths(12).map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>

          <select
            value={clientId}
            onChange={(e) => updateFilter('client_id', e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-brand focus:outline-none"
          >
            <option value="">All Clients</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.business_name}
              </option>
            ))}
          </select>

          <select
            value={statusFilter}
            onChange={(e) => updateFilter('status', e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-brand focus:outline-none"
          >
            <option value="">All Statuses</option>
            <option value="FLAGGED">Flagged Only</option>
            <option value="EXTRACTED">Extracted (Unverified)</option>
            <option value="VERIFIED">Verified</option>
          </select>
        </div>

        <div className="flex items-center gap-2 text-xs text-slate-600">
          {items.length > 0 && (
            <>
              <span className="font-semibold">
                {activeIndex + 1} / {items.length}
              </span>
              <button
                type="button"
                disabled={activeIndex === 0}
                onClick={() => setActiveIndex((i) => Math.max(0, i - 1))}
                className="rounded border border-slate-200 p-1 hover:bg-slate-100 disabled:opacity-40"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <button
                type="button"
                disabled={activeIndex >= items.length - 1}
                onClick={handleSkipNext}
                className="rounded border border-slate-200 p-1 hover:bg-slate-100 disabled:opacity-40"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </>
          )}
        </div>
      </div>

      {feedback && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs font-medium text-emerald-700">
          {feedback}
        </div>
      )}

      {isLoading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-12 text-center text-sm text-slate-500">
          Loading review queue...
        </div>
      ) : !current || !form ? (
        <div className="rounded-xl border border-slate-200 bg-white p-12 text-center">
          <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-500" />
          <h2 className="mt-3 text-base font-semibold text-slate-900">Queue is clear</h2>
          <p className="mt-1 text-sm text-slate-500">No invoices match your current filters for {month}.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:h-[calc(100vh-14rem)] lg:grid-cols-12">
          {/* Left Pane (55% ≈ 7/12): Document Viewer */}
          <div className="h-[520px] lg:col-span-7 lg:h-full">
            <InvoiceViewer
              url={resolveFileUrl(current.presigned_url)}
              mimeType={current.mime_type}
              filename={current.original_filename}
            />
          </div>

          {/* Right Pane (45% ≈ 5/12): Editable GST Form */}
          <div className="flex flex-col overflow-auto rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                  {current.client_name} · {current.source.toUpperCase()}
                </div>
                <div className="mt-1 flex items-center gap-2">
                  <StatusPill status={current.document_status} />
                  {current.confidence_score != null && (
                    <span className="text-xs text-slate-500">
                      Conf: {(current.confidence_score * 100).toFixed(0)}%
                    </span>
                  )}
                </div>
              </div>

              <button
                type="button"
                disabled={deleteMutation.isPending}
                onClick={() => {
                  if (confirm('Delete this invoice upload permanently?')) {
                    deleteMutation.mutate(current.id)
                  }
                }}
                className="rounded-lg border border-rose-200 p-2 text-rose-600 hover:bg-rose-50 disabled:opacity-50"
                title="Delete accidental / non-invoice upload"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-3">
              <ValidationBadgeList flags={current.validation_flags} isVerified={current.is_verified} />
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault()
                verifyMutation.mutate()
              }}
              className="mt-4 flex flex-1 flex-col gap-3"
            >
              <Field
                label="Supplier Name"
                value={form.supplier_name}
                onChange={(v) => setForm({ ...form, supplier_name: v })}
              />
              <Field
                label="Supplier GSTIN (15-char)"
                value={form.supplier_gstin}
                mono
                maxLength={15}
                onChange={(v) => setForm({ ...form, supplier_gstin: v.replace(/\s+/g, '').toUpperCase() })}
              />
              <div className="grid grid-cols-2 gap-3">
                <Field
                  label="Invoice No"
                  value={form.invoice_no}
                  onChange={(v) => setForm({ ...form, invoice_no: v })}
                />
                <Field
                  label="Invoice Date (YYYY-MM-DD)"
                  value={form.invoice_date}
                  onChange={(v) => setForm({ ...form, invoice_date: v })}
                />
              </div>
              <Field
                label="HSN / SAC"
                value={form.hsn_sac}
                onChange={(v) => setForm({ ...form, hsn_sac: v })}
              />

              <div className="grid grid-cols-2 gap-3 pt-1">
                <NumField
                  label="Taxable Value (₹)"
                  value={form.taxable_value}
                  onChange={(v) => setForm({ ...form, taxable_value: v })}
                />
                <NumField
                  label="Grand Total (₹)"
                  value={form.grand_total}
                  highlight={!liveMath.ok}
                  onChange={(v) => setForm({ ...form, grand_total: v })}
                />
                <NumField label="CGST (₹)" value={form.cgst} onChange={(v) => setForm({ ...form, cgst: v })} />
                <NumField label="SGST (₹)" value={form.sgst} onChange={(v) => setForm({ ...form, sgst: v })} />
                <NumField label="IGST (₹)" value={form.igst} onChange={(v) => setForm({ ...form, igst: v })} />
              </div>

              {/* Live Client-Side Math Verification Strip */}
              <div
                className={`rounded-lg border px-3 py-2 text-xs ${
                  liveMath.ok
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                    : 'border-amber-300 bg-amber-50 text-amber-900'
                }`}
              >
                <div className="flex items-center justify-between font-medium">
                  <span>Computed Sum: {formatINR(liveMath.computed)}</span>
                  <span>Printed: {formatINR(liveMath.printed)}</span>
                </div>
                {!liveMath.ok && (
                  <div className="mt-0.5 font-semibold">Mismatch: {formatINR(liveMath.diff)} (tolerance ₹1.00)</div>
                )}
              </div>

              {(verifyMutation.isError || deleteMutation.isError) && (
                <div className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">
                  {verifyMutation.error instanceof Error
                    ? verifyMutation.error.message
                    : deleteMutation.error instanceof Error
                      ? deleteMutation.error.message
                      : 'Action failed'}
                </div>
              )}

              <div className="mt-auto flex items-center justify-between gap-2 pt-3">
                <span className="text-[11px] text-slate-400">
                  Shortcuts: <kbd className="rounded border px-1">Ctrl+Enter</kbd> verify ·{' '}
                  <kbd className="rounded border px-1">Alt+→</kbd> skip
                </span>
                <button
                  type="submit"
                  disabled={verifyMutation.isPending}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-emerald-700 disabled:opacity-60"
                >
                  <CheckCircle2 className="h-4 w-4" />
                  {verifyMutation.isPending ? 'Saving...' : 'Verify & Next'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}

function Field({
  label,
  value,
  onChange,
  mono,
  maxLength,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  mono?: boolean
  maxLength?: number
}) {
  return (
    <div>
      <label className="mb-1 block text-xs font-semibold text-slate-600">{label}</label>
      <input
        value={value}
        maxLength={maxLength}
        onChange={(e) => onChange(e.target.value)}
        className={`w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-brand focus:outline-none ${
          mono ? 'font-mono uppercase' : ''
        }`}
      />
    </div>
  )
}

function NumField({
  label,
  value,
  onChange,
  highlight,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  highlight?: boolean
}) {
  return (
    <div>
      <label className="mb-1 block text-xs font-semibold text-slate-600">{label}</label>
      <input
        type="number"
        step="0.01"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={`w-full rounded-lg border px-3 py-1.5 text-right font-mono text-sm focus:outline-none ${
          highlight
            ? 'border-amber-400 bg-amber-50 focus:border-amber-500'
            : 'border-slate-300 focus:border-brand'
        }`}
      />
    </div>
  )
}
