import { useApi } from '../hooks'
import { Badge, ErrorLine, Panel, Stat, Status, Table } from '../components/ui'
import { bytes, num, sci } from '../format'

// Distributed PM: what Codex's engine has proven (Phase 2A local processes, Phase 2B remote TLS workers on loopback),
// read from results/ files. Nothing on this page is a live Coordinator: the portals have no Coordinator API yet.

const sec = (v: number | null | undefined) => (v === null || v === undefined ? '—' : v < 0.01 ? `${(v * 1000).toFixed(2)} ms` : `${v.toFixed(3)} s`)
const verdict = (p: boolean | null | undefined) => <Status s={p === true ? 'passed' : p === false ? 'failed' : 'not judged'} />

function TimeSplit({ c }: { c: any }) {
  const parts = [
    ['compute', c.compute_worker_seconds, 'b-ok'], ['transport + wait', c.transport_and_wait_worker_seconds, 'b-run'],
    ['reduce + FFT', c.reduce_fft_seconds, 'b-wait'], ['failed lease', c.failed_lease_seconds, 'b-bad'],
  ] as const
  const total = parts.reduce((s, [, v]) => s + (v ?? 0), 0) || 1
  return (
    <div title={parts.map(([l, v]) => `${l}: ${sec(v)}`).join('\n')}>
      <div className="bar" style={{ height: 8 }}>
        {parts.map(([l, v, cls]) => <span key={l} className={cls} style={{ width: `${((v ?? 0) / total) * 100}%` }} />)}
      </div>
    </div>
  )
}

