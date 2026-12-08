import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import { useApi } from '../hooks'
import { can } from '../perm'
import { ActionButton, Badge, ErrorLine, Panel, Status, Table, Updated } from '../components/ui'
import { Dag } from '../components/charts'
import { ago, num, short } from '../format'

export function StepBars({ steps }: { steps: any[] }) {
  if (!steps?.length) return <div className="muted">No Work Units yet. They are generated when distributed execution starts (ROADMAP stage 2).</div>
  return (
    <Table rows={steps} cols={[
      { key: 'step', label: 'Sync step', num: true },
      { key: 'a', label: 'a interval', render: (r) => <code>{r.a_start?.toFixed(4)} → {r.a_end?.toFixed(4)}</code> },
      { key: 'p', label: 'Local computation progress', render: (r) => (
        <div style={{ minWidth: 220 }}>
          <div className="bar">
            <span className="b-ok" style={{ width: `${(100 * r.verified) / r.total}%` }} />
            <span className="b-run" style={{ width: `${(100 * r.running) / r.total}%` }} />
            <span className="b-wait" style={{ width: `${(100 * r.waiting) / r.total}%` }} />
          </div>
          <span className="small muted">{r.verified}/{r.total} verified · {r.running} running · {r.waiting} waiting</span>
        </div>) },
      { key: 'sync', label: 'Global sync', render: (r) => <Status s={r.verified === r.total ? 'done' : r.running || r.verified ? 'pending' : 'not_started'} /> },
    ]} />
  )
}

