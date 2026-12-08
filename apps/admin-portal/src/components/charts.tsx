// Small dependency-free SVG charts. Colors come from CSS variables so mock series can be styled apart.

interface Series { label: string; points: { x: number; y: number }[]; dashed?: boolean; className?: string }

function ticks(lo: number, hi: number, n = 4) {
  const step = (hi - lo) / n
  return Array.from({ length: n + 1 }, (_, i) => lo + i * step)
}

export function LineChart({ series, height = 140, yLabel, xFormat, yFormat, logX, logY }: {
  series: Series[]; height?: number; yLabel?: string
  xFormat?: (x: number) => string; yFormat?: (y: number) => string; logX?: boolean; logY?: boolean
}) {
  const W = 560, H = height, L = 52, R = 12, T = 10, B = 24
  const all = series.flatMap((s) => s.points).filter((p) => (!logX || p.x > 0) && (!logY || p.y > 0))
  if (!all.length) return <div className="muted">No data points.</div>
  const fx = logX ? Math.log10 : (v: number) => v
  const fy = logY ? Math.log10 : (v: number) => v
  let [x0, x1] = [Math.min(...all.map((p) => fx(p.x))), Math.max(...all.map((p) => fx(p.x)))]
  let [y0, y1] = [Math.min(...all.map((p) => fy(p.y))), Math.max(...all.map((p) => fy(p.y)))]
  if (x0 === x1) { x0 -= 1; x1 += 1 }
  if (y0 === y1) { if (!logY && y0 >= 0) { y1 = y0 === 0 ? 1 : y0 * 2; y0 = 0 } else { y0 -= 1; y1 += 1 } }
  if (!logY && y0 > 0 && y0 < (y1 - y0)) y0 = 0
  const X = (v: number) => L + ((fx(v) - x0) / (x1 - x0)) * (W - L - R)
  const Y = (v: number) => T + (1 - (fy(v) - y0) / (y1 - y0)) * (H - T - B)
  const fmtY = yFormat ?? ((v: number) => (logY ? `1e${v.toFixed(1)}` : v.toPrecision(3)))
  const fmtX = xFormat ?? ((v: number) => (logX ? `1e${v.toFixed(1)}` : v.toPrecision(3)))
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={yLabel}>
        {ticks(y0, y1).map((t) => (
          <g key={'y' + t}>
            <line x1={L} x2={W - R} y1={T + (1 - (t - y0) / (y1 - y0)) * (H - T - B)} y2={T + (1 - (t - y0) / (y1 - y0)) * (H - T - B)} className="grid" />
            <text x={L - 6} y={T + (1 - (t - y0) / (y1 - y0)) * (H - T - B) + 3} textAnchor="end" className="tick">{fmtY(t)}</text>
          </g>
        ))}
        {ticks(x0, x1).map((t) => (
          <text key={'x' + t} x={L + ((t - x0) / (x1 - x0)) * (W - L - R)} y={H - 6} textAnchor="middle" className="tick">{fmtX(t)}</text>
        ))}
        {series.map((s) => (
          <polyline key={s.label} className={`line ${s.className ?? ''}`} strokeDasharray={s.dashed ? '4 3' : undefined}
            points={s.points.filter((p) => (!logX || p.x > 0) && (!logY || p.y > 0)).map((p) => `${X(p.x)},${Y(p.y)}`).join(' ')} />
        ))}
      </svg>
      {series.length > 1 && (
        <figcaption>{series.map((s) => <span key={s.label} className={`key ${s.className ?? ''}`}>{s.label}</span>)}</figcaption>
      )}
    </figure>
  )
}

export function Spark({ values, className }: { values: number[]; className?: string }) {
  if (values.length < 2) return null
  const lo = Math.min(...values), hi = Math.max(...values), W = 120, H = 28
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * W},${H - 2 - ((v - lo) / (hi - lo || 1)) * (H - 4)}`).join(' ')
  return <svg className={`spark ${className ?? ''}`} viewBox={`0 0 ${W} ${H}`}><polyline points={pts} /></svg>
}

const NODE_W = 190, NODE_H = 40
export function Dag({ nodes, edges, onNode }: { nodes: any[]; edges: { from: string; to: string }[]; onNode?: (n: any) => void }) {
  // Layered layout: a node's layer is 1 + the deepest of its dependencies.
  const layer = new Map<string, number>()
  const deps = (id: string) => edges.filter((e) => e.to === id).map((e) => e.from)
  const depth = (id: string, seen = new Set<string>()): number => {
    if (layer.has(id)) return layer.get(id)!
    if (seen.has(id)) return 0
    seen.add(id)
    const d = deps(id).length ? 1 + Math.max(...deps(id).map((x) => depth(x, seen))) : 0
    layer.set(id, d)
    return d
  }
  nodes.forEach((n) => depth(n.id))
  const cols = new Map<number, any[]>()
  nodes.forEach((n) => { const l = layer.get(n.id)!; cols.set(l, [...(cols.get(l) ?? []), n]) })
  const maxRows = Math.max(...[...cols.values()].map((c) => c.length), 1)
  const W = Math.max(cols.size, 1) * (NODE_W + 70) + 20, H = maxRows * (NODE_H + 14) + 20
  const pos = new Map<string, { x: number; y: number }>()
  ;[...cols.entries()].forEach(([l, ns]) => ns.forEach((n, i) => {
    const off = ((maxRows - ns.length) * (NODE_H + 14)) / 2
    pos.set(n.id, { x: 10 + l * (NODE_W + 70), y: 10 + off + i * (NODE_H + 14) })
  }))
  return (
    <div className="dag-wrap">
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H}>
        <defs><marker id="dag-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" className="arrow" /></marker></defs>
        {edges.map((e) => {
          const a = pos.get(e.from), b = pos.get(e.to)
          if (!a || !b) return null
          const x1 = a.x + NODE_W, y1 = a.y + NODE_H / 2, x2 = b.x, y2 = b.y + NODE_H / 2
          return <path key={e.from + e.to} className="edge" markerEnd="url(#dag-arrow)" d={`M${x1} ${y1}C${x1 + 35} ${y1},${x2 - 35} ${y2},${x2} ${y2}`} />
        })}
        {nodes.map((n) => {
          const p = pos.get(n.id)!
          return (
            <g key={n.id} className={`node st-${n.status}`} transform={`translate(${p.x},${p.y})`} onClick={() => onNode?.(n)}>
              <rect width={NODE_W} height={NODE_H} rx="5" />
              <text x="8" y="16" className="k">{n.kind}{n.runs_on === 'server' ? ' · server' : ''}</text>
              <text x="8" y="31" className="s">{n.status}{n.worker_id ? ` · ${n.worker_id}` : n.particle_range ? ` · ${n.particle_range}` : ''}</text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}