export default function Distributed() {
  const { data: r, error } = useApi('/v1/admin/engine/remote-validation', 0)
  const caps = useApi('/v1/admin/engine/capabilities', 0).data
  const p2a = useApi('/v1/simulations/sim_ref_phase-2a-run/distributed-report', 0).data
  const normal = r?.cases.find((c: any) => c.case === 'normal')
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Distributed PM {r && <Badge p="live" />}</h1>
          <p>What the engine has proven about splitting one PM step across workers, read from Codex's result files. Thresholds are the engine's own;
            the portal only compares.</p>
        </div>
      </div>

      <div className="note">
        <b>Live Coordinator: not connected.</b> {r?.live_coordinator?.note ?? 'The portals have no Coordinator API yet.'}{' '}
        Nothing below is a live run, and none of it earns credit.
      </div>
      {error && <><ErrorLine error={error} /><p className="muted">Fetch the results first: <code>scripts/dev-portals.sh --fetch</code></p></>}

      {r && (
        <>
          <div className="grid g6 mb">
            <Stat label="Phase 2B verdict" value={<Status s={r.verdict === 'pass' ? 'passed' : 'failed'} />} sub="loopback, one host" />
            <Stat label="Max x / p error" value={sci(r.checks[0].measured)} sub={`tolerance ${r.checks[0].tolerance}`} />
            <Stat label="Max P(k) error" value={sci(r.checks[1].measured)} sub={`tolerance ${r.checks[1].tolerance}`} />
            <Stat label="Reassignments" value={num(r.cases.reduce((s: number, c: any) => s + (c.reassignments ?? 0), 0))} sub="disconnect, stall, duplicate" />
            <Stat label="Data moved, normal run" value={bytes(normal ? normal.bytes_sent + normal.bytes_received : null)} sub="protocol frames, 20 steps" />
            <Stat label="Source" value={<code>{r.source.commit?.slice(0, 7) ?? '—'}</code>} sub={r.source.branch ?? r.source.location} />
          </div>

          <div className="grid g2">
            <Panel title="One PM step: where the global gravity field is computed" right={<span className="muted small">docs/remote-pm.md task stages</span>}>
              <ol className="pipeline">
                {r.pipeline.map((s: any, i: number) => (
                  <li key={i} className={s.global ? 'global' : ''}>
                    <div><b>{s.stage}</b> <span className="muted small">· {s.by}</span> {s.global && <span className="status s-running">global field</span>}</div>
                    <div className="muted small">{s.what}</div>
                  </li>
                ))}
              </ol>
              <p className="muted small">{r.transport}.</p>
            </Panel>

            <Panel title="Acceptance checks">
              <Table cols={[
                { key: 'name', label: 'Check' },
                { key: 'measured', label: 'Measured', num: true, render: (c) => typeof c.measured === 'number' ? (Number.isInteger(c.measured) && c.measured !== 0 ? num(c.measured) : sci(c.measured)) : c.measured ?? '—' },
                { key: 'tolerance', label: 'Threshold' },
                { key: 'passed', label: 'Result', render: (c) => verdict(c.passed) },
              ]} rows={r.checks} />
              {r.field_reuse && (
                <p className="muted small" style={{ marginTop: 8 }}>
                  Field reuse: skipping the next step's first solve saves {r.field_reuse.solves_saved} of {r.field_reuse.solves_total} solves and
                  stays {r.field_reuse.bitwise_equal ? 'bitwise equal' : 'NOT bitwise equal'}. {r.field_reuse.enabled_by_default ? 'On' : 'Off'} by default.
                </p>
              )}
              <p className="muted small">Scope: {r.scope.host} Not measured: {r.scope.not_measured.join(', ')}.</p>
            </Panel>
          </div>

          <Panel title="Assignment, reassignment and communication per case" className="mb" right={<span className="muted small">{r.reference}</span>}>
            <Table cols={[
              { key: 'name', label: 'Case', render: (c) => <span title={c.description}>{c.name}</span> },
              { key: 'steps', label: 'Steps', num: true },
              { key: 'sent', label: 'Sent', num: true, render: (c) => bytes(c.bytes_sent) },
              { key: 'recv', label: 'Received', num: true, render: (c) => bytes(c.bytes_received) },
              { key: 'failedb', label: 'Lost in failed leases', num: true, render: (c) => bytes((c.failed_bytes_sent ?? 0) + (c.failed_bytes_received ?? 0)) },
              { key: 'reassignments', label: 'Reassigned', num: true },
              { key: 'heartbeats', label: 'Heartbeats', num: true },
              { key: 'split', label: 'Time: compute / transport+wait / reduce+FFT / failed', render: (c) => <TimeSplit c={c} /> },
              { key: 'err', label: 'Max x / p / P', num: true, render: (c) => `${sci(c.max_errors.position)} / ${sci(c.max_errors.momentum)} / ${sci(c.max_errors.power)}` },
              { key: 'passed', label: 'Result', render: (c) => verdict(c.passed) },
            ]} rows={r.cases} />
            <div className="row small muted" style={{ marginTop: 6, gap: 14 }}>
              <span><span className="sw b-ok" /> worker compute</span><span><span className="sw b-run" /> transport and wait</span>
              <span><span className="sw b-wait" /> coordinator reduce + FFT</span><span><span className="sw b-bad" /> failed lease</span>
            </div>
            <ul className="muted small">{r.caveats.map((c: string) => <li key={c}>{c}</li>)}</ul>
          </Panel>
        </>
      )}

      <div className="grid g2">
        {p2a && (
          <Panel title="Phase 2A · local worker processes" right={<Badge p={p2a.provenance} />}>
            <p className="muted small">{p2a.config} · {p2a.workers} workers · {p2a.transport}</p>
            <Table cols={[
              { key: 'name', label: 'Check' },
              { key: 'measured', label: 'Measured', num: true, render: (c) => typeof c.measured === 'number' ? (Number.isInteger(c.measured) && c.measured !== 0 ? num(c.measured) : sci(c.measured)) : c.measured ?? '—' },
              { key: 'tolerance', label: 'Threshold', render: (c) => c.tolerance ?? '—' },
              { key: 'passed', label: 'Result', render: (c) => verdict(c.passed) },
            ]} rows={p2a.checks} />
          </Panel>
        )}
        {caps && (
          <Panel title="Engine physics modules and numerical algorithms" right={<span className="muted small">only "supported" can be selected for a new simulation</span>}>
            <Table cols={[
              { key: 'k', label: 'Option' }, { key: 'v', label: 'Choice' },
              { key: 's', label: 'State', render: (x) => <span className={`status ${x.s === 'supported' ? 's-done' : x.s.startsWith('validated') ? 's-running' : 's-not_started'}`}>{x.s}</span> },
            ]} rows={[
              ...Object.entries(caps.options).flatMap(([k, o]: [string, any]) => Object.entries(o).map(([v, s]) => ({ id: `${k}.${v}`, k, v, s }))),
              ...Object.entries(caps.modules).map(([m, s]) => ({ id: `m.${m}`, k: 'physics module', v: m, s })),
            ]} />
          </Panel>
        )}
      </div>
    </>
  )
}