export default function SimulationDetail({ me }: { me: any }) {
  const { id } = useParams()
  const nav = useNavigate()
  const { data: s, error, reload, updatedAt } = useApi(`/v1/admin/simulations/${id}`)
  const dag = useApi(`/v1/admin/simulations/${id}/dag`, 10000).data
  const [branchPatch, setBranchPatch] = useState('{"steps": 50}')
  const [cp, setCp] = useState('')
  const ctl = can(me, 'sim:control')
  if (error) return <ErrorLine error={error} />
  if (!s) return <div className="muted">loading…</div>
  const st = s.status
  let patch: any = null
  try { patch = JSON.parse(branchPatch) } catch { patch = null }
  return (
    <>
      <div className="page-head">
        <div>
          <h1>{s.name} <Badge p={s.provenance} /></h1>
          <p><code>{s.id}</code> · <Status s={st} /> · step {s.step} · z = {s.a ? num(1 / s.a - 1, 2) : '—'} → {s.target_a ? num(1 / s.target_a - 1, 2) : '—'}
            {s.status_note && <> · <span className="muted">{s.status_note}</span></>}</p>
        </div>
        <Updated at={updatedAt} />
      </div>
      {s.provenance !== 'live' && <div className="note mock">Fixture simulation: shapes and states are illustrative, nothing was computed.</div>}
      <Panel title="Controls" right={!ctl && <span className="muted small">requires operator role</span>}>
        <div className="row">
          <ActionButton label="Start" path={`/v1/admin/simulations/${id}/actions/start`} disabled={!ctl || st !== 'draft'} onDone={reload} />
          <ActionButton label="Pause" path={`/v1/admin/simulations/${id}/actions/pause`} disabled={!ctl || !['queued', 'running'].includes(st)} onDone={reload} />
          <ActionButton label="Resume" path={`/v1/admin/simulations/${id}/actions/resume`} disabled={!ctl || st !== 'paused'} onDone={reload} />
          <ActionButton label="Cancel" danger confirmText={s.name} confirmWhat="simulation name" path={`/v1/admin/simulations/${id}/actions/cancel`}
            disabled={!ctl || ['completed', 'cancelled', 'failed'].includes(st)} onDone={reload} />
          <span className="muted">|</span>
          <select style={{ width: 200 }} value={cp} onChange={(e) => setCp(e.target.value)}>
            <option value="">checkpoint…</option>
            {s.checkpoints.map((c: any) => <option key={c.id} value={c.id}>step {c.step} · a={c.a.toFixed(4)}</option>)}
          </select>
          <ActionButton label="Restart from checkpoint" danger confirmText={s.name} confirmWhat="simulation name" body={{ checkpoint_id: cp }}
            path={`/v1/admin/simulations/${id}/restart`} disabled={!ctl || !cp} onDone={reload} />
          <span className="muted">|</span>
          <button disabled={!ctl} onClick={async () => nav(`/simulations/${(await api(`/v1/admin/simulations/${id}/duplicate`, { method: 'POST', json: {} })).simulation_id}`)}>Duplicate configuration</button>
          <Link to={`/science`}><button>Analysis</button></Link>
        </div>
        <div className="row" style={{ marginTop: 8 }}>
          <label style={{ width: 340 }}>Branch with config change (JSON patch)<input value={branchPatch} onChange={(e) => setBranchPatch(e.target.value)} /></label>
          <ActionButton label="Create branch" path={`/v1/admin/simulations/${id}/branch`} body={{ config_patch: patch }} disabled={!ctl || !patch}
            onDone={(r) => nav(`/simulations/${r.simulation_id}`)} />
          <span className="muted small">Running physics is never edited in place; a branch is a new simulation linked to this version.</span>
        </div>
      </Panel>
      <div className="grid g2" style={{ marginTop: 12 }}>
        <Panel title="Configuration" right={s.config_locked ? <span className="status">frozen</span> : <span className="status">draft</span>}>
          <dl className="kv">
            {s.config && Object.entries(s.config).map(([k, v]) => <div key={k} style={{ display: 'contents' }}><dt>{k}</dt><dd>{typeof v === 'object' ? JSON.stringify(v) : String(v)}</dd></div>)}
          </dl>
        </Panel>
        <Panel title="Versions and checkpoints">
          <Table rows={s.versions} cols={[
            { key: 'number', label: 'v', num: true },
            { key: 'id', label: 'Version', render: (r) => <code>{short(r.id, 14)}</code> },
            { key: 'config_hash', label: 'Config hash', render: (r) => <code>{short(r.config_hash, 12)}</code> },
            { key: 'parent_version_id', label: 'Parent', render: (r) => <code>{short(r.parent_version_id, 12)}</code> },
            { key: 'from_checkpoint_id', label: 'From checkpoint', render: (r) => <code>{short(r.from_checkpoint_id, 12)}</code> },
            { key: 'reason', label: 'Reason' },
            { key: 'created_at', label: 'Created', render: (r) => ago(r.created_at) },
          ]} />
          <h3 style={{ marginTop: 10 }}>Checkpoints</h3>
          <Table rows={s.checkpoints} empty="No checkpoints yet." cols={[
            { key: 'step', label: 'Step', num: true }, { key: 'a', label: 'a', num: true, render: (r) => r.a.toFixed(4) },
            { key: 'state_hash', label: 'State hash', render: (r) => <code>{short(r.state_hash, 16)}</code> },
            { key: 'provenance', label: '', render: (r) => <Badge p={r.provenance} /> },
          ]} />
        </Panel>
        <Panel title="Global simulation state and domain decomposition">
          <div className="cube" style={{ gridTemplateColumns: `repeat(${Math.max(1, s.domains.length)}, minmax(0, 160px))` }}>
            {s.domains.map((d: any) => (
              <div key={d.id} className="tile">
                tile ({d.i},{d.j},{d.k})<br />[{d.bounds.lo.join(', ')}] → [{d.bounds.hi.join(', ')}] Mpc/h<br />buffer {d.buffer}
              </div>
            ))}
          </div>
          <p className="muted small">The current engine evolves the whole box as one domain. In ROADMAP stage 2 each sync step splits into
            particle chunks (mass assignment → server FFT → kick/drift); spatial tiles with buffers come in stage 3.</p>
        </Panel>
        <Panel title="Sync steps">
          <StepBars steps={s.steps} />
        </Panel>
        <Panel title={`Work Unit dependencies · step ${dag?.step ?? '—'}`} className="full" right={<Link to="/scheduler">open scheduler</Link>}>
          {dag?.nodes?.length ? <Dag nodes={dag.nodes} edges={dag.edges} onNode={(n) => nav(`/work-units/${n.id}`)} /> : <div className="muted">No Work Units.</div>}
        </Panel>
      </div>
    </>
  )
}
