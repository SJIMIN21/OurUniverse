export const num = (v: number | null | undefined, digits = 0) =>
  v === null || v === undefined || Number.isNaN(v) ? '—' : v.toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits })
export const pct = (v: number | null | undefined, digits = 1) => (v === null || v === undefined ? '—' : `${(v * 100).toFixed(digits)}%`)
export const sci = (v: number | null | undefined) => (v === null || v === undefined ? '—' : Math.abs(v) < 1e-3 && v !== 0 ? v.toExponential(2) : v.toPrecision(4))
export const bytes = (v: number | null | undefined) => {
  if (v === null || v === undefined) return '—'
  const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0; let x = v
  while (x >= 1024 && i < u.length - 1) { x /= 1024; i++ }
  return `${x.toFixed(i ? 1 : 0)} ${u[i]}`
}
export const ago = (iso: string | null | undefined) => {
  if (!iso) return '—'
  const s = (Date.now() - Date.parse(iso)) / 1000
  if (s < 0) return `in ${Math.round(-s / 60)}m`
  if (s < 90) return `${Math.round(s)}s ago`
  if (s < 5400) return `${Math.round(s / 60)}m ago`
  if (s < 172800) return `${Math.round(s / 3600)}h ago`
  return `${Math.round(s / 86400)}d ago`
}
export const short = (id: string | null | undefined, n = 10) => (id ? (id.length > n + 4 ? id.slice(0, n) + '…' : id) : '—')
