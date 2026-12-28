import { useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { CheckCircle2, FileCheck2, Sparkles, UploadCloud, X } from 'lucide-react'
import { api } from '../api/client'
import { StatusPill } from '../components/ValidationBadge'
import { getPreviousFilingMonth, getRecentMonths } from '../utils/format'
import type { MagicUploadResponse } from '../types'

async function generateSampleInvoiceFile(kind: 'clean' | 'mismatch' | 'badgstin'): Promise<File> {
  const canvas = document.createElement('canvas')
  canvas.width = 900
  canvas.height = 620
  const ctx = canvas.getContext('2d')!

  ctx.fillStyle = '#ffffff'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.fillStyle = '#1E3A8A'
  ctx.fillRect(0, 0, canvas.width, 82)

  ctx.fillStyle = '#ffffff'
  ctx.font = 'bold 28px sans-serif'
  ctx.fillText('TAX INVOICE (DEMO SAMPLE)', 36, 50)

  const supplier =
    kind === 'mismatch'
      ? 'Bharat Steel Works'
      : kind === 'badgstin'
        ? 'Metro Packaging Co'
        : 'Apex Industrial Supplies Pvt Ltd'
  const gstin = kind === 'badgstin' ? '27AABCU9603R1Z0' : '27AABCU9603R1ZM'
  const total = kind === 'mismatch' ? '11,850.00' : kind === 'badgstin' ? '2,360.00' : '11,800.00'
  const taxable = kind === 'badgstin' ? '2,000.00' : '10,000.00'
  const tax = kind === 'badgstin' ? '180.00' : '900.00'

  ctx.fillStyle = '#0f172a'
  ctx.font = 'bold 22px sans-serif'
  ctx.fillText(supplier, 36, 132)
  ctx.font = '16px monospace'
  ctx.fillStyle = '#475569'
  ctx.fillText(`GSTIN: ${gstin}`, 36, 162)
  ctx.fillText(`Invoice Date: 2026-12-14`, 36, 190)

  ctx.strokeStyle = '#cbd5e1'
  ctx.strokeRect(36, 230, 828, 250)
  ctx.fillStyle = '#f1f5f9'
  ctx.fillRect(36, 230, 828, 46)

  ctx.fillStyle = '#0f172a'
  ctx.font = 'bold 16px sans-serif'
  ctx.fillText('Description', 56, 260)
  ctx.fillText('Amount (INR)', 700, 260)

  const rows: [string, string][] = [
    ['Taxable Value', `₹ ${taxable}`],
    ['CGST (9%)', `₹ ${tax}`],
    ['SGST (9%)', `₹ ${tax}`],
    ['IGST (0%)', '₹ 0.00'],
  ]
  ctx.font = '16px monospace'
  rows.forEach(([label, val], idx) => {
    const y = 315 + idx * 40
    ctx.fillStyle = '#334155'
    ctx.fillText(label, 56, y)
    ctx.fillText(val, 700, y)
  })

  ctx.fillStyle = kind === 'mismatch' ? '#FEF3C7' : '#E0E7FF'
  ctx.fillRect(36, 505, 828, 60)
  ctx.fillStyle = '#0f172a'
  ctx.font = 'bold 22px monospace'
  ctx.fillText('GRAND TOTAL', 56, 543)
  ctx.fillText(`₹ ${total}`, 680, 543)

  const blob = await new Promise<Blob>((resolve) => canvas.toBlob((b) => resolve(b!), 'image/png'))
  const suffix = Math.random().toString(36).slice(2, 6)
  const filename =
    kind === 'mismatch'
      ? `sample_mismatch_${suffix}.png`
      : kind === 'badgstin'
        ? `sample_badgstin_${suffix}.png`
        : `sample_clean_${suffix}.png`
  return new File([blob], filename, { type: 'image/png' })
}

export function MagicUploadPage() {
  const { magicToken = '' } = useParams()
  const inputRef = useRef<HTMLInputElement | null>(null)
  const [month, setMonth] = useState(getPreviousFilingMonth())
  const [selectedFiles, setSelectedFiles] = useState<File[]>([])
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [response, setResponse] = useState<MagicUploadResponse | null>(null)

  const { data: info, isLoading, isError } = useQuery({
    queryKey: ['magic-info', magicToken],
    queryFn: () => api.getMagicInfo(magicToken),
    enabled: Boolean(magicToken),
    retry: false,
  })

  const addFiles = (files: FileList | null) => {
    if (!files) return
    const incoming = Array.from(files)
    const combined = [...selectedFiles, ...incoming]
    if (combined.length > 20) {
      setError('Maximum 20 files allowed per batch. Extra files were ignored.')
    } else {
      setError(null)
    }
    setSelectedFiles(combined.slice(0, 20))
  }

  const addSample = async (kind: 'clean' | 'mismatch' | 'badgstin') => {
    if (selectedFiles.length >= 20) {
      setError('Maximum 20 files allowed per batch.')
      return
    }
    const file = await generateSampleInvoiceFile(kind)
    setError(null)
    setSelectedFiles((prev) => [...prev, file])
  }

  const handleUpload = async () => {
    if (selectedFiles.length === 0) return
    setError(null)
    setUploading(true)
    try {
      const res = await api.uploadMagicFiles(magicToken, month, selectedFiles)
      setResponse(res)
      setSelectedFiles([])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed')
    } finally {
      setUploading(false)
    }
  }

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
        Loading upload portal...
      </div>
    )
  }

  if (isError || !info) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4">
        <div className="max-w-md rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm">
          <h1 className="text-lg font-bold text-slate-900">Invalid or Expired Upload Link</h1>
          <p className="mt-2 text-sm text-slate-500">Please contact your CA firm for an updated upload link.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50/40 to-indigo-50 px-4 py-10">
      <div className="mx-auto max-w-2xl space-y-6">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand text-white">
              <FileCheck2 className="h-5 w-5" />
            </div>
            <div>
              <div className="text-xs font-semibold uppercase tracking-wide text-brand">{info.firm_name}</div>
              <h1 className="text-xl font-bold text-slate-900">Upload Invoices — {info.client_name}</h1>
            </div>
          </div>

          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-50 p-3">
            <div className="text-xs text-slate-600">
              {info.client_gstin ? (
                <span className="font-mono font-semibold">GSTIN: {info.client_gstin}</span>
              ) : (
                'No login required.'
              )}
            </div>
            <div className="flex items-center gap-2">
              <label className="text-xs font-semibold text-slate-600">Filing Month:</label>
              <select
                value={month}
                onChange={(e) => setMonth(e.target.value)}
                className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-sm font-medium focus:border-brand focus:outline-none"
              >
                {getRecentMonths(12).map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div
            onDragOver={(e) => {
              e.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragging(false)
              addFiles(e.dataTransfer.files)
            }}
            onClick={() => inputRef.current?.click()}
            className={`mt-5 flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-10 text-center transition ${
              dragging ? 'border-brand bg-blue-50' : 'border-slate-300 hover:border-brand/60 hover:bg-slate-50'
            }`}
          >
            <UploadCloud className="h-10 w-10 text-brand" />
            <p className="mt-3 text-sm font-semibold text-slate-800">Drag & drop invoice photos or PDFs here</p>
            <p className="mt-1 text-xs text-slate-500">PDF, JPG, PNG, or WebP · up to 15 MB each · max 20 files per batch</p>
            <input
              ref={inputRef}
              type="file"
              multiple
              accept=".pdf,.jpg,.jpeg,.png,.webp"
              className="hidden"
              onChange={(e) => {
                addFiles(e.target.files)
                e.target.value = ''
              }}
            />
          </div>

          {/* Demo Sample Generators for easy evaluation */}
          <div className="mt-4 flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2">
            <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-600">
              <Sparkles className="h-3.5 w-3.5 text-brand" /> Try demo sample:
            </span>
            <button
              type="button"
              onClick={() => addSample('clean')}
              className="rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 hover:bg-emerald-100"
            >
              + Clean Bill
            </button>
            <button
              type="button"
              onClick={() => addSample('mismatch')}
              className="rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 hover:bg-amber-100"
            >
              + ₹50 Mismatch
            </button>
            <button
              type="button"
              onClick={() => addSample('badgstin')}
              className="rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-100"
            >
              + Invalid GSTIN
            </button>
          </div>

          {error && <p className="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{error}</p>}

          {selectedFiles.length > 0 && (
            <div className="mt-5 space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Selected ({selectedFiles.length})
              </div>
              <ul className="max-h-40 divide-y divide-slate-100 overflow-auto rounded-lg border border-slate-200">
                {selectedFiles.map((f, idx) => (
                  <li key={`${f.name}-${idx}`} className="flex items-center justify-between px-3 py-2 text-xs">
                    <span className="truncate pr-3 font-medium text-slate-700">{f.name}</span>
                    <div className="flex shrink-0 items-center gap-2">
                      <span className="text-slate-400">{(f.size / 1024).toFixed(0)} KB</span>
                      <button
                        type="button"
                        onClick={() => setSelectedFiles((prev) => prev.filter((_, i) => i !== idx))}
                        className="rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                        aria-label={`Remove ${f.name}`}
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </li>
                ))}
              </ul>

              <button
                type="button"
                disabled={uploading}
                onClick={handleUpload}
                className="w-full rounded-lg bg-brand py-2.5 text-sm font-semibold text-white hover:bg-brand-dark disabled:opacity-60"
              >
                {uploading ? 'Uploading & Processing...' : `Upload ${selectedFiles.length} File(s)`}
              </button>
            </div>
          )}
        </div>

        {response && (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex items-center gap-2 text-emerald-700">
              <CheckCircle2 className="h-5 w-5" />
              <h2 className="text-sm font-bold">
                Batch Complete — {response.accepted_count} received, {response.duplicate_count} duplicate skipped,{' '}
                {response.rejected_count} unsupported
              </h2>
            </div>
            <ul className="mt-4 divide-y divide-slate-100">
              {response.results.map((r, i) => (
                <li key={`${r.filename}-${i}`} className="flex items-center justify-between py-2.5 text-sm">
                  <div className="min-w-0 pr-3">
                    <div className="truncate font-medium text-slate-800">{r.filename}</div>
                    {r.validation_flags.length > 0 && (
                      <div className="mt-0.5 text-xs text-amber-700">{r.validation_flags.join(', ')}</div>
                    )}
                    {r.detail && <div className="text-xs text-slate-500">{r.detail}</div>}
                  </div>
                  <StatusPill status={r.status} />
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  )
}
