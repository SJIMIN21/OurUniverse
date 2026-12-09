import { ReactNode, useState } from 'react'
import { api, ApiError, Provenance } from '../api'

export function Badge({ p }: { p?: Provenance | string | null }) {
  if (!p || p === 'live') return <span className="badge live" title="Real backend state">LIVE</span>
  const label = p === 'mock' ? 'MOCK' : p === 'example' ? 'EXAMPLE' : 'MIXED'
  return <span className={`badge ${p}`} title="Fixture data, not a real computation">{label}</span>
}

export function Status({ s }: { s: string | null | undefined }) {
  return <span className={`status s-${s}`}>{s ?? '—'}</span>
}

export function Panel({ title, right, children, className }: { title: ReactNode; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`panel ${className ?? ''}`}>
      <header><h2>{title}</h2><div className="right">{right}</div></header>
      <div className="body">{children}</div>
    </section>
  )
}

export function Stat({ label, value, sub, p }: { label: string; value: ReactNode; sub?: ReactNode; p?: string }) {
  return (
    <div className="stat">
      <div className="label">{label} {p && p !== 'live' && <Badge p={p} />}</div>
      <div className="value">{value}</div>
      {sub && <div className="sub">{sub}</div>}
    </div>
  )
}

export function ErrorLine({ error }: { error: unknown }) {
  if (!error) return null
  const e = error as ApiError
  return (
    <div className="error">
      {e.body ? <><b>{e.body.code}</b> {e.body.message}</> : String(error)}
      {e.body && Array.isArray(e.body.detail) && (
        <ul>{(e.body.detail as any[]).map((d, i) => <li key={i}><code>{d.field}</code> {d.message}</li>)}</ul>
      )}
    </div>
  )
}

export function Table({ cols, rows, onRow, empty }: {
  cols: { key: string; label: string; render?: (r: any) => ReactNode; num?: boolean }[]
  rows: any[] | undefined | null
  onRow?: (r: any) => void
  empty?: string
}) {
  if (!rows) return <div className="muted">loading…</div>
  if (!rows.length) return <div className="muted">{empty ?? 'No rows.'}</div>
  return (
    <div className="table-wrap">
      <table>
        <thead><tr>{cols.map((c) => <th key={c.key} className={c.num ? 'num' : ''}>{c.label}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.id ?? r.seq ?? i} onClick={onRow ? () => onRow(r) : undefined} className={onRow ? 'click' : ''}>
              {cols.map((c) => <td key={c.key} className={c.num ? 'num' : ''}>{c.render ? c.render(r) : r[c.key] ?? '—'}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// Every state change goes through this: a written reason (stored in the audit trail) and, for
// destructive actions, re-typing the target's name. The server enforces both again.
export function ActionButton({ label, path, body, confirmText, confirmWhat, danger, onDone, disabled, method = 'POST', title }: {
  label: string; path: string; body?: Record<string, unknown>; confirmText?: string; confirmWhat?: string
  danger?: boolean; onDone?: (r: any) => void; disabled?: boolean; method?: string; title?: string
}) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const submit = async () => {
    setBusy(true); setError(null)
    try {
      const r = await api(path, { method, json: { ...body, reason, ...(confirmText ? { confirm } : {}) } })
      setOpen(false); setReason(''); setConfirm(''); onDone?.(r)
    } catch (e) { setError(e) } finally { setBusy(false) }
  }
  return (
    <>
      <button className={danger ? 'danger' : ''} disabled={disabled} onClick={() => setOpen(true)} title={title}>{label}</button>
      {open && (
        <div className="modal-bg" onClick={() => setOpen(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3>{label}</h3>
            <p className="muted"><code>{method} {path}</code></p>
            <label>Reason (recorded in the audit trail)
              <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={3} autoFocus />
            </label>
            {confirmText && (
              <label>Type the {confirmWhat ?? 'name'} <code>{confirmText}</code> to confirm
                <input value={confirm} onChange={(e) => setConfirm(e.target.value)} />
              </label>
            )}
            <ErrorLine error={error} />
            <div className="row end">
              <button onClick={() => setOpen(false)}>Cancel</button>
              <button className={danger ? 'danger' : 'primary'} disabled={busy || !reason.trim() || (!!confirmText && confirm !== confirmText)} onClick={submit}>
                {busy ? '…' : label}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}

export function Updated({ at }: { at: Date | null }) {
  return <span className="muted small">{at ? `updated ${at.toLocaleTimeString()}` : ''} · polling 5 s</span>
}
