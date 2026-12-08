import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useApi } from '../hooks'
import { Badge, Panel, Stat, Status, Updated } from '../components/ui'
import { LineChart } from '../components/charts'
import { bytes, num, pct } from '../format'

const SERIES = [
  ['active_workers', 'Active workers'], ['effective_gflops', 'Effective throughput (GFLOPS, measured)'],
  ['wu_completed_per_min', 'Work Units completed / min'], ['verification_pass_rate', 'Verification pass rate'],
  ['network_mb_per_min', 'Network traffic (MB/min)'], ['server_load', 'Server load (1 min)'],
]

function Series({ name, label, prov }: { name: string; label: string; prov: string }) {
  const { data } = useApi(`/v1/admin/metrics?name=${name}&hours=24&provenance=${prov}`, 60000)
  const pts = (data?.points ?? []).map((p: any) => ({ x: Date.parse(p.ts), y: p.value }))
  return (
    <Panel title={label} right={<Badge p={prov} />}>
      {pts.length ? <LineChart height={110} series={[{ label, points: pts, className: prov === 'mock' ? 'mock' : '' }]}
        xFormat={(x) => new Date(x).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} />
        : <div className="muted">No {prov} samples in the last 24 h.</div>}
    </Panel>
  )
}

export default function Overview() {
  const [prov, setProv] = useState<'live' | 'mock'>('live')
  const { data, updatedAt } = useApi('/v1/admin/network')
  const engine = useApi('/v1/admin/engine/status', 60000).data
  const n = data?.[prov]
  const s = data?.server
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Network Overview</h1>
          <p>Live and fixture numbers are never added together. Theoretical hardware performance is what workers report;
            effective throughput is measured from verified work.</p>
        </div>
        <div className="row">
          <div className="tabs">
            <button className={prov === 'live' ? 'on' : ''} onClick={() => setProv('live')}>Live</button>
            <button className={prov === 'mock' ? 'on' : ''} onClick={() => setProv('mock')}>Fixture</button>
          </div>
          <Updated at={updatedAt} />
        </div>
      </div>
      {prov === 'mock' && <div className="note mock">Showing fixture data (provenance = mock). It exercises the screens and the ledger rules; it is not a computation.</div>}
      {engine && (
        <div className="note">
          Engine phase <b>{engine.phase}</b> · scientific status <Status s={engine.current_build.scientific_status} /> ·{' '}
          {engine.milestones.filter((m: any) => m.state !== 'done').map((m: any) => m.stage).join(', ')} not done.
          Distributed PM is validated on Codex's branches (2A local processes, 2B TLS workers on one host; see{' '}
          <Link to="/distributed">Distributed PM</Link>), but no live Coordinator is connected, so live Work Unit counts stay at zero.
        </div>
      )}
      {n && (
        <div className="grid g6" style={{ marginBottom: 12 }}>
          <Stat p={prov} label="Registered workers" value={num(n.registered_workers)} />
          <Stat p={prov} label="Active workers" value={num(n.active_workers)} sub="heartbeat < 2 min" />
          <Stat p={prov} label="Available CPU cores" value={num(n.available_cpu_cores)} sub="started by owner" />
          <Stat p={prov} label="GPU workers" value={num(n.gpu_workers_reported)} sub="reported; engine is CPU-only" />
          <Stat p={prov} label="Theoretical" value={`${num(n.theoretical_gflops)} GF`} sub="reported hardware" />
          <Stat p={prov} label="Effective" value={`${num(n.effective_gflops)} GF`} sub="measured on verified work" />
          <Stat p={prov} label="Pending WU" value={num(n.work_units.pending)} sub="blocked + ready" />
          <Stat p={prov} label="Running WU" value={num(n.work_units.running)} sub="leased" />
          <Stat p={prov} label="Awaiting verification" value={num(n.work_units.awaiting_verification)} />
          <Stat p={prov} label="Completed WU" value={num(n.work_units.completed)} sub="verified" />
          <Stat p={prov} label="Verification pass" value={pct(n.verification_pass_rate)} />
          <Stat p={prov} label="Task failure" value={pct(n.task_failure_rate)} sub="expired or reassigned leases" />
        </div>
      )}
      {s && (
        <Panel title="Server resources" right={<Badge p="live" />} className="mb">
          <div className="grid g6">
            <Stat label="Load (1 min)" value={s.load_avg_1m?.toFixed(2) ?? '—'} sub={`${s.cpu_count} CPUs`} />
            <Stat label="Disk used" value={bytes(s.disk_used_bytes)} sub={`of ${bytes(s.disk_total_bytes)}`} />
            <Stat label="Database" value={bytes(s.db_bytes)} />
            <Stat label="Engine outputs" value={bytes(s.results_bytes)} sub="results/" />
            <Stat label="API traffic, 1 h" value={bytes(s.api_bytes_out_last_hour)} sub={`${num(s.api_requests_last_hour)} requests`} />
            <Stat label="Worker traffic" value="—" sub={s.network_note} />
          </div>
        </Panel>
      )}
      <div className="grid g3" style={{ marginTop: 12 }}>
        {SERIES.map(([name, label]) => <Series key={name + prov} name={name} label={label} prov={prov} />)}
      </div>
    </>
  )
}
