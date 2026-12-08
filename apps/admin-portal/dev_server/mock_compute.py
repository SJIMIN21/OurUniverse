"""DEV MOCK COMPUTE: a stand-in scheduler, worker task and validator so the portals can be tested end to end
before Codex's Coordinator exists. NO PHYSICS IS COMPUTED.

  * Only simulations with provenance='mock' get work. Every work unit, assignment, verification, checkpoint and
    credit it creates is provenance='mock', so the portals badge it and the ledger sums it apart from live data.
    The workers themselves are real registrations (provenance='live'): pairing, consent, start/stop and leases
    are the real server code paths.
  * The "computation" is output_hash = sha256("mock-compute-v1|" + input_hash). The validator recomputes it, so a
    worker that submits anything else fails verification and earns nothing.
  * Step shape follows DESIGN.md "한 우주의 한 스텝" and Phase 2A: two sorted-global-id chunks per step,
    mass_assignment for each chunk, then kick_drift for each chunk once both deposits are verified.

Credit is issued by ledger.issue_for_verification in the same transaction as the system verdict.
"""
from __future__ import annotations

import hashlib
import json
import os

from . import audit, ledger
from .db import canonical, new_id, now, rows
from .errors import ApiError

P = 'mock'
ALGORITHM = 'mock-sha256-v1'
LEASE_SECONDS = int(os.environ.get('UNIVERSE_LEASE_SECONDS', '60'))
COST = {'mass_assignment': 1.0, 'kick_drift': 2.0}
NOTE = 'DEV MOCK COMPUTE: hash stand-in, no physics. Workers, consent, leases and ledger are real code paths.'


def enabled():
    return os.environ.get('UNIVERSE_ALLOW_MOCK') == '1'


def mock_output(input_hash: str) -> str:
    return hashlib.sha256(f'mock-compute-v1|{input_hash}'.encode()).hexdigest()


def _sha(obj) -> str:
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def create_simulation(conn, me, name=None, steps=4, particles=32, chunks=2):
    """Called inside a transaction by the admin dev route."""
    from .routes_admin import _create_version
    a0, a1 = 0.02, 0.04  # same epoch range as Phase 2A, so the screens look like the real run's shape
    cfg = {'box': 64.0, 'mesh': 64, 'particles': particles, 'omega_m': 0.315, 'z_initial': 1 / a0 - 1, 'z_final': 1 / a1 - 1,
           'steps': steps, 'seed': 42, 'sync_interval_steps': 1, 'checkpoint_interval_steps': 1, 'buffer': 0,
           'modules': ['dark_matter_gravity'], 'chunks': chunks,
           'options': {'gravity_solver': 'pm', 'initial_conditions': 'zeldovich_camb', 'time_integration': 'kdk_log_a',
                       'domain_decomposition': 'particle_chunks', 'execution': 'dev_mock_compute'},
           'mock': {'algorithm': ALGORITHM, 'note': NOTE}}
    sid = new_id('sim')
    conn.execute('INSERT INTO simulations (id, name, status, status_note, step, a, target_a, created_by, provenance, created_at, updated_at) '
                 "VALUES (?, ?, 'draft', ?, 0, ?, ?, ?, ?, ?, ?)",
                 (sid, name or 'DEV mock compute (no physics)', NOTE, a0, a1, me['id'], P, now(), now()))
    vid = _create_version(conn, sid, cfg, me, 'dev mock compute')
    return sid, vid, cfg


def _cfg(conn, sim):
    return json.loads(conn.execute('SELECT config_json FROM simulation_versions WHERE id=?', (sim['current_version_id'],)).fetchone()[0])


def _a(cfg, step):
    a0, a1 = 1 / (1 + cfg['z_initial']), 1 / (1 + cfg['z_final'])
    return a0 * (a1 / a0) ** (step / cfg['steps'])


