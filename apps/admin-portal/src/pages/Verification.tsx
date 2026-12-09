import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useApi } from '../hooks'
import { Badge, Panel, Stat, Status, Table, Updated } from '../components/ui'
import { ago, pct, sci, short } from '../format'

export default function Verification() {
  const nav = useNavigate()
  const [verdict, setVerdict] = useState('')
  const { data, updatedAt } = useApi(`/v1/admin/verifications${verdict ? `?verdict=${verdict}` : ''}`)
  const all = useApi('/v1/admin/verifications', 15000).data?.items ?? []
  const engine = useApi('/v1/admin/engine/status', 60000).data
  const inv = useApi('/v1/admin/investigations', 15000).data?.items ?? []
  const count = (v: string) => all.filter((x: any) => x.verdict === v).length
  const decided = count('passed') + count('failed') + count('rejected')
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Verification Center</h1>
          <p>Results that fail verification never enter the canonical state. Only the system validator can pass a result, and credit
            is issued only from a passed verification; there is no manual approval path.</p>
        </div>
        <div className="row">
          <select style={{ width: 140 }} value={verdict} onChange={(e) => setVerdict(e.target.value)}>
            <option value="">all verdicts</option>{['pending', 'passed', 'failed', 'rejected'].map((v) => <option key={v}>{v}</option>)}
          </select>
          <Updated at={updatedAt} />
        </div>
      </div>
      <div className="grid g4" style={{ marginBottom: 12 }}>
        <Stat label="Passed" value={count('passed')} p={data?.provenance} />
        <Stat label="Failed" value={count('failed')} p={data?.provenance} />
        <Stat label="Rejected by admin" value={count('rejected')} p={data?.provenance} />
        <Stat label="Pass rate" value={pct(decided ? count('passed') / decided : null)} p={data?.provenance} />
      </div>
      {engine && (
        <Panel title="Engine validation (algorithm-level, from the engine's own tests)" right={<><Badge p="live" /><Status s={engine.current_build.scientific_status} /></>}>
          <p className="muted small">Build <code>{engine.current_build.build_id ?? 'unknown'}</code>. Thresholds are the engine's assertions, shown unchanged.
            {engine.current_build.scientific_status_reason && <> {engine.current_build.scientific_status_reason}.</>}</p>
          {engine.current_build.gates && (
            <>
              <h3>Phase gates · {engine.current_build.gates.passed}/{engine.current_build.gates.total} · <code>{engine.current_build.gates.source}</code></h3>
              <div className="row" style={{ marginBottom: 10 }}>
                {engine.current_build.gates.checks.map((c: any) => <span key={c.test}><code>{c.test}</code> <Status s={c.passed ? 'passed' : 'failed'} /></span>)}
              </div>
            </>
          )}
          <Table rows={engine.current_build.validation} cols={[
            { key: 'test', label: 'Test' }, { key: 'config', label: 'Setup' },
            { key: 'measured', label: 'Measured', num: true, render: (r) => sci(r.measured) },
            { key: 'tolerance', label: 'Threshold', render: (r) => r.tolerance ?? <span className="muted">none set</span> },
            { key: 'passed', label: 'Result', render: (r) => <Status s={r.passed === null ? 'not judged' : r.passed ? 'passed' : 'failed'} /> },
            { key: 'source', label: 'Source', render: (r) => <code>{r.source}</code> },
          ]} />
        </Panel>
      )}
      <Panel title="Work Unit verifications" className="mt">
        <Table rows={data?.items} onRow={(r) => nav(`/verification/${r.id}`)} empty="No verifications."
          cols={[
            { key: 'id', label: 'Verification', render: (r) => <><code>{short(r.id, 14)}</code> <Badge p={r.provenance} /></> },
            { key: 'kind', label: 'WU kind' }, { key: 'step', label: 'Step', num: true },
            { key: 'original_worker', label: 'Original worker', render: (r) => <code>{r.original_worker}</code> },
            { key: 'verifier_worker', label: 'Verifier', render: (r) => <code>{r.verifier_worker ?? 'server'}</code> },
            { key: 'method', label: 'Method' }, { key: 'engine_build_id', label: 'Engine build', render: (r) => <code>{short(r.engine_build_id, 10)}</code> },
            { key: 'max_rel_error', label: 'Max rel. error', num: true, render: (r) => sci(r.max_rel_error) },
            { key: 'tolerance', label: 'Tolerance', num: true, render: (r) => sci(r.tolerance) },
            { key: 'verdict', label: 'Verdict', render: (r) => <Status s={r.verdict} /> },
            { key: 'created_at', label: 'When', render: (r) => ago(r.created_at) },
          ]} />
      </Panel>
      <Panel title="Investigations" className="mt">
        <Table rows={inv} empty="No investigations." cols={[
          { key: 'id', label: 'ID', render: (r) => <code>{r.id}</code> }, { key: 'status', label: 'Status', render: (r) => <Status s={r.status} /> },
          { key: 'verification_id', label: 'Verification', render: (r) => <code>{short(r.verification_id, 14)}</code> },
          { key: 'worker_id', label: 'Worker', render: (r) => <code>{r.worker_id ?? '—'}</code> },
          { key: 'reason', label: 'Reason' }, { key: 'conclusion', label: 'Conclusion' },
        ]} />
      </Panel>
    </>
  )
}
