import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  BellRing,
  Check,
  CheckCircle2,
  ClipboardCheck,
  Copy,
  Download,
  FileWarning,
  Users,
} from 'lucide-react'
import { api } from '../api/client'
import { ExportModal } from '../components/ExportModal'
import {
  buildMagicUrl,
  copyTextToClipboard,
  getPreviousFilingMonth,
  getRecentMonths,
} from '../utils/format'

export function DashboardPage() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [month, setMonth] = useState(getPreviousFilingMonth())
  const [reminderDay, setReminderDay] = useState<1 | 5 | 8>(1)
  const [copiedId, setCopiedId] = useState<string | null>(null)
  const [exportTarget, setExportTarget] = useState<{ id: string; name: string } | null>(null)
  const [chaseBanner, setChaseBanner] = useState<{ kind: 'info' | 'error'; text: string } | null>(null)

  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard-summary', month],
    queryFn: () => api.getDashboardSummary(month),
  })

  const chaseMutation = useMutation({
    mutationFn: (clientIds?: string[]) =>
      api.triggerChase({ filing_month: month, reminder_day: reminderDay, client_ids: clientIds }),
    onSuccess: (res) => {
      setChaseBanner({
        kind: 'info',
        text: `Day ${res.reminder_day} chase complete: ${res.sent_count} sent, ${res.skipped_uploaded} already uploaded, ${res.skipped_already_chased} already reminded for Day ${res.reminder_day}.`,
      })
      qc.invalidateQueries({ queryKey: ['dashboard-summary', month] })
    },
    onError: (err) => {
      setChaseBanner({
        kind: 'error',
        text: err instanceof Error ? err.message : 'Failed to trigger reminders',
      })
    },
  })

  const copyMagicLink = async (clientId: string, token: string) => {
    const ok = await copyTextToClipboard(buildMagicUrl(token))
    if (ok) {
      setCopiedId(clientId)
      setTimeout(() => setCopiedId(null), 2000)
    } else {
      setChaseBanner({ kind: 'error', text: 'Could not copy link automatically. Open Clients page to copy it.' })
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Filing Dashboard</h1>
          <p className="text-sm text-slate-500">Track client uploads, flagged GST bills, and one-click exports.</p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={month}
            onChange={(e) => setMonth(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 shadow-sm focus:border-brand focus:outline-none"
          >
            {getRecentMonths(12).map((m) => (
              <option key={m} value={m}>
                Filing: {m}
              </option>
            ))}
          </select>

          <select
            value={reminderDay}
            onChange={(e) => setReminderDay(Number(e.target.value) as 1 | 5 | 8)}
            aria-label="Reminder Day"
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm font-medium text-slate-700 shadow-sm focus:border-brand focus:outline-none"
          >
            <option value={1}>Day 1</option>
            <option value={5}>Day 5</option>
            <option value={8}>Day 8</option>
          </select>

          <button
            type="button"
            disabled={chaseMutation.isPending}
            onClick={() => chaseMutation.mutate(undefined)}
            className="flex items-center gap-2 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-dark disabled:opacity-60"
          >
            <BellRing className="h-4 w-4" />
            {chaseMutation.isPending ? 'Sending...' : 'Chase Pending Clients'}
          </button>
        </div>
      </div>

      {chaseBanner && (
        <div
          className={`flex items-center justify-between rounded-lg border px-4 py-2.5 text-sm ${
            chaseBanner.kind === 'error'
              ? 'border-rose-200 bg-rose-50 text-rose-700'
              : 'border-sky-200 bg-sky-50 text-sky-800'
          }`}
        >
          <span>{chaseBanner.text}</span>
          <button onClick={() => setChaseBanner(null)} className="text-xs font-semibold underline">
            Dismiss
          </button>
        </div>
      )}

      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Total Clients"
          value={data?.total_clients ?? '—'}
          icon={<Users className="h-5 w-5 text-brand" />}
          accent="bg-blue-50"
        />
        <KpiCard
          label="Clients Uploaded"
          value={data ? `${data.clients_uploaded_pct}%` : '—'}
          sub={data ? `${data.clients_with_uploads} of ${data.total_clients}` : undefined}
          icon={<Copy className="h-5 w-5 text-sky-600" />}
          accent="bg-sky-50"
        />
        <KpiCard
          label="Pending Review"
          value={data?.pending_review_count ?? '—'}
          icon={<FileWarning className="h-5 w-5 text-amber-600" />}
          accent="bg-amber-50"
        />
        <KpiCard
          label="Verified Invoices"
          value={data?.verified_count ?? '—'}
          icon={<CheckCircle2 className="h-5 w-5 text-emerald-600" />}
          accent="bg-emerald-50"
        />
      </div>

      {/* Client Filing Matrix */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-slate-900">Client Filing Matrix ({month})</h2>
        </div>

        {isLoading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading filing status...</div>
        ) : error ? (
          <div className="p-8 text-center text-sm text-rose-600">Failed to load dashboard summary.</div>
        ) : !data || data.clients.length === 0 ? (
          <div className="p-10 text-center">
            <p className="text-sm text-slate-500">No clients yet. Add your first SMB client to start collecting invoices.</p>
            <button
              onClick={() => navigate('/clients')}
              className="mt-4 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark"
            >
              Add Clients
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Client Name</th>
                  <th className="px-4 py-3">GSTIN</th>
                  <th className="px-4 py-3 text-center">Uploaded</th>
                  <th className="px-4 py-3 text-center">Flagged</th>
                  <th className="px-4 py-3 text-center">Verified</th>
                  <th className="px-4 py-3">Last Chase</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.clients.map((row) => (
                  <tr key={row.client_id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 font-medium text-slate-900">{row.business_name}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">{row.gstin || '—'}</td>
                    <td className="px-4 py-3 text-center font-medium text-slate-800">{row.uploaded_count}</td>
                    <td className="px-4 py-3 text-center">
                      {row.flagged_count > 0 ? (
                        <span className="inline-flex rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800">
                          {row.flagged_count}
                        </span>
                      ) : (
                        <span className="text-slate-400">0</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-center">
                      <span className={row.verified_count > 0 ? 'font-semibold text-emerald-700' : 'text-slate-400'}>
                        {row.verified_count}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">
                      {row.last_chase_sent_at ? new Date(row.last_chase_sent_at).toLocaleDateString('en-IN') : 'Never'}
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          onClick={() => navigate(`/review?month=${month}&client_id=${row.client_id}`)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <ClipboardCheck className="h-3.5 w-3.5" /> Review
                        </button>
                        <button
                          onClick={() => copyMagicLink(row.client_id, row.magic_token)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                          title="Copy Login-Free Upload Link"
                        >
                          {copiedId === row.client_id ? (
                            <>
                              <Check className="h-3.5 w-3.5 text-emerald-600" /> Copied
                            </>
                          ) : (
                            <>
                              <Copy className="h-3.5 w-3.5" /> Magic Link
                            </>
                          )}
                        </button>
                        <button
                          onClick={() => setExportTarget({ id: row.client_id, name: row.business_name })}
                          className="inline-flex items-center gap-1 rounded-md bg-brand px-2.5 py-1 text-xs font-medium text-white hover:bg-brand-dark"
                        >
                          <Download className="h-3.5 w-3.5" /> Export
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {exportTarget && (
        <ExportModal
          clientId={exportTarget.id}
          clientName={exportTarget.name}
          defaultMonth={month}
          onClose={() => setExportTarget(null)}
        />
      )}
    </div>
  )
}

function KpiCard({
  label,
  value,
  sub,
  icon,
  accent,
}: {
  label: string
  value: string | number
  sub?: string
  icon: React.ReactNode
  accent: string
}) {
  return (
    <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div>
        <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</div>
        <div className="mt-1 text-2xl font-bold text-slate-900">{value}</div>
        {sub && <div className="mt-0.5 text-xs text-slate-500">{sub}</div>}
      </div>
      <div className={`flex h-11 w-11 items-center justify-center rounded-xl ${accent}`}>{icon}</div>
    </div>
  )
}
