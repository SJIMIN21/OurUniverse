import { useApi } from '../hooks'
import { Panel, Table, Updated } from '../components/ui'
import { ago, short } from '../format'

export default function Audit() {
  const { data, updatedAt } = useApi('/v1/admin/audit?limit=300')
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Audit Trail</h1>
          <p>Every admin change is written in the same database transaction as the change itself; if the record fails, the change is
            rolled back. The table is append-only and hash-chained.</p>
        </div>
        <Updated at={updatedAt} />
      </div>
      <Panel title="Events">
        <Table rows={data?.items} cols={[
          { key: 'seq', label: '#', num: true }, { key: 'created_at', label: 'When', render: (r) => <span title={r.created_at}>{ago(r.created_at)}</span> },
          { key: 'actor_id', label: 'Actor', render: (r) => <code>{short(r.actor_id, 14)}</code> },
          { key: 'actor_roles', label: 'Roles', render: (r) => <span className="small muted">{r.actor_roles}</span> },
          { key: 'action', label: 'Action', render: (r) => <code>{r.action}</code> },
          { key: 'target', label: 'Target', render: (r) => <code>{r.target_type}:{short(r.target_id, 16)}</code> },
          { key: 'reason', label: 'Reason' },
          { key: 'change', label: 'Change', render: (r) => <code className="small">{r.before ? JSON.stringify(r.before) + ' → ' : ''}{r.after ? JSON.stringify(r.after).slice(0, 140) : ''}</code> },
          { key: 'entry_hash', label: 'Hash', render: (r) => <code className="small">{short(r.entry_hash, 8)}</code> },
        ]} />
      </Panel>
    </>
  )
}
