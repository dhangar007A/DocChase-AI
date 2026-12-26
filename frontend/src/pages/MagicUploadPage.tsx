import { useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { CheckCircle2, FileCheck2, UploadCloud } from 'lucide-react'
import { api } from '../api/client'
import { StatusPill } from '../components/ValidationBadge'
import { getPreviousFilingMonth, getRecentMonths } from '../utils/format'
import type { MagicUploadResponse } from '../types'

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
    const next = [...selectedFiles, ...Array.from(files)].slice(0, 20)
    setSelectedFiles(next)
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
              {info.client_gstin ? <span className="font-mono font-semibold">GSTIN: {info.client_gstin}</span> : 'No login required.'}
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

          {selectedFiles.length > 0 && (
            <div className="mt-5 space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Selected ({selectedFiles.length})
              </div>
              <ul className="max-h-40 divide-y divide-slate-100 overflow-auto rounded-lg border border-slate-200">
                {selectedFiles.map((f, idx) => (
                  <li key={`${f.name}-${idx}`} className="flex items-center justify-between px-3 py-2 text-xs">
                    <span className="truncate pr-3 font-medium text-slate-700">{f.name}</span>
                    <span className="shrink-0 text-slate-400">{(f.size / 1024).toFixed(0)} KB</span>
                  </li>
                ))}
              </ul>

              {error && <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{error}</p>}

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
