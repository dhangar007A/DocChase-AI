import { useState } from 'react'
import { Download, FileSpreadsheet, FileCode2, X } from 'lucide-react'
import { api } from '../api/client'
import { getRecentMonths } from '../utils/format'

interface Props {
  clientId: string
  clientName: string
  defaultMonth: string
  onClose: () => void
}

export function ExportModal({ clientId, clientName, defaultMonth, onClose }: Props) {
  const [month, setMonth] = useState(defaultMonth)
  const [verifiedOnly, setVerifiedOnly] = useState(false)
  const [loading, setLoading] = useState<'xlsx' | 'tally_xml' | null>(null)
  const [error, setError] = useState<string | null>(null)

  const handleDownload = async (format: 'xlsx' | 'tally_xml') => {
    setError(null)
    setLoading(format)
    try {
      await api.downloadExport(clientId, clientName, month, format, verifiedOnly)
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed')
    } finally {
      setLoading(null)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
        <div className="flex items-start justify-between">
          <div>
            <h3 className="text-lg font-semibold text-slate-900">Export Invoices</h3>
            <p className="text-sm text-slate-500">{clientName}</p>
          </div>
          <button onClick={onClose} className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mt-5 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
              Filing Month
            </label>
            <select
              value={month}
              onChange={(e) => setMonth(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand focus:outline-none"
            >
              {getRecentMonths(12).map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>

          <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={verifiedOnly}
              onChange={(e) => setVerifiedOnly(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-brand focus:ring-brand"
            />
            Export verified invoices only
          </label>

          {error && <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{error}</p>}

          <div className="grid grid-cols-1 gap-2.5 pt-2">
            <button
              type="button"
              disabled={loading !== null}
              onClick={() => handleDownload('xlsx')}
              className="flex items-center justify-center gap-2 rounded-lg bg-brand px-4 py-2.5 text-sm font-medium text-white hover:bg-brand-dark disabled:opacity-60"
            >
              <FileSpreadsheet className="h-4 w-4" />
              {loading === 'xlsx' ? 'Generating Excel...' : 'Download Excel (.xlsx)'}
              <Download className="h-3.5 w-3.5 opacity-80" />
            </button>
            <button
              type="button"
              disabled={loading !== null}
              onClick={() => handleDownload('tally_xml')}
              className="flex items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
            >
              <FileCode2 className="h-4 w-4" />
              {loading === 'tally_xml' ? 'Generating XML...' : 'Download Tally Prime XML'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