def _ranges(cfg):
    n = cfg['particles'] ** 3
    k = cfg.get('chunks', 2)
    edges = [n * i // k for i in range(k + 1)]
    return [(edges[i], edges[i + 1]) for i in range(k)]


def _insert_wu(conn, sim, cfg, kind, step, lo, hi, status):
    spec = {'compute': 'mock', 'algorithm': ALGORITHM, 'simulation': sim['id'], 'version': sim['current_version_id'],
            'kind': kind, 'step': step, 'a': [_a(cfg, step - 1), _a(cfg, step)], 'particles': [lo, hi]}
    wuid = 'wu_' + _sha(spec)[:24]
    conn.execute('INSERT OR IGNORE INTO work_units (id, simulation_id, version_id, kind, step, a_start, a_end, particle_range, input_hash, '
                 'spec_json, cost_units, priority, status, runs_on, provenance, created_at, updated_at) '
                 "VALUES (?,?,?,?,?,?,?,?,?,?,?,0,?, 'worker', ?, ?, ?)",
                 (wuid, sim['id'], sim['current_version_id'], kind, step, spec['a'][0], spec['a'][1], f'{lo}-{hi}', _sha(spec),
                  canonical(spec), COST[kind], status, P, now(), now()))
    return wuid


def ensure_work(conn):
    """Create the next step's work for running mock simulations, unblock kick_drift, advance finished steps.
    Call inside a transaction. Idempotent."""
    for sim in rows(conn.execute("SELECT * FROM simulations WHERE provenance=? AND status='running'", (P,))):
        cfg = _cfg(conn, sim)
        step = sim['step'] + 1
        if sim['step'] >= cfg['steps']:
            conn.execute("UPDATE simulations SET status='completed', updated_at=? WHERE id=?", (now(), sim['id']))
            audit.record(conn, None, 'simulation.completed', 'simulation', sim['id'], after={'step': sim['step']})
            continue
        wus = rows(conn.execute('SELECT * FROM work_units WHERE simulation_id=? AND step=?', (sim['id'], step)))
        if not wus:
            deposit = [_insert_wu(conn, sim, cfg, 'mass_assignment', step, lo, hi, 'ready') for lo, hi in _ranges(cfg)]
            for lo, hi in _ranges(cfg):
                kd = _insert_wu(conn, sim, cfg, 'kick_drift', step, lo, hi, 'blocked')
                for d in deposit:
                    conn.execute('INSERT OR IGNORE INTO work_unit_deps (work_unit_id, depends_on) VALUES (?, ?)', (kd, d))
            continue
        dep_done = all(w['status'] == 'verified' for w in wus if w['kind'] == 'mass_assignment')
        if dep_done:
            conn.execute("UPDATE work_units SET status='ready', updated_at=? WHERE simulation_id=? AND step=? AND status='blocked'",
                         (now(), sim['id'], step))
        if all(w['status'] == 'verified' for w in wus):
            outputs = [r[0] for r in conn.execute(
                "SELECT a.output_hash FROM assignments a JOIN work_units w ON w.id=a.work_unit_id "
                "WHERE w.simulation_id=? AND w.step=? AND a.status='submitted' AND w.status='verified' ORDER BY w.id", (sim['id'], step))]
            cid = new_id('chk')
            conn.execute('INSERT INTO checkpoints (id, simulation_id, version_id, step, a, state_hash, uri, provenance, created_at) '
                         'VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?)', (cid, sim['id'], sim['current_version_id'], step, _a(cfg, step),
                                                                   _sha(outputs), P, now()))
            conn.execute('UPDATE simulations SET step=?, a=?, accepted_snapshot_id=?, updated_at=? WHERE id=?',
                         (step, _a(cfg, step), cid, now(), sim['id']))
            audit.record(conn, None, 'simulation.step_committed', 'simulation', sim['id'], after={'step': step, 'checkpoint': cid})


def may_compute(conn, w):
    """Workers compute only while their owner has consented and started them, and the admin has not suspended them."""
    s = conn.execute('SELECT consent_granted FROM worker_settings WHERE worker_id=? ORDER BY version DESC LIMIT 1', (w['id'],)).fetchone()
    if not s or not s['consent_granted']:
        return 'consent_required'
    if w['status'] != 'active':
        return f'worker_{w["status"]}'
    if w['desired_state'] != 'started':
        return 'stopped_by_owner'
    if w['activity'] == 'paused_by_rule':
        return 'paused_by_rule'
    return None


def claim(conn, w):
    """Lease one ready mock work unit to this worker. Inside a transaction. Returns the lease or None."""
    why = may_compute(conn, w)
    if why:
        raise ApiError(409, why, 'This worker may not take work now.', {'reason': why})
    if conn.execute("SELECT 1 FROM assignments WHERE worker_id=? AND status='leased'", (w['id'],)).fetchone():
        raise ApiError(409, 'lease_held', 'Submit or release the current lease first.')
    ensure_work(conn)
    wu = conn.execute("SELECT w.* FROM work_units w JOIN simulations s ON s.id=w.simulation_id "
                      "WHERE w.status='ready' AND w.provenance=? AND w.runs_on='worker' AND s.status='running' "
                      "ORDER BY w.priority DESC, w.step, w.kind, w.id LIMIT 1", (P,)).fetchone()
    if wu is None:
        return None
    n = conn.execute('SELECT COUNT(*) FROM assignments WHERE work_unit_id=?', (wu['id'],)).fetchone()[0]
    aid = new_id('asg')
    conn.execute("INSERT INTO assignments (id, work_unit_id, worker_id, role, attempt, lease_expires_at, status, engine_build_id, "
                 "provenance, created_at, updated_at) VALUES (?, ?, ?, 'compute', ?, ?, 'leased', ?, ?, ?, ?)",
                 (aid, wu['id'], w['id'], n + 1, now(LEASE_SECONDS), ALGORITHM, P, now(), now()))
    conn.execute("UPDATE work_units SET status='leased', updated_at=? WHERE id=?", (now(), wu['id']))
    conn.execute("UPDATE workers SET activity='computing' WHERE id=?", (w['id'],))
    audit.record(conn, None, 'assignment.lease', 'assignment', aid, after={'work_unit': wu['id'], 'worker': w['id'], 'attempt': n + 1})
    spec = json.loads(wu['spec_json'])
    return {'assignment_id': aid, 'work_id': wu['id'], 'kind': wu['kind'], 'step': wu['step'], 'input_hash': wu['input_hash'],
            'spec': spec, 'lease_expires_at': now(LEASE_SECONDS), 'compute': 'mock', 'note': NOTE}


def submit(conn, w, body):
    """Accept a result for a live lease, verify it by recomputation and credit it in the same transaction."""
    aid, out = body.get('assignment_id'), body.get('output_hash')
    if not aid or not isinstance(out, str):
        raise ApiError(422, 'invalid_submission', 'assignment_id and output_hash are required.')
    a = conn.execute('SELECT * FROM assignments WHERE id=?', (aid,)).fetchone()
    if a is None or a['worker_id'] != w['id']:
        raise ApiError(404, 'not_found', 'No such assignment for this worker.')
    if a['status'] == 'submitted':
        raise ApiError(409, 'duplicate_submission', 'This assignment was already submitted; it is credited at most once.')
    if a['status'] != 'leased':
        raise ApiError(409, 'lease_ended', f'Lease is {a["status"]} ({a["end_reason"]}); the result is not accepted.')
    if a['lease_expires_at'] < now():
        conn.execute("UPDATE assignments SET status='expired', end_reason='lease deadline passed', updated_at=? WHERE id=?", (now(), aid))
        conn.execute("UPDATE work_units SET status='ready', updated_at=? WHERE id=? AND status='leased'", (now(), a['work_unit_id']))
        audit.record(conn, None, 'assignment.expire', 'assignment', aid, after={'work_unit': a['work_unit_id'], 'late_submit': True})
        return {'accepted': False, 'reason': 'stale_lease'}
    wu = conn.execute('SELECT * FROM work_units WHERE id=?', (a['work_unit_id'],)).fetchone()
    conn.execute("UPDATE assignments SET status='submitted', output_hash=?, wall_seconds=?, end_reason=NULL, updated_at=? WHERE id=?",
                 (out, body.get('wall_seconds'), now(), aid))
    conn.execute("UPDATE workers SET activity=? WHERE id=?", ('computing' if w['desired_state'] == 'started' else 'stopped', w['id']))
    expected = mock_output(wu['input_hash'])
    passed = out == expected
    vid = new_id('ver')
    checks = [{'name': 'output_hash_bitwise', 'passed': passed, 'detail': 'server recomputed the mock task'},
              {'name': 'physics', 'passed': None, 'detail': 'not applicable: mock compute has no physics'}]
    conn.execute('INSERT INTO verifications (id, work_unit_id, original_assignment_id, verifier_assignment_id, method, input_hash, '
                 'original_output_hash, reference_output_hash, engine_build_id, numerical_config_json, max_abs_error, max_rel_error, '
                 "tolerance, checks_json, verdict, decided_by, provenance, created_at, decided_at) "
                 "VALUES (?, ?, ?, NULL, 'bitwise', ?, ?, ?, ?, ?, NULL, NULL, 0, ?, ?, 'system', ?, ?, ?)",
                 (vid, wu['id'], aid, wu['input_hash'], out, expected, ALGORITHM, canonical({'algorithm': ALGORITHM}),
                  canonical(checks), 'passed' if passed else 'failed', P, now(), now()))
    credits = []
    if passed:
        conn.execute("UPDATE work_units SET status='verified', updated_at=? WHERE id=?", (now(), wu['id']))
        credits = ledger.issue_for_verification(conn, vid)
    else:
        conn.execute("UPDATE work_units SET status='ready', updated_at=? WHERE id=?", (now(), wu['id']))
        conn.execute("INSERT INTO worker_events (worker_id, kind, detail, provenance, created_at) VALUES (?, 'validation', ?, ?, ?)",
                     (w['id'], f'{wu["id"]}: output hash mismatch against server recomputation', P, now()))
    audit.record(conn, None, 'verification.decided', 'verification', vid,
                 after={'work_unit': wu['id'], 'assignment': aid, 'verdict': 'passed' if passed else 'failed',
                        'credits': [c['id'] for c in credits]})
    ensure_work(conn)
    return {'accepted': True, 'verification_id': vid, 'verdict': 'passed' if passed else 'failed',
            'credited': sum(c['amount'] for c in credits), 'provenance': P}


def release_worker(conn, wid, reason):
    """Owner stopped the worker or withdrew consent: end its leases now; unverified partial work earns nothing."""
    act = rows(conn.execute("SELECT id, work_unit_id FROM assignments WHERE worker_id=? AND status IN ('pending','leased')", (wid,)))
    for a in act:
        conn.execute("UPDATE assignments SET status='cancelled', end_reason=?, updated_at=? WHERE id=?", (reason, now(), a['id']))
        conn.execute("UPDATE work_units SET status='ready', updated_at=? WHERE id=? AND status='leased'", (now(), a['work_unit_id']))
        audit.record(conn, None, 'assignment.cancel', 'assignment', a['id'], after={'work_unit': a['work_unit_id'], 'reason': reason})
    return [a['work_unit_id'] for a in act]
