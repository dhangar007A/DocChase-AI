import { AlertTriangle, CheckCircle2, FileWarning } from 'lucide-react'

interface Props {
  flags: string[]
  isVerified?: boolean
}

export function ValidationBadgeList({ flags, isVerified }: Props) {
  if (flags.length === 0) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700">
        <CheckCircle2 className="h-3.5 w-3.5" />
        {isVerified ? 'Verified & Clean' : 'All GST Checks Passed'}
      </span>
    )
  }

  return (
    <div className="flex flex-wrap gap-1.5">
      {flags.map((flag) => (
        <span
          key={flag}
          className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800"
        >
          <AlertTriangle className="h-3 w-3 shrink-0" />
          {flag}
        </span>
      ))}
    </div>
  )
}

export function StatusPill({ status }: { status: string }) {
  const s = status.toUpperCase()
  if (s === 'VERIFIED') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700">
        <CheckCircle2 className="h-3 w-3" /> VERIFIED
      </span>
    )
  }
  if (s === 'FLAGGED') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-800">
        <FileWarning className="h-3 w-3" /> FLAGGED
      </span>
    )
  }
  if (s === 'FAILED' || s === 'UNSUPPORTED_FILE') {
    return (
      <span className="inline-flex items-center rounded-full border border-rose-200 bg-rose-50 px-2 py-0.5 text-xs font-semibold text-rose-700">
        {s}
      </span>
    )
  }
  return (
    <span className="inline-flex items-center rounded-full border border-sky-200 bg-sky-50 px-2 py-0.5 text-xs font-semibold text-sky-700">
      {s}
    </span>
  )
}
