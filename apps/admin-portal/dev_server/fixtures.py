"""Labeled fixture data (provenance='mock') for building screens before distributed PM exists (ROADMAP: 포털은 1A부터
명시적으로 표시한 fixture로 병행 개발). Nothing here is a physics result.

Refuses to run unless UNIVERSE_ALLOW_MOCK=1. Credits for fixture verifications go through the real ledger code path,
so the invariants are exercised, but every resulting row is provenance='mock' and summed separately from live data.
"""
import hashlib
import json
import os
import random

from . import ledger
from .auth import create_account
from .db import canonical, new_id, now, tx

P = 'mock'


def _h(*parts):
    return hashlib.sha256('|'.join(map(str, parts)).encode()).hexdigest()


def seed(conn):
    if os.environ.get('UNIVERSE_ALLOW_MOCK') != '1':
        raise SystemExit('fixtures refused: set UNIVERSE_ALLOW_MOCK=1 (never in production)')
    if conn.execute("SELECT 1 FROM simulations WHERE provenance='mock'").fetchone():
        return 'already seeded'
    rnd = random.Random(7)
    with tx(conn):
        owners = [create_account(conn, 'user', f'fixture{i}@example.invalid', f'Fixture user {i}', 'fixture-password',
                                 provenance=P) for i in range(1, 5)]
        hw = [('macOS 15', 'arm64', 'Apple M2', 8, 16, None), ('Windows 11', 'x86_64', 'Ryzen 7 5800X', 16, 32, 'RTX 3070'),
              ('Ubuntu 24.04', 'x86_64', 'i7-12700', 12, 32, None), ('macOS 14', 'arm64', 'Apple M1', 8, 8, None),
              ('Windows 10', 'x86_64', 'i5-8400', 6, 16, 'GTX 1060'), ('Ubuntu 22.04', 'x86_64', 'Xeon E5-2680', 28, 64, None)]
        workers = []
        for i, (os_, arch, cpu, cores, mem, gpu) in enumerate(hw):
            wid = f'wkr_fixture{i + 1:02}'
            status = 'active' if i != 5 else 'suspended'
            conn.execute('INSERT INTO workers (id, owner_id, name, os, arch, cpu_model, cpu_cores, memory_gb, gpu, worker_version, status, '
                         'desired_state, activity, last_heartbeat, theoretical_gflops, measured_gflops, reliability, environment, provenance, created_at) '
                         "VALUES (?,?,?,?,?,?,?,?,?, '0.0-fixture', ?, ?, ?, ?, ?, ?, ?, 'dev', ?, ?)",
                         (wid, owners[i % 4], f'fixture-{i + 1}', os_, arch, cpu, cores, mem, gpu, status,
                          'started' if i < 4 else 'stopped', 'computing' if i < 3 else 'idle' if i == 3 else 'stopped',
                          now(-rnd.randint(5, 60)) if i < 4 else now(-7200), cores * 40.0, cores * 40.0 * rnd.uniform(.25, .45),
                          .99 if i != 4 else .82, P, now(-86400 * (7 - i))))
            conn.execute('INSERT INTO worker_settings (worker_id, version, consent_granted, consent_granted_at, settings_json, set_by, created_at) '
                         'VALUES (?, 1, ?, ?, ?, ?, ?)', (wid, int(i != 5), now(-86400) if i != 5 else None,
                                                         json.dumps({'preset': 'balanced', 'cpu_percent': 50, 'memory_gb': 2}), owners[i % 4], now(-86400)))
            conn.execute('INSERT INTO worker_acks (worker_id, applied_version, acked_at) VALUES (?, 1, ?)', (wid, now(-3600)))
            workers.append(wid)
        conn.execute("INSERT INTO worker_events (worker_id, kind, detail, provenance, created_at) VALUES "
                     "('wkr_fixture05', 'error', 'output hash mismatch against server recomputation', ?, ?)", (P, now(-1800)))

        cfg = {'box': 64.0, 'mesh': 64, 'particles': 32, 'omega_m': 0.315, 'omega_b': 0.049, 'h': 0.674, 'A_s': 2.1e-9,
               'n_s': 0.965, 'z_initial': 49.0, 'z_final': 0.0, 'steps': 100, 'seed': 42, 'sync_interval_steps': 1,
               'checkpoint_interval_steps': 5, 'buffer': 0, 'modules': ['dark_matter_gravity'],
               'options': {'gravity_solver': 'pm', 'initial_conditions': 'zeldovich_camb', 'time_integration': 'kdk_log_a',
                           'domain_decomposition': 'particle_chunks'}}
        sid, vid = 'sim_fixture01', 'ver_fixture01'
        grid = [.02 * (50 ** (i / 100)) for i in range(101)]
        conn.execute("INSERT INTO simulations (id, name, status, status_note, current_version_id, step, a, target_a, provenance, created_at, updated_at) "
                     "VALUES (?, 'FIXTURE distributed PM 32^3', 'running', 'fixture data, not a computation', ?, 3, ?, 1.0, ?, ?, ?)",
                     (sid, vid, grid[3], P, now(-7200), now()))
        conn.execute('INSERT INTO simulation_versions (id, simulation_id, number, config_json, config_hash, engine_build_id, reason, created_at) '
                     "VALUES (?, ?, 1, ?, ?, 'fixture-build', 'fixture', ?)", (vid, sid, canonical(cfg), _h(canonical(cfg)), now(-7200)))
        conn.execute("INSERT INTO domains (id, version_id, i, j, k, bounds_json, buffer) VALUES ('dom_fixture01', ?, 0, 0, 0, ?, 0)",
                     (vid, canonical({'lo': [0, 0, 0], 'hi': [64, 64, 64]})))
        for st in (1, 2):
            conn.execute('INSERT INTO checkpoints (id, simulation_id, version_id, step, a, state_hash, uri, provenance, created_at) '
                         'VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?)', (f'chk_fixture{st:02}', sid, vid, st, grid[st], _h('state', st), P, now(-3600 * (3 - st))))

        chunks = 4
        n = 32 ** 3 // chunks

        def wu(kind, step, part, status, runs_on='worker', cost=1.0):
            spec = {'simulation': sid, 'version': vid, 'kind': kind, 'step': step, 'a': [grid[step - 1], grid[step]], 'particles': part}
            wuid = 'wu_' + _h(canonical(spec))[:24]
            conn.execute('INSERT INTO work_units (id, simulation_id, version_id, kind, step, a_start, a_end, domain_id, particle_range, input_hash, '
                         'spec_json, cost_units, priority, status, runs_on, provenance, created_at, updated_at) '
                         "VALUES (?,?,?,?,?,?,?, 'dom_fixture01', ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)",
                         (wuid, sid, vid, kind, step, grid[step - 1], grid[step], part, _h('in', wuid), canonical(spec), cost, status,
                          runs_on, P, now(-3600 * (4 - step)), now()))
            return wuid

        def assign(wuid, worker, role, status, attempt=1, out=None, lease=None, reason=None):
            aid = new_id('asg')
            conn.execute('INSERT INTO assignments (id, work_unit_id, worker_id, role, attempt, lease_expires_at, status, end_reason, output_hash, '
                         "engine_build_id, wall_seconds, bytes_in, bytes_out, provenance, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?, 'fixture-build', ?, ?, ?, ?, ?, ?)",
                         (aid, wuid, worker, role, attempt, lease, status, reason, out, rnd.uniform(20, 90) if out else None,
                          n * 48 if out else None, n * 48 if out else None, P, now(-3000), now()))
            return aid

        def verify(wuid, orig, ver, passed, err):
            vid_ = new_id('ver')
            checks = {'mass_conservation': {'value': 2e-16, 'tolerance': 1e-12, 'passed': True},
                      'momentum_conservation': {'value': 3e-15, 'tolerance': 1e-12, 'passed': True},
                      'finite_values': {'passed': True}, 'id_set_unchanged': {'passed': True},
                      'output_match': {'max_rel_error': err, 'tolerance': 1e-12, 'passed': passed}}
            conn.execute('INSERT INTO verifications (id, work_unit_id, original_assignment_id, verifier_assignment_id, method, input_hash, '
                         'original_output_hash, reference_output_hash, engine_build_id, numerical_config_json, max_abs_error, max_rel_error, '
                         "tolerance, checks_json, verdict, decided_by, provenance, created_at, decided_at) VALUES (?,?,?,?, 'bitwise', ?, ?, ?, "
                         "'fixture-build', ?, ?, ?, 1e-12, ?, ?, 'system', ?, ?, ?)",
                         (vid_, wuid, orig, ver, _h('in', wuid), _h('out', wuid, passed), _h('out', wuid, True),
                          canonical({'fft': 'numpy.fft', 'threads': 1, 'float': 'float64'}), err * 64, err, canonical(checks),
                          'passed' if passed else 'failed', P, now(-2000), now(-1900)))
            return vid_

        active = workers[:5]
        for step in (1, 2, 3):
            mass = [wu('mass_assignment', step, f'{c * n}-{(c + 1) * n - 1}', 'blocked') for c in range(chunks)]
            field = wu('field_solve', step, None, 'blocked', 'server', 0.0)
            kicks = [wu('kick_drift', step, f'{c * n}-{(c + 1) * n - 1}', 'blocked') for c in range(chunks)]
            for m in mass:
                conn.execute('INSERT INTO work_unit_deps VALUES (?, ?)', (field, m))
            for k in kicks:
                conn.execute('INSERT INTO work_unit_deps VALUES (?, ?)', (k, field))
            if step < 3:
                for c, w in enumerate(mass + kicks):
                    worker = active[(c + step) % 5]
                    bad = worker == 'wkr_fixture05' and step == 2
                    a = assign(w, worker, 'compute', 'submitted', out=_h('out', w, not bad))
                    if bad:
                        verify(w, a, None, False, 3.1e-3)
                        a2 = assign(w, active[(c + step + 1) % 5], 'compute', 'submitted', attempt=2, out=_h('out', w, True),
                                    reason='retry after failed verification')
                        v = verify(w, a2, None, True, 0.0)
                    else:
                        v = verify(w, a, None, True, 0.0)
                    conn.execute("UPDATE work_units SET status='verified' WHERE id=?", (w,))
                    ledger.issue_for_verification(conn, v)
                conn.execute("UPDATE work_units SET status='verified' WHERE id=?", (field,))
            else:
                states = ['verified', 'verifying', 'leased', 'leased']
                for c, (m, s) in enumerate(zip(mass, states)):
                    worker = active[c]
                    if s == 'verified':
                        v = verify(m, assign(m, worker, 'compute', 'submitted', out=_h('out', m, True)), None, True, 0.0)
                        conn.execute("UPDATE work_units SET status='verified' WHERE id=?", (m,))
                        ledger.issue_for_verification(conn, v)
                    elif s == 'verifying':
                        assign(m, worker, 'compute', 'submitted', out=_h('out', m, True))
                        conn.execute("UPDATE work_units SET status='verifying' WHERE id=?", (m,))
                    else:
                        if c == 3:
                            assign(m, 'wkr_fixture06', 'compute', 'expired', reason='lease deadline passed (worker went offline)')
                        assign(m, worker, 'compute', 'leased', attempt=2 if c == 3 else 1, lease=now(900))
                        conn.execute("UPDATE work_units SET status='leased' WHERE id=?", (m,))
        for name, base, spread in (('active_workers', 4, 1), ('wu_completed_per_min', 3, 2), ('effective_gflops', 600, 120),
                                   ('verification_pass_rate', .97, .03), ('server_load', .6, .3), ('network_mb_per_min', 8, 4)):
            for i in range(24 * 12):
                conn.execute('INSERT INTO metrics (name, ts, value, provenance) VALUES (?, ?, ?, ?)',
                             (name, now(-300 * (24 * 12 - i)), max(0, base + rnd.uniform(-spread, spread)), P))
    return 'seeded'
