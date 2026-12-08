import { useState } from 'react'
import { useApi, useBlob } from '../hooks'
import { Badge, Panel, Status, Table } from '../components/ui'
import { LineChart } from '../components/charts'
import { bytes, num, sci } from '../format'

const CLS = ['ref', '', 'c2', 'c3']

export default function Science() {
  const { data: r } = useApi('/v1/admin/analysis/reference-run', 0)
  const engine = useApi('/v1/admin/engine/status', 0).data
  const [frame, setFrame] = useState(100)
  const frames = r?.density_frames ?? []
  const cur = frames.find((f: any) => f.index === frame) ?? frames[frames.length - 1]
  const img = useBlob(cur?.url ?? null)
  const snapUrl = useBlob(null)
  if (!r) return <div className="muted">loading…</div>
  if (!r.present) return <div className="note">No engine output in results/run yet.</div>
  const pick = [0, 50, 100].map((i) => r.power_spectra.find((p: any) => p.index === i)).filter(Boolean)
  const pkSeries = pick.map((p: any, i: number) => ({ label: `z = ${p.z.toFixed(2)}`, className: CLS[i + 1], points: p.k.map((k: number, j: number) => ({ x: k, y: p.power[j] })) }))
  if (r.linear_z0) pkSeries.push({ label: 'CAMB linear, z = 0', className: 'ref', dashed: true, points: r.linear_z0.map((row: number[]) => ({ x: row[0], y: row[1] })) } as any)
  const kIdx = [0, 2, 5]
  const evo = kIdx.map((j, i) => ({
    label: `k = ${r.power_spectra[0].k[j].toFixed(3)} h/Mpc`, className: CLS[i + 1],
    points: r.power_spectra.map((p: any) => ({ x: p.a, y: p.power[j] })),
  }))
  const energy = engine?.current_build.validation.filter((v: any) => /energy|growth/i.test(v.test)) ?? []
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Scientific Analysis <Badge p="live" /></h1>
          <p>Read-only view of the engine's reference run: {r.source}. {r.power_note}.</p>
        </div>
      </div>
      <div className="grid g2">
        <Panel title="Dark matter density projection" right={<span className="muted small">full-depth projection, shared color range</span>}>
          {img ? <div className="frames"><img src={img} alt={`density at z=${cur?.z.toFixed(2)}`} /></div> : <div className="muted">loading image…</div>}
          <div className="row" style={{ marginTop: 6 }}>
            <input type="range" min={0} max={100} step={5} value={cur?.index ?? 100} onChange={(e) => setFrame(parseInt(e.target.value, 10))} style={{ flex: 1 }} />
            <code>step {cur?.index} · z = {cur?.z.toFixed(2)}</code>
          </div>
        </Panel>
        <Panel title="Matter power spectrum">
          <LineChart series={pkSeries} logX logY height={240} xFormat={(x) => (10 ** x).toFixed(2)} yFormat={(y) => (10 ** y).toExponential(0)} />
          <p className="muted small">x: k [h/Mpc] · y: P(k) [(Mpc/h)³]. Simulation curves are raw CIC estimates (no window or shot-noise correction).</p>
        </Panel>
        <Panel title="Redshift evolution of P(k) at fixed k">
          <LineChart series={evo} logX logY height={200} xFormat={(x) => (10 ** x).toFixed(2)} yFormat={(y) => (10 ** y).toExponential(0)} />
          <p className="muted small">x: scale factor a.</p>
        </Panel>
        <Panel title="Energy and growth diagnostics (engine tests)">
          <Table rows={energy} cols={[
            { key: 'test', label: 'Diagnostic' }, { key: 'config', label: 'Setup' },
            { key: 'measured', label: 'Measured', num: true, render: (x) => sci(x.measured) },
            { key: 'tolerance', label: 'Threshold', render: (x) => x.tolerance ?? <span className="muted">none set</span> },
            { key: 'passed', label: '', render: (x) => <Status s={x.passed === null ? 'not judged' : x.passed ? 'passed' : 'failed'} /> },
          ]} />
        </Panel>
        <Panel title="Snapshots">
          {r.snapshot ? (
            <dl className="kv">
              <dt>File</dt><dd>{r.snapshot.file}</dd><dt>Size</dt><dd>{bytes(r.snapshot.bytes)}</dd><dt>SHA-256</dt><dd>{r.snapshot.sha256}</dd>
              <dt>Download</dt><dd><button onClick={async () => {
                const { blobUrl } = await import('../api'); const u = await blobUrl(r.snapshot.download)
                const a = document.createElement('a'); a.href = u; a.download = 'state.h5'; a.click(); URL.revokeObjectURL(u)
              }}>state.h5</button>{snapUrl && ''}</dd>
            </dl>
          ) : <div className="muted">No snapshot.</div>}
          <p className="muted small">{num(r.power_spectra.length)} P(k) outputs and {frames.length} density frames in results/run.</p>
        </Panel>
        <Panel title="Not available yet">
          <Table rows={Object.entries(r.unavailable).map(([k, v]) => ({ k, v }))} cols={[
            { key: 'k', label: 'Analysis', render: (x) => x.k.replace(/_/g, ' ') }, { key: 'v', label: 'Why' },
          ]} />
        </Panel>
      </div>
    </>
  )
}
