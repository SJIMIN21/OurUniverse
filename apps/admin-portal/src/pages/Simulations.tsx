import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useApi } from '../hooks'
import { Badge, ErrorLine, Panel, Status, Table, Updated } from '../components/ui'
import { ago, num } from '../format'

const FIELDS: [string, string][] = [
  ['box', 'Box size L [Mpc/h]'], ['particles', 'Particles per side'], ['mesh', 'PM mesh per side'], ['seed', 'Random seed'],
  ['z_initial', 'Initial redshift'], ['z_final', 'Final redshift'], ['steps', 'Steps (log a)'], ['omega_m', 'Ω_m'],
  ['omega_b', 'Ω_b'], ['h', 'h'], ['A_s', 'A_s'], ['n_s', 'n_s'],
  ['sync_interval_steps', 'Sync interval [steps]'], ['checkpoint_interval_steps', 'Checkpoint interval [steps]'], ['buffer', 'Buffer region [Mpc/h]'],
]
const MODULE_LABEL: Record<string, string> = {
  dark_matter_gravity: 'Dark matter gravity', gas_self_gravity: 'Gas self-gravity', hydrodynamics: 'Hydrodynamics',
  radiative_cooling: 'Radiative cooling', uv_background: 'UV background', star_formation: 'Star formation',
  supernova_feedback: 'Supernova feedback', metal_enrichment: 'Metal enrichment', stellar_winds: 'Stellar winds',
  radiative_feedback: 'Radiative feedback', agn_feedback: 'AGN feedback', radiation_transfer: 'Radiation transfer',
  magnetic_fields: 'Magnetic fields',
}
const OPTION_LABEL: Record<string, string> = {
  gravity_solver: 'Gravity solver', hydro_solver: 'Hydrodynamics solver', initial_conditions: 'Initial conditions',
  time_integration: 'Time integration', domain_decomposition: 'Domain decomposition', execution: 'Execution',
}

function CreateForm({ onCreated }: { onCreated: (id: string) => void }) {
  const caps = useApi('/v1/admin/engine/capabilities', 0).data
  const [name, setName] = useState('')
  const [cfg, setCfg] = useState<Record<string, any>>({})
  const [modules, setModules] = useState<string[]>(['dark_matter_gravity'])
  const [error, setError] = useState<unknown>(null)
  const [check, setCheck] = useState<any>(null)
  if (!caps) return <div className="muted">loading engine capabilities…</div>
  const params = caps.params
  const value = (k: string) => cfg[k] ?? params[k]?.default
  const set = (k: string, raw: string) => setCfg({ ...cfg, [k]: params[k].type === 'integer' ? parseInt(raw, 10) : parseFloat(raw) })
  const body = () => ({ name, config: { ...Object.fromEntries(FIELDS.map(([k]) => [k, value(k)])), modules } })
  const toggle = (m: string) => {
    const on = modules.includes(m) ? modules.filter((x) => x !== m) : [...modules, m]
    setModules(on)
  }
  const missing = (m: string) => (caps.module_requires[m] ?? []).filter((d: string) => !modules.includes(d))
  return (
    <>
      <div className="form-grid">
        <label style={{ gridColumn: 'span 2' }}>Simulation name<input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. pm-32-seed42" /></label>
        <label>Simulation ID<input disabled value="assigned by server" /></label>
        <label>Engine<input disabled value={`${caps.engine} · phase ${caps.phase}`} /></label>
        {FIELDS.map(([k, label]) => (
          <label key={k} title={params[k]?.note ?? ''}>
            {label}{params[k]?.unit ? '' : ''}
            <input type="number" step="any" value={value(k)} disabled={params[k]?.enabled === false}
              onChange={(e) => set(k, e.target.value)} />
          </label>
        ))}
        <label>Spatial resolution<input disabled value={`${(value('box') / value('mesh')).toFixed(3)} Mpc/h per cell`} /></label>
        <label>Mass resolution<input disabled value={`${value('particles') ** 3} equal-mass particles`} /></label>
      </div>
      <h3 style={{ marginTop: 14 }}>Numerical options</h3>
      <div className="form-grid">
        {Object.entries(caps.options).map(([k, opts]: [string, any]) => (
          <label key={k}>{OPTION_LABEL[k] ?? k}
            <select defaultValue={Object.keys(opts).find((o) => opts[o] === 'supported')}>
              {Object.entries(opts).map(([o, st]: [string, any]) => <option key={o} value={o} disabled={st !== 'supported'}>{o}{st !== 'supported' ? ` (${st})` : ''}</option>)}
            </select>
          </label>
        ))}
      </div>
      <h3 style={{ marginTop: 14 }}>Physical modules</h3>
      <div className="form-grid">
        {Object.entries(caps.modules).map(([m, st]: [string, any]) => (
          <label key={m} className={`check ${st !== 'supported' ? 'disabled' : ''}`} title={st !== 'supported' ? 'Not implemented in the current engine' : ''}>
            <input type="checkbox" disabled={st !== 'supported'} checked={modules.includes(m)} onChange={() => toggle(m)} />
            {MODULE_LABEL[m] ?? m}
            {st !== 'supported' && <span className="muted small"> · {st}</span>}
            {modules.includes(m) && missing(m).length > 0 && <span className="small" style={{ color: 'var(--bad)' }}> needs {missing(m).join(', ')}</span>}
          </label>
        ))}
      </div>
      <p className="muted small">Module dependencies: {Object.entries(caps.module_requires).map(([m, d]: [string, any]) => `${m} → ${d.join(' + ')}`).join(' · ')}</p>
      {check && (check.ok ? <div className="note">Configuration accepted by the engine capabilities.</div>
        : <ErrorLine error={{ body: { code: 'invalid_config', message: 'Rejected:', detail: check.errors } }} />)}
      <ErrorLine error={error} />
      <div className="row end">
        <button onClick={async () => setCheck(await api('/v1/admin/simulations/validate', { method: 'POST', json: body() }))}>Validate</button>
        <button className="primary" disabled={!name.trim()} onClick={async () => {
          setError(null)
          try { onCreated((await api('/v1/admin/simulations', { method: 'POST', json: body() })).simulation_id) } catch (e) { setError(e) }
        }}>Create draft</button>
      </div>
    </>
  )
}

