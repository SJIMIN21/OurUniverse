import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useApi } from '../hooks'
import { Badge, Panel, Status, Table, Updated } from '../components/ui'
import { ago, num, pct, short } from '../format'

export default function Workers() {
  const nav = useNavigate()
  const [status, setStatus] = useState('')
  const { data, updatedAt } = useApi(`/v1/admin/workers${status ? `?status=${status}` : ''}`)
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Worker Management</h1>
          <p>Resource limits and consent belong to each worker's owner. Admins can stop assigning work to a worker, but cannot raise
            its limits or start it.</p>
        </div>
        <div className="row">
          <select style={{ width: 160 }} value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">all statuses</option>
            {['active', 'suspended', 'quarantined', 'pending_pairing'].map((s) => <option key={s}>{s}</option>)}
          </select>
          <Updated at={updatedAt} />
        </div>
      </div>
      <Panel title="Workers">
        <Table rows={data?.items} onRow={(r) => nav(`/workers/${r.id}`)} empty="No workers registered."
          cols={[
            { key: 'id', label: 'Worker', render: (r) => <><code>{r.id}</code> <Badge p={r.provenance} /></> },
            { key: 'owner_id', label: 'Owner', render: (r) => <code>{short(r.owner_id, 14)}</code> },
            { key: 'os', label: 'OS / arch', render: (r) => `${r.os ?? '—'} · ${r.arch ?? '—'}` },
            { key: 'cpu_cores', label: 'Cores', num: true },
            { key: 'gpu', label: 'GPU', render: (r) => r.gpu ?? <span className="muted">none</span> },
            { key: 'memory_gb', label: 'Mem GB', num: true },
            { key: 'worker_version', label: 'Version', render: (r) => <code>{r.worker_version ?? '—'}</code> },
            { key: 'status', label: 'Assignment', render: (r) => <Status s={r.status} /> },
            { key: 'desired_state', label: 'Owner switch', render: (r) => <Status s={r.desired_state} /> },
            { key: 'activity', label: 'Activity', render: (r) => <Status s={r.activity} /> },
            { key: 'last_heartbeat', label: 'Heartbeat', render: (r) => ago(r.last_heartbeat) },
            { key: 'consent', label: 'Consent', render: (r) => (r.consent?.granted ? <Status s="granted" /> : <Status s="none" />) },
            { key: 'assigned', label: 'Assigned WU', render: (r) => (r.assigned_work_unit ? <code>{r.assigned_work_unit.kind} s{r.assigned_work_unit.step}</code> : '—') },
            { key: 'measured_gflops', label: 'Measured GF', num: true, render: (r) => num(r.measured_gflops) },
            { key: 'reliability', label: 'Reliability', num: true, render: (r) => pct(r.reliability) },
          ]} />
      </Panel>
    </>
  )
}
