import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useApi } from '../hooks'
import { Badge, Panel, Status, Table, Updated } from '../components/ui'
import { Dag } from '../components/charts'
import { StepBars } from './SimulationDetail'
import { ago, num, short } from '../format'

export default function Scheduler() {
  const nav = useNavigate()
  const sims = useApi('/v1/admin/simulations', 15000).data?.items ?? []
  const [sim, setSim] = useState('')
  const [status, setStatus] = useState('')
  const simId = sim || sims.find((s: any) => s.status === 'running')?.id || sims[0]?.id || ''
  const q = new URLSearchParams({ ...(simId ? { simulation_id: simId } : {}), ...(status ? { status } : {}) })
  const { data, updatedAt } = useApi(`/v1/admin/work-units?${q}`)
  const detail = useApi(simId ? `/v1/admin/simulations/${simId}` : null).data
  const dag = useApi(simId ? `/v1/admin/simulations/${simId}/dag` : null).data
  const items = data?.items ?? []
  const waiting = items.filter((w: any) => w.status === 'blocked' || w.status === 'ready').length
  const bytes = (items as any[]).length
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Scheduler and Distributed Computing Monitor</h1>
          <p>Every Work Unit id is the hash of its immutable spec; retries are separate assignments. Expired leases return to the queue
            automatically (checked every 15 s), so a worker that disconnects never blocks a sync step.</p>
        </div>
        <div className="row">
          <select style={{ width: 260 }} value={simId} onChange={(e) => setSim(e.target.value)}>
            {sims.map((s: any) => <option key={s.id} value={s.id}>{s.name} · {s.status}{s.provenance !== 'live' ? ' · MOCK' : ''}</option>)}
          </select>
          <select style={{ width: 140 }} value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">all statuses</option>
            {['blocked', 'ready', 'leased', 'submitted', 'verifying', 'verified', 'rejected'].map((s) => <option key={s}>{s}</option>)}
          </select>
          <Updated at={updatedAt} />
        </div>
      </div>
      <div className="grid g2">
        <Panel title="Global synchronization" right={detail && <Badge p={detail.provenance} />}>
          {detail ? <StepBars steps={detail.steps} /> : <div className="muted">Select a simulation.</div>}
        </Panel>
        <Panel title={`Dependency DAG · step ${dag?.step ?? '—'}`} right={<span className="muted small">{waiting} waiting · {bytes} listed</span>}>
          {dag?.nodes?.length ? <Dag nodes={dag.nodes} edges={dag.edges} onNode={(n) => nav(`/work-units/${n.id}`)} /> : <div className="muted">No Work Units.</div>}
        </Panel>
      </div>
      <Panel title="Work Unit queue" className="mt">
        <Table rows={data?.items} onRow={(r) => nav(`/work-units/${r.id}`)} empty="Queue is empty."
          cols={[
            { key: 'id', label: 'Work Unit', render: (r) => <><code>{short(r.id, 14)}</code> <Badge p={r.provenance} /></> },
            { key: 'kind', label: 'Kind' }, { key: 'step', label: 'Step', num: true },
            { key: 'particle_range', label: 'Particles', render: (r) => <code>{r.particle_range ?? '—'}</code> },
            { key: 'runs_on', label: 'Runs on' }, { key: 'priority', label: 'Priority', num: true },
            { key: 'cost_units', label: 'Est. cost', num: true, render: (r) => num(r.cost_units, 2) },
            { key: 'status', label: 'Status', render: (r) => <Status s={r.status} /> },
            { key: 'leased_to', label: 'Assigned worker', render: (r) => <code>{r.leased_to ?? '—'}</code> },
            { key: 'lease_expires_at', label: 'Lease deadline', render: (r) => ago(r.lease_expires_at) },
            { key: 'attempts', label: 'Attempts', num: true },
          ]} />
      </Panel>
    </>
  )
}