export default function Simulations() {
  const nav = useNavigate()
  const [creating, setCreating] = useState(false)
  const { data, updatedAt } = useApi('/v1/admin/simulations')
  const me = useApi('/v1/admin/me', 0).data
  const [devError, setDevError] = useState<unknown>(null)
  const createMock = async () => {
    setDevError(null)
    try { nav(`/simulations/${(await api('/v1/admin/dev/mock-simulations', { method: 'POST', json: { steps: 4 } })).simulation_id}`) }
    catch (e) { setDevError(e) }
  }
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Simulation Management</h1>
          <p>Only options the current engine supports can be selected. A started simulation's physics never changes in place:
            restarts and branches create new versions.</p>
        </div>
        <div className="row"><Updated at={updatedAt} />
          {me?.dev_mock_compute && me.permissions.includes('sim:control') && (
            <button onClick={createMock} title="DEV ONLY: work units are a hash stand-in, not physics. Everything it produces is labelled mock.">
              Dev mock simulation</button>)}
          <button className="primary" onClick={() => setCreating(!creating)}>{creating ? 'Close' : 'New simulation'}</button></div>
      </div>
      <ErrorLine error={devError} />
      {creating && <Panel title="New simulation"><CreateForm onCreated={(id) => nav(`/simulations/${id}`)} /></Panel>}
      <Panel title="Simulations" className="mt">
        <Table rows={data?.items} onRow={(r) => nav(`/simulations/${r.id}`)} empty="No simulations yet."
          cols={[
            { key: 'name', label: 'Name', render: (r) => <>{r.name} <Badge p={r.provenance} /></> },
            { key: 'id', label: 'ID', render: (r) => <code>{r.id}</code> },
            { key: 'status', label: 'Status', render: (r) => <Status s={r.status} /> },
            { key: 'step', label: 'Step', num: true },
            { key: 'a', label: 'z now', num: true, render: (r) => (r.a ? num(1 / r.a - 1, 2) : '—') },
            { key: 'target_a', label: 'z final', num: true, render: (r) => (r.target_a ? num(1 / r.target_a - 1, 2) : '—') },
            { key: 'status_note', label: 'Note', render: (r) => <span className="muted">{r.status_note ?? ''}</span> },
            { key: 'updated_at', label: 'Updated', render: (r) => ago(r.updated_at) },
          ]} />
      </Panel>
    </>
  )
}
