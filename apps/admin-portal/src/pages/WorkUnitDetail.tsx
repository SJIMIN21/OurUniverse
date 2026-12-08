import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useApi } from '../hooks'
import { can } from '../perm'
import { ActionButton, Badge, ErrorLine, Panel, Status, Table, Updated } from '../components/ui'
import { ago, num, sci, short } from '../format'

export default function WorkUnitDetail({ me }: { me: any }) {
  const { id } = useParams()
  const { data: w, error, reload, updatedAt } = useApi(`/v1/admin/work-units/${id}`)
  const [prio, setPrio] = useState('')
  if (error) return <ErrorLine error={error} />
  if (!w) return <div className="muted">loading…</div>
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Work Unit <code>{w.id}</code> <Badge p={w.provenance} /></h1>
          <p>{w.kind} · step {w.step} · <Status s={w.status} /> · simulation <Link to={`/simulations/${w.simulation_id}`}><code>{w.simulation_id}</code></Link></p>
        </div>
        <Updated at={updatedAt} />
      </div>
      <Panel title="Scheduler actions">
        <div className="row">
          <input style={{ width: 90 }} type="number" placeholder="priority" value={prio} onChange={(e) => setPrio(e.target.value)} />
          <ActionButton label="Set priority" method="PATCH" path={`/v1/admin/work-units/${id}`} body={{ priority: parseInt(prio, 10) }}
            disabled={!can(me, 'sched:write') || prio === ''} onDone={reload} />
          <ActionButton label="Reassign" path={`/v1/admin/work-units/${id}/reassign`} disabled={!can(me, 'sched:write') || w.status === 'verified'} onDone={reload} />
          <ActionButton label="Request independent recomputation" path={`/v1/admin/work-units/${id}/recompute`}
            disabled={!can(me, 'verify:control') || w.runs_on !== 'worker'} onDone={reload} />
        </div>
      </Panel>
      <div className="grid g2" style={{ marginTop: 12 }}>
        <Panel title="Immutable spec">
          <dl className="kv">
            <dt>a interval</dt><dd>{w.a_start?.toFixed(5)} → {w.a_end?.toFixed(5)}</dd><dt>Domain</dt><dd>{w.domain_id ?? '—'}</dd>
            <dt>Particles</dt><dd>{w.particle_range ?? '—'}</dd><dt>Input hash</dt><dd>{w.input_hash ?? '—'}</dd>
            <dt>Estimated cost</dt><dd>{num(w.cost_units, 2)} units (fixed before execution)</dd><dt>Priority</dt><dd>{w.priority}</dd>
            <dt>Spec</dt><dd>{JSON.stringify(w.spec)}</dd>
          </dl>
        </Panel>
        <Panel title="Dependencies">
          <h3>Depends on</h3>
          {w.depends_on.length ? w.depends_on.map((d: string) => <div key={d}><Link to={`/work-units/${d}`}><code>{d}</code></Link></div>) : <div className="muted">none</div>}
          <h3 style={{ marginTop: 10 }}>Required by</h3>
          {w.dependents.length ? w.dependents.map((d: string) => <div key={d}><Link to={`/work-units/${d}`}><code>{d}</code></Link></div>) : <div className="muted">none</div>}
        </Panel>
        <Panel title="Leases, timeouts and retries" className="full">
          <Table rows={w.assignments} empty="Never assigned." cols={[
            { key: 'attempt', label: 'Attempt', num: true }, { key: 'role', label: 'Role' },
            { key: 'worker_id', label: 'Worker', render: (r) => (r.worker_id ? <Link to={`/workers/${r.worker_id}`}><code>{r.worker_id}</code></Link> : <span className="muted">unassigned</span>) },
            { key: 'status', label: 'Status', render: (r) => <Status s={r.status} /> },
            { key: 'lease_expires_at', label: 'Lease deadline', render: (r) => ago(r.lease_expires_at) },
            { key: 'output_hash', label: 'Output hash', render: (r) => <code>{short(r.output_hash, 16)}</code> },
            { key: 'wall_seconds', label: 'Wall s', num: true, render: (r) => num(r.wall_seconds, 1) },
            { key: 'end_reason', label: 'End reason' },
          ]} />
        </Panel>
        <Panel title="Verification">
          <Table rows={w.verifications} empty="Not verified yet." cols={[
            { key: 'id', label: 'Verification', render: (r) => <Link to={`/verification/${r.id}`}><code>{short(r.id, 14)}</code></Link> },
            { key: 'method', label: 'Method' }, { key: 'verdict', label: 'Verdict', render: (r) => <Status s={r.verdict} /> },
            { key: 'max_rel_error', label: 'Max rel. error', num: true, render: (r) => sci(r.max_rel_error) },
          ]} />
        </Panel>
        <Panel title="Credits issued">
          <Table rows={w.credits} empty="No credits (only verified results earn credit)." cols={[
            { key: 'kind', label: 'Kind' }, { key: 'worker_id', label: 'Worker', render: (r) => <code>{r.worker_id}</code> },
            { key: 'amount', label: 'Amount', num: true, render: (r) => num(r.amount, 2) }, { key: 'created_at', label: 'When', render: (r) => ago(r.created_at) },
          ]} />
        </Panel>
      </div>
    </>
  )
}
