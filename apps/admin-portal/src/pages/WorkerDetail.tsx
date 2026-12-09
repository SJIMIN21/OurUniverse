import { Link, useParams } from 'react-router-dom'
import { useApi } from '../hooks'
import { can } from '../perm'
import { ActionButton, Badge, ErrorLine, Panel, Status, Table, Updated } from '../components/ui'
import { ago, num, pct, sci, short } from '../format'

export default function WorkerDetail({ me }: { me: any }) {
  const { id } = useParams()
  const { data: w, error, reload, updatedAt } = useApi(`/v1/admin/workers/${id}`)
  if (error) return <ErrorLine error={error} />
  if (!w) return <div className="muted">loading…</div>
  const ctl = can(me, 'worker:control')
  return (
    <>
      <div className="page-head">
        <div>
          <h1><code>{w.id}</code> <Badge p={w.provenance} /></h1>
          <p>{w.name ?? ''} · owner <code>{w.owner_id}</code> · <Status s={w.status} /> · last heartbeat {ago(w.last_heartbeat)}</p>
        </div>
        <Updated at={updatedAt} />
      </div>
      <Panel title="Actions" right={!ctl && <span className="muted small">requires worker_admin role</span>}>
        <div className="row">
          <ActionButton label="Inspect: request diagnostic task" path={`/v1/admin/workers/${id}/actions/diagnose`} disabled={!ctl} onDone={reload}
            title="Sent only if the owner granted consent and started the worker; runs within the owner's limits" />
          <ActionButton label="Suspend assignment" path={`/v1/admin/workers/${id}/actions/suspend`} disabled={!ctl || w.status !== 'active'} onDone={reload} />
          <ActionButton label="Re-enable assignment" path={`/v1/admin/workers/${id}/actions/resume`} disabled={!ctl || w.status !== 'suspended'} onDone={reload} />
          <ActionButton label="Reassign unfinished tasks" path={`/v1/admin/workers/${id}/actions/reassign`} disabled={!ctl} onDone={reload} />
          <ActionButton label="Quarantine" danger confirmText={w.id} confirmWhat="worker id" path={`/v1/admin/workers/${id}/actions/quarantine`}
            disabled={!ctl || w.status === 'quarantined'} onDone={reload} />
          <ActionButton label="Lift quarantine" path={`/v1/admin/workers/${id}/actions/unquarantine`}
            disabled={!ctl || !can(me, 'worker:unquarantine') || w.status !== 'quarantined'} onDone={reload} />
        </div>
      </Panel>
      <div className="grid g3" style={{ marginTop: 12 }}>
        <Panel title="Hardware and software">
          <dl className="kv">
            <dt>OS</dt><dd>{w.os ?? '—'}</dd><dt>CPU architecture</dt><dd>{w.arch ?? '—'}</dd><dt>CPU</dt><dd>{w.cpu_model ?? '—'}</dd>
            <dt>CPU cores</dt><dd>{w.cpu_cores ?? '—'}</dd><dt>GPU</dt><dd>{w.gpu ?? 'none reported'}</dd><dt>Memory</dt><dd>{w.memory_gb ?? '—'} GB</dd>
            <dt>Worker version</dt><dd>{w.worker_version ?? '—'}</dd><dt>Environment</dt><dd>{w.environment}</dd>
          </dl>
        </Panel>
        <Panel title="Performance and reliability">
          <dl className="kv">
            <dt>Theoretical</dt><dd>{num(w.theoretical_gflops)} GFLOPS (reported)</dd>
            <dt>Measured</dt><dd>{num(w.measured_gflops)} GFLOPS (verified work)</dd>
            <dt>Reliability</dt><dd>{pct(w.reliability)}</dd>
            <dt>Verifications</dt><dd>{w.reliability_stats.passed} passed / {w.reliability_stats.failed} failed of {w.reliability_stats.verifications}</dd>
            <dt>Expired leases</dt><dd>{w.reliability_stats.expired_leases}</dd>
            <dt>Assigned WU</dt><dd>{w.assigned_work_unit ? <Link to={`/work-units/${w.assigned_work_unit.work_unit_id}`}>{short(w.assigned_work_unit.work_unit_id, 16)}</Link> : '—'}</dd>
          </dl>
        </Panel>
        <Panel title="Owner consent and limits (read-only)">
          {w.consent ? (
            <dl className="kv">
              <dt>Consent</dt><dd>{w.consent.granted ? `granted ${ago(w.consent.granted_at)}` : 'not granted'}</dd>
              <dt>Owner switch</dt><dd>{w.desired_state}</dd><dt>Activity</dt><dd>{w.activity}{w.activity_reason ? ` (${w.activity_reason})` : ''}</dd>
              <dt>Settings version</dt><dd>{w.consent.settings_version} · applied {w.consent.applied_settings_version ?? '—'}</dd>
              {Object.entries(w.consent.limits).map(([k, v]) => <div key={k} style={{ display: 'contents' }}><dt>{k}</dt><dd>{typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v)}</dd></div>)}
            </dl>
          ) : <div className="muted">No settings recorded.</div>}
        </Panel>
        <Panel title="Validation history" className="span2">
          <Table rows={w.validation_history} empty="No verifications." cols={[
            { key: 'id', label: 'Verification', render: (r) => <Link to={`/verification/${r.id}`}><code>{short(r.id, 14)}</code></Link> },
            { key: 'role', label: 'Role' }, { key: 'verdict', label: 'Verdict', render: (r) => <Status s={r.verdict} /> },
            { key: 'max_rel_error', label: 'Max rel. error', num: true, render: (r) => sci(r.max_rel_error) },
            { key: 'created_at', label: 'When', render: (r) => ago(r.created_at) },
          ]} />
        </Panel>
        <Panel title="Error and admin history">
          <Table rows={w.events} empty="No events." cols={[
            { key: 'kind', label: 'Kind', render: (r) => <Status s={r.kind} /> }, { key: 'detail', label: 'Detail' },
            { key: 'created_at', label: 'When', render: (r) => ago(r.created_at) },
          ]} />
        </Panel>
        <Panel title="Assignments" className="full">
          <Table rows={w.assignments} empty="No assignments." onRow={undefined} cols={[
            { key: 'work_unit_id', label: 'Work Unit', render: (r) => <Link to={`/work-units/${r.work_unit_id}`}><code>{short(r.work_unit_id, 16)}</code></Link> },
            { key: 'kind', label: 'Kind' }, { key: 'step', label: 'Step', num: true }, { key: 'role', label: 'Role' },
            { key: 'attempt', label: 'Attempt', num: true }, { key: 'status', label: 'Status', render: (r) => <Status s={r.status} /> },
            { key: 'lease_expires_at', label: 'Lease', render: (r) => ago(r.lease_expires_at) },
            { key: 'end_reason', label: 'End reason' },
          ]} />
        </Panel>
      </div>
    </>
  )
}
