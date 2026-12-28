import { useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Copy, Download, ExternalLink, Plus, RefreshCw, Trash2, Upload, X } from 'lucide-react'
import { api } from '../api/client'
import { buildMagicUrl, copyTextToClipboard } from '../utils/format'

const SAMPLE_CSV = [
  'business_name,gstin,contact_name,contact_phone,filing_cycle',
  'Shree Ganesh Hardware,27AABCU9603R1ZM,Suresh Patel,+919820000001,monthly',
  'Kaveri Textiles Pvt Ltd,29AAACB1234F1Z1,Anita Rao,+919820000002,quarterly',
].join('\n')

export function ClientsPage() {
  const qc = useQueryClient()
  const fileRef = useRef<HTMLInputElement | null>(null)
  const [showAdd, setShowAdd] = useState(false)
  const [copiedId, setCopiedId] = useState<string | null>(null)
  const [banner, setBanner] = useState<{ kind: 'success' | 'error'; text: string } | null>(null)

  const [form, setForm] = useState({
    business_name: '',
    gstin: '',
    contact_name: '',
    contact_phone: '',
    filing_cycle: 'monthly' as 'monthly' | 'quarterly',
    chase_enabled: true,
  })

  const { data: clients = [], isLoading } = useQuery({
    queryKey: ['clients'],
    queryFn: api.listClients,
  })

  const onError = (err: unknown) => {
    setBanner({
      kind: 'error',
      text: err instanceof Error ? err.message : 'Something went wrong',
    })
  }

  const createMutation = useMutation({
    mutationFn: () =>
      api.createClient({
        business_name: form.business_name,
        gstin: form.gstin || undefined,
        contact_name: form.contact_name || undefined,
        contact_phone: form.contact_phone || undefined,
        filing_cycle: form.filing_cycle,
        chase_enabled: form.chase_enabled,
      }),
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ['clients'] })
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
      setShowAdd(false)
      setBanner({ kind: 'success', text: `Added ${created.business_name}.` })
      setForm({
        business_name: '',
        gstin: '',
        contact_name: '',
        contact_phone: '',
        filing_cycle: 'monthly',
        chase_enabled: true,
      })
    },
    onError,
  })

  const toggleChaseMutation = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      api.updateClient(id, { chase_enabled: enabled }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['clients'] }),
    onError,
  })

  const rotateMutation = useMutation({
    mutationFn: (id: string) => api.rotateMagicLink(id),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ['clients'] })
      setBanner({ kind: 'success', text: `Rotated magic link for ${updated.business_name}.` })
    },
    onError,
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteClient(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['clients'] })
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
    },
    onError,
  })

  const importMutation = useMutation({
    mutationFn: (file: File) => api.importClientsCsv(file),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['clients'] })
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
      const errNote = res.errors.length > 0 ? ` (${res.errors.join('; ')})` : ''
      setBanner({
        kind: res.created_count > 0 ? 'success' : 'error',
        text: `Imported ${res.created_count} client(s). Skipped: ${res.skipped_count}.${errNote}`,
      })
    },
    onError,
  })

  const copyLink = async (id: string, token: string) => {
    const ok = await copyTextToClipboard(buildMagicUrl(token))
    if (ok) {
      setCopiedId(id)
      setTimeout(() => setCopiedId(null), 2000)
    } else {
      setBanner({ kind: 'error', text: 'Failed to copy link to clipboard.' })
    }
  }

  const downloadSampleCsv = () => {
    const blob = new Blob([SAMPLE_CSV], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'docchase_sample_clients.csv'
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Clients</h1>
          <p className="text-sm text-slate-500">Manage SMB clients, WhatsApp chase preferences, and magic upload links.</p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={downloadSampleCsv}
            className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" /> Sample CSV
          </button>
          <input
            ref={fileRef}
            type="file"
            accept=".csv"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) importMutation.mutate(f)
              e.target.value = ''
            }}
          />
          <button
            type="button"
            disabled={importMutation.isPending}
            onClick={() => fileRef.current?.click()}
            className="flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            <Upload className="h-4 w-4" /> {importMutation.isPending ? 'Importing...' : 'Import CSV'}
          </button>
          <button
            type="button"
            onClick={() => {
              setBanner(null)
              setShowAdd(true)
            }}
            className="flex items-center gap-1.5 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark"
          >
            <Plus className="h-4 w-4" /> Add Client
          </button>
        </div>
      </div>

      {banner && (
        <div
          className={`flex items-center justify-between rounded-lg border px-4 py-2.5 text-sm ${
            banner.kind === 'error'
              ? 'border-rose-200 bg-rose-50 text-rose-700'
              : 'border-emerald-200 bg-emerald-50 text-emerald-800'
          }`}
        >
          <span>{banner.text}</span>
          <button onClick={() => setBanner(null)} className="text-xs font-semibold underline">
            Dismiss
          </button>
        </div>
      )}

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        {isLoading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading clients...</div>
        ) : clients.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            No clients yet. Click <strong>Add Client</strong> or import a CSV with columns{' '}
            <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-700">
              business_name,gstin,contact_name,contact_phone,filing_cycle
            </code>
            .
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Business</th>
                  <th className="px-4 py-3">GSTIN</th>
                  <th className="px-4 py-3">Contact</th>
                  <th className="px-4 py-3">Cycle</th>
                  <th className="px-4 py-3 text-center">Chase</th>
                  <th className="px-5 py-3 text-right">Magic Link / Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {clients.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 font-medium text-slate-900">{c.business_name}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">{c.gstin || '—'}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      <div>{c.contact_name || '—'}</div>
                      <div className="text-slate-400">{c.contact_phone || ''}</div>
                    </td>
                    <td className="px-4 py-3 capitalize text-slate-600">{c.filing_cycle}</td>
                    <td className="px-4 py-3 text-center">
                      <input
                        type="checkbox"
                        checked={c.chase_enabled}
                        onChange={(e) => toggleChaseMutation.mutate({ id: c.id, enabled: e.target.checked })}
                        className="h-4 w-4 rounded border-slate-300 text-brand focus:ring-brand"
                      />
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          onClick={() => copyLink(c.id, c.magic_token)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          {copiedId === c.id ? (
                            <>
                              <Check className="h-3.5 w-3.5 text-emerald-600" /> Copied
                            </>
                          ) : (
                            <>
                              <Copy className="h-3.5 w-3.5" /> Copy Link
                            </>
                          )}
                        </button>
                        <a
                          href={`/upload/${c.magic_token}`}
                          target="_blank"
                          rel="noreferrer"
                          className="rounded-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-100"
                          title="Open Magic Upload Portal"
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                        <button
                          onClick={() => rotateMutation.mutate(c.id)}
                          className="rounded-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-100"
                          title="Rotate Magic Link"
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                        </button>
                        <button
                          onClick={() => {
                            if (confirm(`Delete ${c.business_name} and all its invoices?`)) {
                              deleteMutation.mutate(c.id)
                            }
                          }}
                          className="rounded-md border border-rose-200 p-1.5 text-rose-600 hover:bg-rose-50"
                          title="Delete Client"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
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

      {showAdd && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-lg font-semibold text-slate-900">Add SMB Client</h3>
              <button onClick={() => setShowAdd(false)} className="rounded p-1 text-slate-400 hover:bg-slate-100">
                <X className="h-5 w-5" />
              </button>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                createMutation.mutate()
              }}
              className="space-y-3"
            >
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">Business Name *</label>
                <input
                  required
                  value={form.business_name}
                  onChange={(e) => setForm({ ...form, business_name: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">GSTIN (15 chars)</label>
                <input
                  maxLength={15}
                  value={form.gstin}
                  onChange={(e) => setForm({ ...form, gstin: e.target.value.replace(/\s+/g, '').toUpperCase() })}
                  placeholder="27AABCU9603R1ZM"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm uppercase focus:border-brand focus:outline-none"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Contact Name</label>
                  <input
                    value={form.contact_name}
                    onChange={(e) => setForm({ ...form, contact_name: e.target.value })}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">WhatsApp Phone</label>
                  <input
                    value={form.contact_phone}
                    onChange={(e) => setForm({ ...form, contact_phone: e.target.value })}
                    placeholder="+919876543210"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand focus:outline-none"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">Filing Cycle</label>
                <select
                  value={form.filing_cycle}
                  onChange={(e) => setForm({ ...form, filing_cycle: e.target.value as 'monthly' | 'quarterly' })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand focus:outline-none"
                >
                  <option value="monthly">Monthly</option>
                  <option value="quarterly">Quarterly</option>
                </select>
              </div>
              {createMutation.isError && (
                <div className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">
                  {createMutation.error instanceof Error ? createMutation.error.message : 'Failed to create client'}
                </div>
              )}
              <div className="flex justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setShowAdd(false)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createMutation.isPending}
                  className="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark disabled:opacity-60"
                >
                  {createMutation.isPending ? 'Saving...' : 'Save Client'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
