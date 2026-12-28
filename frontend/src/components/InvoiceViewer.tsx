import { useEffect, useState } from 'react'
import { FileQuestion, RotateCw, RotateCcw, ZoomIn, ZoomOut } from 'lucide-react'

interface Props {
  url: string
  mimeType: string
  filename: string
}

export function InvoiceViewer({ url, mimeType, filename }: Props) {
  const [zoom, setZoom] = useState(1)
  const [rotation, setRotation] = useState(0)
  const [loadError, setLoadError] = useState(false)

  useEffect(() => {
    setZoom(1)
    setRotation(0)
    setLoadError(false)
  }, [url])

  const isPdf = mimeType === 'application/pdf' || filename.toLowerCase().endsWith('.pdf')

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-lg border border-slate-200 bg-slate-900">
      <div className="flex items-center justify-between border-b border-slate-700 bg-slate-800 px-3 py-2 text-xs text-slate-200">
        <span className="truncate pr-3 font-medium" title={filename}>
          {filename}
        </span>
        <div className="flex items-center gap-1">
          {!isPdf && !loadError && (
            <>
              <button
                type="button"
                onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
                className="rounded p-1.5 hover:bg-slate-700"
                title="Zoom Out"
              >
                <ZoomOut className="h-4 w-4" />
              </button>
              <span className="w-12 text-center font-mono text-[11px]">{Math.round(zoom * 100)}%</span>
              <button
                type="button"
                onClick={() => setZoom((z) => Math.min(3, Number((z + 0.25).toFixed(2))))}
                className="rounded p-1.5 hover:bg-slate-700"
                title="Zoom In"
              >
                <ZoomIn className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setRotation((r) => (r + 90) % 360)}
                className="rounded p-1.5 hover:bg-slate-700"
                title="Rotate 90°"
              >
                <RotateCw className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => {
                  setZoom(1)
                  setRotation(0)
                }}
                className="rounded p-1.5 hover:bg-slate-700"
                title="Reset View"
              >
                <RotateCcw className="h-4 w-4" />
              </button>
            </>
          )}
          <a
            href={url}
            target="_blank"
            rel="noreferrer"
            className="ml-2 rounded bg-slate-700 px-2 py-1 text-[11px] font-medium hover:bg-slate-600"
          >
            Open
          </a>
        </div>
      </div>

      <div className="relative flex flex-1 items-center justify-center overflow-auto bg-slate-950 p-4">
        {loadError ? (
          <div className="max-w-sm rounded-lg border border-slate-700 bg-slate-900 p-6 text-center text-slate-300">
            <FileQuestion className="mx-auto h-8 w-8 text-amber-400" />
            <p className="mt-3 text-sm font-medium text-white">Preview unavailable</p>
            <p className="mt-1 text-xs text-slate-400">
              The file link expired or temporary server storage reset. You can still review/edit extracted data on the
              right, or re-upload the invoice.
            </p>
          </div>
        ) : isPdf ? (
          <iframe src={url} title={filename} className="h-full w-full rounded bg-white" />
        ) : (
          <img
            src={url}
            alt={filename}
            onError={() => setLoadError(true)}
            style={{
              transform: `scale(${zoom}) rotate(${rotation}deg)`,
              transformOrigin: 'center center',
            }}
            className="max-h-full max-w-full rounded shadow-lg transition-transform duration-150"
          />
        )}
      </div>
    </div>
  )
}
