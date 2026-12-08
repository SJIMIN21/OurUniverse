import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useApi } from '../hooks'
import { can } from '../perm'
import { ActionButton, Badge, ErrorLine, Panel, Stat, Status, Table, Updated } from '../components/ui'
import { ago, num, short } from '../format'

export default function Ledger({ me }: { me: any }) {
  const [prov, setProv] = useState<'live' | 'mock'>('live')
  const [by, setBy] = useState('worker')
  const summary = useApi('/v1/admin/ledger/summary')
  const s = summary.data?.[prov]
  const entries = useApi(`/v1/admin/ledger/entries?provenance=${prov}&limit=300`).data
  const contrib = useApi(`/v1/admin/ledger/contributions?by=${by}`).data?.items?.filter((r: any) => r.provenance === prov)
  const chain = useApi('/v1/admin/ledger/chain-check', 30000).data
  const corrections = useApi('/v1/admin/ledger/corrections').data
  const [form, setForm] = useState({ entry_id: '', evidence_ref: '' })
  const [err, setErr] = useState<unknown>(null)
  const corr = can(me, 'ledger:correct')
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Credit and Token Ledger</h1>
          <p>Credit = verified Work Units × a cost fixed before execution. Entries are never edited or deleted (database triggers);
            a correction is a reversing entry that a second admin approves. No endpoint creates credit by hand.</p>
        </div>
        <div className="row">
          <div className="tabs">
            <button className={prov === 'live' ? 'on' : ''} onClick={() => setProv('live')}>Live ledger</button>
            <button className={prov === 'mock' ? 'on' : ''} onClick={() => setProv('mock')}>Fixture ledger</button>
          </div>
          <Updated at={summary.updatedAt} />
        </div>
      </div>
      {prov === 'mock' && <div className="note mock">Fixture ledger: produced by the real issuing code from fixture verifications. Totals are kept apart from live credit.</div>}
      {s && (
        <div className="grid g6" style={{ marginBottom: 12 }}>
          <Stat p={prov} label="Verified work" value={num(s.total_verified_work_units_cost, 2)} sub="cost units" />
          <Stat p={prov} label="Issued credits" value={num(s.total_issued, 2)} />
          <Stat p={prov} label="Corrections" value={num(s.total_corrections, 2)} />
          <Stat p={prov} label="Net" value={num(s.net, 2)} />
          <Stat p={prov} label="Pending credits" value={num(s.pending_credits_estimate, 2)} sub="awaiting verification; not in ledger" />
          <Stat p={prov} label="Verification credits" value={num(s.verification_credits, 2)} />
        </div>
      )}
      <div className="grid g3">
        <Panel title="Integrity" right={<Badge p="live" />}>
          {chain && <dl className="kv">
            <dt>Ledger hash chain</dt><dd><Status s={chain.ledger.ok ? 'passed' : 'failed'} /> {chain.ledger.entries} entries</dd>
            <dt>Audit hash chain</dt><dd><Status s={chain.audit.ok ? 'passed' : 'failed'} /> {chain.audit.entries} events</dd>
            <dt>Credit policy</dt><dd>{s?.policy.version} · {s?.policy.note}</dd>
          </dl>}
        </Panel>
        <Panel title="Token">
          <dl className="kv">
            <dt>Token issuance</dt><dd>disabled</dd><dt>Conversion policy</dt><dd>not defined</dd><dt>Token supply</dt><dd>—</dd>
          </dl>
          <p className="muted small">Internal credit ledger only. A future token adapter reads approved ledger events; no issuance or return is promised.</p>
        </Panel>
        <Panel title="Request a correction" right={!corr && <span className="muted small">requires ledger_auditor</span>}>
          <label>Ledger entry id<input value={form.entry_id} onChange={(e) => setForm({ ...form, entry_id: e.target.value })} /></label>
          <label>Evidence (verification or investigation id)<input value={form.evidence_ref} onChange={(e) => setForm({ ...form, evidence_ref: e.target.value })} /></label>
          <div className="row end" style={{ marginTop: 6 }}>
            <ActionButton label="Request correction" path="/v1/admin/ledger/corrections" body={form} disabled={!corr || !form.entry_id || !form.evidence_ref}
              onDone={() => { setForm({ entry_id: '', evidence_ref: '' }); corrections && api('/v1/admin/ledger/corrections') }} />
          </div>
          <ErrorLine error={err} />
        </Panel>
      </div>
      <Panel title="Corrections" className="mt">
        <Table rows={corrections?.items} empty="No corrections." cols={[
          { key: 'id', label: 'Request', render: (r) => <code>{r.id}</code> }, { key: 'entry_id', label: 'Entry', render: (r) => <code>{r.entry_id}</code> },
          { key: 'status', label: 'Status', render: (r) => <Status s={r.status} /> }, { key: 'reason', label: 'Reason' },
          { key: 'evidence_ref', label: 'Evidence', render: (r) => <code>{r.evidence_ref}</code> },
          { key: 'requested_by', label: 'Requested by', render: (r) => <code>{short(r.requested_by, 14)}</code> },
          { key: 'approved_by', label: 'Approved by', render: (r) => <code>{short(r.approved_by, 14)}</code> },
          { key: 'act', label: '', render: (r) => r.status === 'pending' && (
            <div className="row">
              <ActionButton label="Approve" path={`/v1/admin/ledger/corrections/${r.id}/approve`} disabled={!corr || r.requested_by === me?.id} onDone={() => setErr(null)} />
              <ActionButton label="Reject" path={`/v1/admin/ledger/corrections/${r.id}/reject`} disabled={!corr || r.requested_by === me?.id} />
            </div>) },
        ]} />
      </Panel>
      <div className="grid g2" style={{ marginTop: 12 }}>
        <Panel title="Contribution" right={
          <div className="tabs">{['worker', 'user', 'module', 'kind'].map((b) => <button key={b} className={by === b ? 'on' : ''} onClick={() => setBy(b)}>{b}</button>)}</div>}>
          <Table rows={contrib} empty="No credit yet." cols={[
            { key: 'key', label: by, render: (r) => <code>{r.key ?? '—'}</code> },
            { key: 'net', label: 'Net credit', num: true, render: (r) => num(r.net, 2) },
            { key: 'work_units', label: 'Work Units', num: true }, { key: 'entries', label: 'Entries', num: true },
          ]} />
        </Panel>
        <Panel title="Issuance history">
          <Table rows={entries?.items} empty="No entries." cols={[
            { key: 'seq', label: '#', num: true }, { key: 'kind', label: 'Kind', render: (r) => <Status s={r.kind} /> },
            { key: 'amount', label: 'Amount', num: true, render: (r) => num(r.amount, 2) },
            { key: 'worker_id', label: 'Worker', render: (r) => <code>{r.worker_id}</code> },
            { key: 'work_unit_id', label: 'Work Unit', render: (r) => <Link to={`/work-units/${r.work_unit_id}`}><code>{short(r.work_unit_id, 12)}</code></Link> },
            { key: 'verification_id', label: 'Verification', render: (r) => (r.verification_id ? <Link to={`/verification/${r.verification_id}`}><code>{short(r.verification_id, 12)}</code></Link> : '—') },
            { key: 'id', label: 'Entry', render: (r) => <code title={r.entry_hash}>{r.id}</code> },
            { key: 'reverses_entry_id', label: 'Reverses', render: (r) => <code>{r.reverses_entry_id ?? ''}</code> },
            { key: 'created_at', label: 'When', render: (r) => ago(r.created_at) },
          ]} />
        </Panel>
      </div>
    </>
  )
}
