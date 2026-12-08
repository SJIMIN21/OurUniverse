import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { useApi } from '../hooks'
import { can } from '../perm'
import { ActionButton, Badge, ErrorLine, Panel, Status, Table, Updated } from '../components/ui'
import { ago, num, sci } from '../format'

const CHECK_LABEL: Record<string, string> = {
  mass_conservation: 'Mass conservation', momentum_conservation: 'Momentum conservation', energy_balance: 'Energy balance',
  layzer_irvine: 'Layzer–Irvine relation', numerical_convergence: 'Numerical convergence',
  density_pressure_positivity: 'Density and pressure positivity', boundary_consistency: 'Boundary consistency',
  output_match: 'Output match against reference', finite_values: 'Finite values', id_set_unchanged: 'Particle ID set unchanged',
}

export default function VerificationDetail({ me }: { me: any }) {
  const { id } = useParams()
  const { data: v, error, reload, updatedAt } = useApi(`/v1/admin/verifications/${id}`)
  const [closing, setClosing] = useState('')
  const [err, setErr] = useState<unknown>(null)
  if (error) return <ErrorLine error={error} />
  if (!v) return <div className="muted">loading…</div>
  const vc = can(me, 'verify:control')
  const allChecks = Array.from(new Set([...Object.keys(v.checks ?? {}), ...Object.keys(CHECK_LABEL).filter((k) => k in CHECK_LABEL)]))
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Verification <code>{v.id}</code> <Badge p={v.provenance} /></h1>
          <p><Status s={v.verdict} /> decided by {v.decided_by} {ago(v.decided_at)} · Work Unit <Link to={`/work-units/${v.work_unit_id}`}><code>{v.work_unit_id}</code></Link></p>
        </div>
        <Updated at={updatedAt} />
      </div>
      <Panel title="Controls" right={!vc && <span className="muted small">requires verifier role</span>}>
        <div className="row">
          <ActionButton label="Request independent recomputation" path={`/v1/admin/work-units/${v.work_unit_id}/recompute`} disabled={!vc} onDone={reload} />
          <ActionButton label="Investigate suspicious submission" path="/v1/admin/investigations"
            body={{ verification_id: v.id, worker_id: v.original_assignment?.worker_id }} disabled={!vc} onDone={reload} />
          <ActionButton label="Reject invalid result" danger confirmText={v.work_unit_id} confirmWhat="work unit id"
            path={`/v1/admin/verifications/${id}/reject`} disabled={!vc || v.verdict === 'rejected'} onDone={reload} />
          <span className="muted small">Rejecting a credited result is refused; use a ledger correction instead.</span>
        </div>
      </Panel>
      <div className="grid g2" style={{ marginTop: 12 }}>
        <Panel title="Verification information">
          <dl className="kv">
            <dt>Input hash</dt><dd>{v.input_hash ?? '—'}</dd>
            <dt>Output hash (original)</dt><dd>{v.original_output_hash ?? '—'}</dd>
            <dt>Reference result hash</dt><dd>{v.reference_output_hash ?? '—'}</dd>
            <dt>Hashes match</dt><dd>{v.original_output_hash && v.reference_output_hash ? String(v.original_output_hash === v.reference_output_hash) : '—'}</dd>
            <dt>Engine build</dt><dd>{v.engine_build_id ?? '—'}</dd>
            <dt>Numerical configuration</dt><dd>{JSON.stringify(v.numerical_config ?? null)}</dd>
            <dt>Original worker</dt><dd>{v.original_assignment?.worker_id ?? '—'} (attempt {v.original_assignment?.attempt})</dd>
            <dt>Verification worker</dt><dd>{v.verifier_assignment?.worker_id ?? 'server validator (separate process)'}</dd>
            <dt>Method</dt><dd>{v.method === 'bitwise' ? 'bitwise (same build)' : 'tolerance (different build)'}</dd>
            <dt>Numerical error</dt><dd>max abs {sci(v.max_abs_error)} · max rel {sci(v.max_rel_error)} · tolerance {sci(v.tolerance)}</dd>
          </dl>
        </Panel>
        <Panel title="Scientific diagnostics">
          <Table rows={allChecks.map((k) => ({ k, ...(v.checks?.[k] ?? {}), applicable: v.checks?.[k] !== undefined || v.applicable_checks.includes(k) }))}
            cols={[
              { key: 'k', label: 'Check', render: (r) => CHECK_LABEL[r.k] ?? r.k },
              { key: 'value', label: 'Value', num: true, render: (r) => sci(r.value ?? r.max_rel_error) },
              { key: 'tolerance', label: 'Tolerance', num: true, render: (r) => sci(r.tolerance) },
              { key: 'passed', label: 'Result', render: (r) => (r.passed === undefined ? <span className="muted">{r.applicable ? 'not run' : 'not applicable to these modules'}</span> : <Status s={r.passed ? 'passed' : 'failed'} />) },
            ]} />
        </Panel>
        <Panel title="Credits linked to this verification">
          <Table rows={v.credits} empty="No credit issued." cols={[
            { key: 'kind', label: 'Kind' }, { key: 'worker_id', label: 'Worker', render: (r) => <code>{r.worker_id}</code> },
            { key: 'amount', label: 'Amount', num: true, render: (r) => num(r.amount, 2) }, { key: 'id', label: 'Entry', render: (r) => <code>{r.id}</code> },
          ]} />
        </Panel>
        <Panel title="Investigations">
          {v.investigations.length === 0 && <div className="muted">None.</div>}
          {v.investigations.map((i: any) => (
            <div key={i.id} style={{ marginBottom: 8 }}>
              <code>{i.id}</code> <Status s={i.status} /> {i.reason} {i.conclusion && <> → {i.conclusion}</>}
              {i.status === 'open' && vc && (
                <div className="row" style={{ marginTop: 4 }}>
                  <input placeholder="conclusion" value={closing} onChange={(e) => setClosing(e.target.value)} />
                  <button onClick={async () => { try { await api(`/v1/admin/investigations/${i.id}/close`, { method: 'POST', json: { conclusion: closing } }); setClosing(''); reload() } catch (e) { setErr(e) } }}>Close</button>
                </div>
              )}
            </div>
          ))}
          <ErrorLine error={err} />
        </Panel>
      </div>
    </>
  )
}
