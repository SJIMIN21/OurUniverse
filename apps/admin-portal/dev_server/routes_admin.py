"""Admin API, /v1/admin/*. Every route declares a permission; every change writes an audit event in the same transaction."""
import json
import os
import shutil
from pathlib import Path

import numpy as np
from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import FileResponse

from . import ledger
from . import audit
from .auth import admin, context, get_conn, sign_in, token_hash
from .common import decode, get_or_404, listing, need_confirm, need_reason
from .db import canonical, new_id, now, row, rows, tx
from .engine_info import CAPABILITIES, RESULTS, normalized, sha256_file, status as engine_status, validate_config
from .errors import ApiError

router = APIRouter(prefix='/v1/admin')
Conn = Depends(get_conn)
Ctx = Depends(context)

# ---------------------------------------------------------------- auth


@router.post('/auth/signin')
def admin_signin(body: dict = Body(...), conn=Conn, ctx=Ctx):
    with tx(conn):
        token, acc = sign_in(conn, 'admin', body.get('email', ''), body.get('password', ''))
        audit.record(conn, {'id': acc['id'], 'roles': []}, 'admin.signin', 'account', acc['id'], request=ctx)
    return {'token': token, 'account_id': acc['id']}


@router.post('/auth/signout')
def admin_signout(request: Request, me=admin('read'), conn=Conn):
    token = request.headers.get('authorization', '')[7:].strip()
    conn.execute('DELETE FROM sessions WHERE token_hash = ?', (token_hash(token),))
    return {'ok': True}


@router.get('/me')
def admin_me(me=admin('read')):
    from .auth import permissions
    from . import mock_compute
    return {**me, 'permissions': sorted(permissions(me['roles'])), 'dev_mock_compute': mock_compute.enabled()}


# ---------------------------------------------------------------- engine


@router.get('/engine/capabilities')
def capabilities(me=admin('read')):
    return {**CAPABILITIES, 'provenance': 'live'}


@router.get('/engine/status')
def admin_engine_status(me=admin('read')):
    return engine_status()


@router.get('/engine/remote-validation')
def admin_remote_validation(me=admin('read')):
    from . import remote_pm
    rep = remote_pm.report()
    if rep is None:
        raise ApiError(404, 'not_found', 'results/phase-2b is not present; run scripts/dev-portals.sh --fetch.')
    return rep


# ---------------------------------------------------------------- network overview


def _counts(conn, prov):
    one = lambda sql, *a: conn.execute(sql, (prov, *a)).fetchone()[0] or 0
    wu = {r['status']: r['n'] for r in conn.execute(
        'SELECT status, COUNT(*) n FROM work_units WHERE provenance = ? GROUP BY status', (prov,))}
    verdicts = {r['verdict']: r['n'] for r in conn.execute(
        'SELECT verdict, COUNT(*) n FROM verifications WHERE provenance = ? GROUP BY verdict', (prov,))}
    decided = verdicts.get('passed', 0) + verdicts.get('failed', 0) + verdicts.get('rejected', 0)
    ended = one("SELECT COUNT(*) FROM assignments WHERE provenance=? AND status IN ('submitted','expired','reassigned')")
    failed = one("SELECT COUNT(*) FROM assignments WHERE provenance=? AND status IN ('expired','reassigned')")
    active_cut = now(-120)
    return {
        'provenance': prov,
        'registered_workers': one("SELECT COUNT(*) FROM workers WHERE provenance=? AND status != 'pending_pairing'"),
        'active_workers': one("SELECT COUNT(*) FROM workers WHERE provenance=? AND status='active' AND last_heartbeat >= ?", active_cut),
        'available_cpu_cores': one("SELECT SUM(cpu_cores) FROM workers WHERE provenance=? AND status='active' "
                                   "AND desired_state='started' AND last_heartbeat >= ?", active_cut),
        'gpu_workers_reported': one("SELECT COUNT(*) FROM workers WHERE provenance=? AND gpu IS NOT NULL AND gpu != ''"),
        'gpu_note': 'GPUs are reported by workers; the engine runs CPU only (phase 1B)',
        'theoretical_gflops': one("SELECT SUM(theoretical_gflops) FROM workers WHERE provenance=? AND status='active'"),
        'effective_gflops': one("SELECT SUM(measured_gflops) FROM workers WHERE provenance=? AND status='active'"),
        'work_units': {'pending': wu.get('blocked', 0) + wu.get('ready', 0), 'running': wu.get('leased', 0),
                       'awaiting_verification': wu.get('submitted', 0) + wu.get('verifying', 0),
                       'completed': wu.get('verified', 0), 'rejected': wu.get('rejected', 0)},
        'verification_pass_rate': (verdicts.get('passed', 0) / decided) if decided else None,
        'task_failure_rate': (failed / ended) if ended else None,
    }


def _server_resources(conn):
    load = os.getloadavg() if hasattr(os, 'getloadavg') else (None, None, None)
    disk = shutil.disk_usage(RESULTS.parent)
    db_path = Path(conn.execute('PRAGMA database_list').fetchone()['file'] or '')
    traffic = conn.execute('SELECT COALESCE(SUM(bytes_out),0) b, COUNT(*) n FROM api_log WHERE ts >= ?', (now(-3600),)).fetchone()
    return {'provenance': 'live', 'load_avg_1m': load[0], 'cpu_count': os.cpu_count(),
            'disk_total_bytes': disk.total, 'disk_used_bytes': disk.used,
            'db_bytes': db_path.stat().st_size if db_path.is_file() else None,
            'results_bytes': sum(f.stat().st_size for f in RESULTS.rglob('*') if f.is_file()) if RESULTS.exists() else 0,
            'api_bytes_out_last_hour': traffic['b'], 'api_requests_last_hour': traffic['n'],
            'network_note': 'API response bytes; worker data transfer is counted once workers exchange real data'}


@router.get('/network')
def network(me=admin('read'), conn=Conn):
    return {'live': _counts(conn, 'live'), 'mock': _counts(conn, 'mock'), 'server': _server_resources(conn),
            'provenance': 'mixed'}


@router.get('/metrics')
def metrics(name: str, hours: int = 24, provenance: str = 'live', me=admin('read'), conn=Conn):
    pts = rows(conn.execute('SELECT ts, value FROM metrics WHERE name=? AND provenance=? AND ts >= ? ORDER BY ts',
                            (name, provenance, now(-hours * 3600))))
    return {'name': name, 'points': pts, 'provenance': provenance}


# ---------------------------------------------------------------- simulations

TRANSITIONS = {
    'start': ({'draft'}, 'queued'),
    'pause': ({'queued', 'running'}, 'paused'),
    'resume': ({'paused'}, 'queued'),
    'cancel': ({'draft', 'queued', 'running', 'paused'}, 'cancelled'),
}
WAITING_NOTE = 'Queued: distributed execution arrives with ROADMAP stage 2; no worker can run this yet.'


def _create_version(conn, sim_id, cfg, me, reason, parent=None, checkpoint=None):
    n = (conn.execute('SELECT MAX(number) FROM simulation_versions WHERE simulation_id=?', (sim_id,)).fetchone()[0] or 0) + 1
    vid = new_id('ver')
    import hashlib
    conn.execute('INSERT INTO simulation_versions (id, simulation_id, number, config_json, config_hash, engine_build_id, '
                 'parent_version_id, from_checkpoint_id, reason, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                 (vid, sim_id, n, canonical(cfg), hashlib.sha256(canonical(cfg).encode()).hexdigest(),
                  engine_status()['current_build']['build_id'], parent, checkpoint, reason, me['id'], now()))
    conn.execute("INSERT INTO domains (id, version_id, i, j, k, bounds_json, buffer) VALUES (?,?,0,0,0,?,0)",
                 (new_id('dom'), vid, canonical({'lo': [0, 0, 0], 'hi': [cfg['box']] * 3})))
    conn.execute('UPDATE simulations SET current_version_id=?, updated_at=? WHERE id=?', (vid, now(), sim_id))
    return vid


def _new_simulation(conn, name, cfg, me, reason, parent=None):
    errs = validate_config(cfg)
    if errs:
        raise ApiError(422, 'invalid_config', 'Configuration rejected by engine capabilities.', errs)
    cfg = normalized(cfg)
    sid = new_id('sim')
    conn.execute('INSERT INTO simulations (id, name, status, step, a, target_a, created_by, provenance, created_at, updated_at) '
                 "VALUES (?, ?, 'draft', 0, ?, ?, ?, 'live', ?, ?)",
                 (sid, name, 1 / (1 + cfg['z_initial']), 1 / (1 + cfg['z_final']), me['id'], now(), now()))
    vid = _create_version(conn, sid, cfg, me, reason, parent)
    return sid, vid, cfg


def _sim_detail(conn, sid):
    s = get_or_404(conn, 'simulations', sid, 'simulation')
    s['versions'] = [decode(v, 'config_json') for v in rows(conn.execute(
        'SELECT * FROM simulation_versions WHERE simulation_id=? ORDER BY number', (sid,)))]
    s['config'] = next((v['config'] for v in s['versions'] if v['id'] == s['current_version_id']), None)
    s['checkpoints'] = rows(conn.execute('SELECT * FROM checkpoints WHERE simulation_id=? ORDER BY step', (sid,)))
    s['domains'] = [decode(d, 'bounds_json') for d in rows(conn.execute(
        'SELECT * FROM domains WHERE version_id=?', (s['current_version_id'],)))]
    s['progress'] = {r['status']: r['n'] for r in conn.execute(
        'SELECT status, COUNT(*) n FROM work_units WHERE simulation_id=? GROUP BY status', (sid,))}
    s['steps'] = rows(conn.execute(
        "SELECT step, MIN(a_start) a_start, MAX(a_end) a_end, COUNT(*) total, "
        "SUM(status='verified') verified, SUM(status IN ('blocked','ready')) waiting, SUM(status='leased') running "
        "FROM work_units WHERE simulation_id=? AND kind != 'diagnostic' GROUP BY step ORDER BY step", (sid,)))
    s['config_locked'] = s['status'] not in ('draft',)
    return s


@router.post('/simulations/validate')
def validate(body: dict = Body(...), me=admin('read')):
    errs = validate_config(body.get('config') or {})
    return {'ok': not errs, 'errors': errs, 'normalized': None if errs else normalized(body.get('config') or {})}


@router.get('/simulations')
def list_simulations(me=admin('read'), conn=Conn):
    return listing(rows(conn.execute('SELECT * FROM simulations ORDER BY created_at DESC')))


@router.post('/simulations', status_code=201)
def create_simulation(body: dict = Body(...), me=admin('sim:control'), conn=Conn, ctx=Ctx):
    name = (body.get('name') or '').strip()
    if not name:
        raise ApiError(422, 'name_required', 'Simulation name is required.')
    with tx(conn):
        sid, vid, cfg = _new_simulation(conn, name, body.get('config') or {}, me, body.get('reason') or 'create')
        audit.record(conn, me, 'simulation.create', 'simulation', sid, after={'name': name, 'version': vid, 'config': cfg},
                     reason=body.get('reason'), request=ctx)
    return {'simulation_id': sid, 'version_id': vid}


@router.post('/dev/mock-simulations', status_code=201)
def create_mock_simulation(body: dict = Body(default={}), me=admin('sim:control'), conn=Conn, ctx=Ctx):
    """DEV ONLY (UNIVERSE_ALLOW_MOCK=1): a simulation whose work is the mock hash task, so the whole worker, verification
    and ledger path can be exercised before Codex's Coordinator exists. Everything it produces is provenance='mock'."""
    from . import mock_compute
    if not mock_compute.enabled():
        raise ApiError(403, 'mock_disabled', 'Mock compute is off. Start the dev server with UNIVERSE_ALLOW_MOCK=1.')
    steps = body.get('steps', 4)
    if not isinstance(steps, int) or not 1 <= steps <= 100:
        raise ApiError(422, 'invalid_steps', 'steps must be an integer from 1 to 100.')
    with tx(conn):
        sid, vid, cfg = mock_compute.create_simulation(conn, me, body.get('name'), steps=steps)
        audit.record(conn, me, 'simulation.create_mock', 'simulation', sid, after={'version': vid, 'config': cfg},
                     reason=body.get('reason') or 'dev mock compute', request=ctx)
    return {'simulation_id': sid, 'version_id': vid, 'provenance': 'mock'}


@router.get('/simulations/{sid}')
def get_simulation(sid: str, me=admin('read'), conn=Conn):
    return _sim_detail(conn, sid)


@router.post('/simulations/{sid}/actions/{action}')
def simulation_action(sid: str, action: str, body: dict = Body(default={}), me=admin('sim:control'), conn=Conn, ctx=Ctx):
    if action not in TRANSITIONS:
        raise ApiError(404, 'unknown_action', f'Unknown action {action}.')
    reason = need_reason(body)
    with tx(conn):
        s = get_or_404(conn, 'simulations', sid, 'simulation')
        allowed, target = TRANSITIONS[action]
        if s['status'] not in allowed:
            raise ApiError(409, 'invalid_transition', f'Cannot {action} a {s["status"]} simulation.',
                           {'from': s['status'], 'allowed_from': sorted(allowed)})
        if action == 'cancel':
            need_confirm(body, s['name'], 'simulation name')
        note = WAITING_NOTE if target == 'queued' and s['provenance'] == 'live' else s['status_note']
        if s['provenance'] != 'live' and action in ('start', 'resume'):
            target = 'running'
        conn.execute('UPDATE simulations SET status=?, status_note=?, updated_at=? WHERE id=?', (target, note, now(), sid))
        if action == 'cancel':
            conn.execute("UPDATE assignments SET status='cancelled', end_reason='simulation cancelled', updated_at=? "
                         "WHERE status IN ('pending','leased') AND work_unit_id IN (SELECT id FROM work_units WHERE simulation_id=?)",
                         (now(), sid))
        audit.record(conn, me, f'simulation.{action}', 'simulation', sid, before={'status': s['status']},
                     after={'status': target}, reason=reason, request=ctx)
    return _sim_detail(conn, sid)


@router.post('/simulations/{sid}/restart')
def restart(sid: str, body: dict = Body(...), me=admin('sim:control'), conn=Conn, ctx=Ctx):
    reason = need_reason(body)
    with tx(conn):
        s = get_or_404(conn, 'simulations', sid, 'simulation')
        need_confirm(body, s['name'], 'simulation name')
        cp = get_or_404(conn, 'checkpoints', body.get('checkpoint_id'), 'checkpoint')
        if cp['simulation_id'] != sid:
            raise ApiError(409, 'checkpoint_mismatch', 'Checkpoint belongs to another simulation.')
        cfg = json.loads(conn.execute('SELECT config_json FROM simulation_versions WHERE id=?',
                                      (cp['version_id'],)).fetchone()[0])
        vid = _create_version(conn, sid, cfg, me, reason, parent=cp['version_id'], checkpoint=cp['id'])
        conn.execute('UPDATE simulations SET status=?, step=?, a=?, status_note=?, updated_at=? WHERE id=?',
                     ('queued', cp['step'], cp['a'], WAITING_NOTE if s['provenance'] == 'live' else None, now(), sid))
        audit.record(conn, me, 'simulation.restart_from_checkpoint', 'simulation', sid,
                     before={'status': s['status'], 'version': s['current_version_id']},
                     after={'version': vid, 'checkpoint': cp['id'], 'step': cp['step']}, reason=reason, request=ctx)
    return _sim_detail(conn, sid)


@router.post('/simulations/{sid}/branch', status_code=201)
def branch(sid: str, body: dict = Body(...), me=admin('sim:control'), conn=Conn, ctx=Ctx):
    """Physical settings never change in place. A changed configuration becomes a new simulation linked to its parent version."""
    reason = need_reason(body)
    with tx(conn):
        s = _sim_detail(conn, sid)
        cfg = {**s['config'], **(body.get('config_patch') or {})}
        name = body.get('name') or f'{s["name"]} (branch)'
        new_sid, vid, cfg = _new_simulation(conn, name, cfg, me, reason, parent=s['current_version_id'])
        audit.record(conn, me, 'simulation.branch', 'simulation', new_sid,
                     after={'parent_simulation': sid, 'parent_version': s['current_version_id'], 'config_patch': body.get('config_patch')},
                     reason=reason, request=ctx)
    return {'simulation_id': new_sid, 'version_id': vid}


@router.post('/simulations/{sid}/duplicate', status_code=201)
def duplicate(sid: str, body: dict = Body(default={}), me=admin('sim:control'), conn=Conn, ctx=Ctx):
    with tx(conn):
        s = _sim_detail(conn, sid)
        new_sid, vid, _ = _new_simulation(conn, body.get('name') or f'{s["name"]} (copy)', s['config'], me, 'duplicate')
        audit.record(conn, me, 'simulation.duplicate', 'simulation', new_sid, after={'source': sid}, request=ctx)
    return {'simulation_id': new_sid, 'version_id': vid}


@router.get('/simulations/{sid}/exports')
def exports(sid: str, me=admin('read'), conn=Conn):
    s = _sim_detail(conn, sid)
    return listing([{**c, 'download': c['uri']} for c in s['checkpoints']],
                   note='Exports are the simulation checkpoints (HDF5). None exist until the simulation runs.')


@router.get('/simulations/{sid}/dag')
def dag(sid: str, step: int | None = None, me=admin('read'), conn=Conn):
    get_or_404(conn, 'simulations', sid, 'simulation')
    if step is None:
        step = conn.execute("SELECT MAX(step) FROM work_units WHERE simulation_id=? AND status != 'blocked'", (sid,)).fetchone()[0]
    nodes = rows(conn.execute(
        'SELECT w.id, w.kind, w.step, w.status, w.runs_on, w.particle_range, w.provenance, '
        "(SELECT worker_id FROM assignments a WHERE a.work_unit_id=w.id AND a.role='compute' ORDER BY attempt DESC LIMIT 1) worker_id "
        'FROM work_units w WHERE simulation_id=? AND step=? ORDER BY kind, particle_range', (sid, step)))
    ids = {n['id'] for n in nodes}
    edges = [{'from': r['depends_on'], 'to': r['work_unit_id']} for r in conn.execute('SELECT work_unit_id, depends_on FROM work_unit_deps')
             if r['work_unit_id'] in ids and r['depends_on'] in ids]
    return {'step': step, 'nodes': nodes, 'edges': edges, 'provenance': listing(nodes)['provenance']}


# ---------------------------------------------------------------- workers


def _worker_summary(conn, w):
    w = dict(w)
    w.pop('token_hash', None)
    st = conn.execute('SELECT * FROM worker_settings WHERE worker_id=? ORDER BY version DESC LIMIT 1', (w['id'],)).fetchone()
    ack = conn.execute('SELECT * FROM worker_acks WHERE worker_id=?', (w['id'],)).fetchone()
    w['consent'] = {'granted': bool(st['consent_granted']), 'granted_at': st['consent_granted_at'],
                    'limits': json.loads(st['settings_json']), 'settings_version': st['version'],
                    'applied_settings_version': ack['applied_version'] if ack else None} if st else None
    cur = conn.execute("SELECT a.work_unit_id, w.kind, w.step FROM assignments a JOIN work_units w ON w.id=a.work_unit_id "
                       "WHERE a.worker_id=? AND a.status='leased' ORDER BY a.created_at DESC LIMIT 1", (w['id'],)).fetchone()
    w['assigned_work_unit'] = dict(cur) if cur else None
    return w


@router.get('/workers')
def list_workers(status: str | None = None, me=admin('read'), conn=Conn):
    q, a = 'SELECT * FROM workers', []
    if status:
        q, a = q + ' WHERE status=?', [status]
    return listing([_worker_summary(conn, w) for w in conn.execute(q + ' ORDER BY created_at', a)])


@router.get('/workers/{wid}')
def get_worker(wid: str, me=admin('read'), conn=Conn):
    w = _worker_summary(conn, get_or_404(conn, 'workers', wid, 'worker'))
    w['events'] = rows(conn.execute('SELECT * FROM worker_events WHERE worker_id=? ORDER BY id DESC LIMIT 100', (wid,)))
    w['assignments'] = rows(conn.execute(
        'SELECT a.*, w.kind, w.step FROM assignments a JOIN work_units w ON w.id=a.work_unit_id WHERE a.worker_id=? '
        'ORDER BY a.created_at DESC LIMIT 100', (wid,)))
    w['validation_history'] = rows(conn.execute(
        'SELECT v.id, v.work_unit_id, v.verdict, v.max_rel_error, v.created_at, '
        "CASE WHEN a1.worker_id=? THEN 'original' ELSE 'verifier' END role FROM verifications v "
        'JOIN assignments a1 ON a1.id=v.original_assignment_id LEFT JOIN assignments a2 ON a2.id=v.verifier_assignment_id '
        'WHERE a1.worker_id=? OR a2.worker_id=? ORDER BY v.created_at DESC LIMIT 100', (wid, wid, wid)))
    hist = w['validation_history']
    w['reliability_stats'] = {'verifications': len(hist), 'passed': sum(h['verdict'] == 'passed' for h in hist),
                              'failed': sum(h['verdict'] in ('failed', 'rejected') for h in hist),
                              'expired_leases': sum(a['status'] == 'expired' for a in w['assignments'])}
    return w


def _release_assignments(conn, where, args, reason):
    """Expire live leases and put their work units back to ready. Returns affected work unit ids."""
    act = rows(conn.execute(f"SELECT id, work_unit_id FROM assignments WHERE status IN ('pending','leased') AND {where}", args))
    for a in act:
        conn.execute("UPDATE assignments SET status='reassigned', end_reason=?, updated_at=? WHERE id=?", (reason, now(), a['id']))
        conn.execute("UPDATE work_units SET status='ready', updated_at=? WHERE id=? AND status IN ('leased','verifying')",
                     (now(), a['work_unit_id']))
    return sorted({a['work_unit_id'] for a in act})


@router.post('/workers/{wid}/actions/{action}')
def worker_action(wid: str, action: str, body: dict = Body(default={}), request: Request = None, conn=Conn, ctx=Ctx,
                  me=admin('worker:control')):
    reason = need_reason(body)
    with tx(conn):
        w = get_or_404(conn, 'workers', wid, 'worker')
        before = {'status': w['status']}
        result = {}
        if action == 'suspend':
            if w['status'] != 'active':
                raise ApiError(409, 'invalid_transition', f'Worker is {w["status"]}.')
            conn.execute("UPDATE workers SET status='suspended' WHERE id=?", (wid,))
        elif action == 'resume':
            if w['status'] != 'suspended':
                raise ApiError(409, 'invalid_transition', f'Worker is {w["status"]}.')
            conn.execute("UPDATE workers SET status='active' WHERE id=?", (wid,))
        elif action == 'quarantine':
            need_confirm(body, wid, 'worker id')
            if w['status'] == 'quarantined':
                raise ApiError(409, 'invalid_transition', 'Already quarantined.')
            conn.execute("UPDATE workers SET status='quarantined' WHERE id=?", (wid,))
            result['reassigned_work_units'] = _release_assignments(conn, 'worker_id=?', (wid,), 'worker quarantined')
        elif action == 'unquarantine':
            from .auth import permissions
            if 'worker:unquarantine' not in permissions(me['roles']):
                raise ApiError(403, 'forbidden', 'Only security_admin can lift a quarantine.')
            if w['status'] != 'quarantined':
                raise ApiError(409, 'invalid_transition', f'Worker is {w["status"]}.')
            conn.execute("UPDATE workers SET status='suspended' WHERE id=?", (wid,))
        elif action == 'reassign':
            result['reassigned_work_units'] = _release_assignments(conn, 'worker_id=?', (wid,), 'admin reassignment')
        elif action == 'diagnose':
            st = conn.execute('SELECT consent_granted, settings_json FROM worker_settings WHERE worker_id=? '
                              'ORDER BY version DESC LIMIT 1', (wid,)).fetchone()
            if not st or not st['consent_granted']:
                raise ApiError(409, 'consent_required', 'The owner has not granted consent; no task can be sent.')
            if w['status'] != 'active' or w['desired_state'] != 'started':
                raise ApiError(409, 'worker_not_started', 'Workers compute only while their owner has started them.')
            sim = conn.execute("SELECT id, current_version_id FROM simulations WHERE provenance=? ORDER BY created_at LIMIT 1",
                               (w['provenance'],)).fetchone()
            if sim is None:
                raise ApiError(409, 'no_simulation', 'A diagnostic task needs a simulation of the same provenance.')
            spec = {'kind': 'diagnostic', 'worker': wid, 'requested_at': now(), 'limits': json.loads(st['settings_json'])}
            import hashlib
            wuid = 'wu_' + hashlib.sha256(canonical(spec).encode()).hexdigest()[:24]
            conn.execute("INSERT INTO work_units (id, simulation_id, version_id, kind, step, spec_json, cost_units, status, provenance, "
                         "created_at, updated_at) VALUES (?, ?, ?, 'diagnostic', 0, ?, 0.1, 'ready', ?, ?, ?)",
                         (wuid, sim['id'], sim['current_version_id'], canonical(spec), w['provenance'], now(), now()))
            conn.execute("INSERT INTO assignments (id, work_unit_id, worker_id, role, attempt, status, provenance, created_at, updated_at) "
                         "VALUES (?, ?, ?, 'compute', 1, 'pending', ?, ?, ?)", (new_id('asg'), wuid, wid, w['provenance'], now(), now()))
            result['work_unit_id'] = wuid
        else:
            raise ApiError(404, 'unknown_action', f'Unknown action {action}.')
        conn.execute('INSERT INTO worker_events (worker_id, kind, detail, provenance, created_at) VALUES (?, ?, ?, ?, ?)',
                     (wid, 'admin', f'{action}: {reason}', w['provenance'], now()))
        after = {'status': conn.execute('SELECT status FROM workers WHERE id=?', (wid,)).fetchone()[0], **result}
        audit.record(conn, me, f'worker.{action}', 'worker', wid, before=before, after=after, reason=reason, request=ctx)
    return {'worker': get_worker(wid, me, conn), **result}


# ---------------------------------------------------------------- scheduler


@router.get('/work-units')
def list_work_units(status: str | None = None, simulation_id: str | None = None, kind: str | None = None,
                    step: int | None = None, limit: int = 500, me=admin('read'), conn=Conn):
    q = ('SELECT w.*, (SELECT COUNT(*) FROM assignments a WHERE a.work_unit_id=w.id) attempts, '
         "(SELECT worker_id FROM assignments a WHERE a.work_unit_id=w.id AND a.status='leased' LIMIT 1) leased_to, "
         "(SELECT lease_expires_at FROM assignments a WHERE a.work_unit_id=w.id AND a.status='leased' LIMIT 1) lease_expires_at "
         'FROM work_units w WHERE 1=1')
    a = []
    for col, val in (('status', status), ('simulation_id', simulation_id), ('kind', kind), ('step', step)):
        if val is not None:
            q += f' AND w.{col}=?'
            a.append(val)
    items = [decode(r, 'spec_json') for r in rows(conn.execute(q + ' ORDER BY w.priority DESC, w.step, w.kind LIMIT ?', a + [limit]))]
    return listing(items)


@router.get('/work-units/{wuid}')
def get_work_unit(wuid: str, me=admin('read'), conn=Conn):
    w = decode(get_or_404(conn, 'work_units', wuid, 'work unit'), 'spec_json')
    w['depends_on'] = [r[0] for r in conn.execute('SELECT depends_on FROM work_unit_deps WHERE work_unit_id=?', (wuid,))]
    w['dependents'] = [r[0] for r in conn.execute('SELECT work_unit_id FROM work_unit_deps WHERE depends_on=?', (wuid,))]
    w['assignments'] = rows(conn.execute('SELECT * FROM assignments WHERE work_unit_id=? ORDER BY created_at', (wuid,)))
    w['verifications'] = [decode(v, 'checks_json', 'numerical_config_json') for v in rows(conn.execute(
        'SELECT * FROM verifications WHERE work_unit_id=? ORDER BY created_at', (wuid,)))]
    w['credits'] = rows(conn.execute('SELECT * FROM ledger_entries WHERE work_unit_id=? ORDER BY seq', (wuid,)))
    return w


@router.patch('/work-units/{wuid}')
def set_priority(wuid: str, body: dict = Body(...), me=admin('sched:write'), conn=Conn, ctx=Ctx):
    reason = need_reason(body)
    if not isinstance(body.get('priority'), int):
        raise ApiError(422, 'priority_required', 'priority must be an integer.')
    with tx(conn):
        w = get_or_404(conn, 'work_units', wuid, 'work unit')
        conn.execute('UPDATE work_units SET priority=?, updated_at=? WHERE id=?', (body['priority'], now(), wuid))
        audit.record(conn, me, 'work_unit.priority', 'work_unit', wuid, before={'priority': w['priority']},
                     after={'priority': body['priority']}, reason=reason, request=ctx)
    return get_work_unit(wuid, me, conn)


@router.post('/work-units/{wuid}/reassign')
def reassign(wuid: str, body: dict = Body(...), me=admin('sched:write'), conn=Conn, ctx=Ctx):
    reason = need_reason(body)
    with tx(conn):
        w = get_or_404(conn, 'work_units', wuid, 'work unit')
        if w['status'] in ('verified',):
            raise ApiError(409, 'invalid_transition', 'A verified work unit is final.')
        ids = _release_assignments(conn, 'work_unit_id=?', (wuid,), 'admin reassignment')
        if w['status'] == 'rejected':
            conn.execute("UPDATE work_units SET status='ready', updated_at=? WHERE id=?", (now(), wuid))
        audit.record(conn, me, 'work_unit.reassign', 'work_unit', wuid, before={'status': w['status']},
                     after={'released': ids}, reason=reason, request=ctx)
    return get_work_unit(wuid, me, conn)


def sweep_expired_leases(conn):
    """System task: expired leases go back to the queue so a vanished worker never blocks a step."""
    with tx(conn):
        expired = rows(conn.execute("SELECT id, work_unit_id, worker_id FROM assignments WHERE status='leased' AND lease_expires_at < ?",
                                    (now(),)))
        for a in expired:
            conn.execute("UPDATE assignments SET status='expired', end_reason='lease deadline passed', updated_at=? WHERE id=?",
                         (now(), a['id']))
            conn.execute("UPDATE work_units SET status='ready', updated_at=? WHERE id=? AND status='leased'", (now(), a['work_unit_id']))
            audit.record(conn, None, 'assignment.expire', 'assignment', a['id'],
                         after={'work_unit': a['work_unit_id'], 'worker': a['worker_id']})
    return len(expired)


# ---------------------------------------------------------------- verification


@router.get('/verifications')
def list_verifications(verdict: str | None = None, me=admin('read'), conn=Conn):
    q = ('SELECT v.*, w.kind, w.step, a1.worker_id original_worker, a2.worker_id verifier_worker FROM verifications v '
         'JOIN work_units w ON w.id=v.work_unit_id JOIN assignments a1 ON a1.id=v.original_assignment_id '
         'LEFT JOIN assignments a2 ON a2.id=v.verifier_assignment_id')
    a = []
    if verdict:
        q, a = q + ' WHERE v.verdict=?', [verdict]
    return listing([decode(r, 'checks_json', 'numerical_config_json') for r in rows(conn.execute(q + ' ORDER BY v.created_at DESC', a))])


@router.get('/verifications/{vid}')
def get_verification(vid: str, me=admin('read'), conn=Conn):
    v = decode(get_or_404(conn, 'verifications', vid, 'verification'), 'checks_json', 'numerical_config_json')
    v['original_assignment'] = row(conn.execute('SELECT * FROM assignments WHERE id=?', (v['original_assignment_id'],)).fetchone())
    v['verifier_assignment'] = row(conn.execute('SELECT * FROM assignments WHERE id=?', (v['verifier_assignment_id'],)).fetchone())
    v['work_unit'] = decode(get_or_404(conn, 'work_units', v['work_unit_id']), 'spec_json')
    v['credits'] = rows(conn.execute('SELECT * FROM ledger_entries WHERE verification_id=? ORDER BY seq', (vid,)))
    v['investigations'] = rows(conn.execute('SELECT * FROM investigations WHERE verification_id=?', (vid,)))
    v['applicable_checks'] = [k for k, mods in CAPABILITIES['diagnostics'].items()
                              if '*' in mods or 'dark_matter_gravity' in mods]
    return v


@router.post('/work-units/{wuid}/recompute')
def recompute(wuid: str, body: dict = Body(...), me=admin('verify:control'), conn=Conn, ctx=Ctx):
    """Queue an independent recomputation. The scheduler must give it to a worker of a different owner."""
    reason = need_reason(body)
    with tx(conn):
        w = get_or_404(conn, 'work_units', wuid, 'work unit')
        if w['runs_on'] != 'worker':
            raise ApiError(409, 'server_task', 'Server tasks are recomputed by the server validator.')
        n = conn.execute('SELECT COUNT(*) FROM assignments WHERE work_unit_id=?', (wuid,)).fetchone()[0]
        aid = new_id('asg')
        conn.execute("INSERT INTO assignments (id, work_unit_id, worker_id, role, attempt, status, end_reason, provenance, created_at, updated_at) "
                     "VALUES (?, ?, NULL, 'verification', ?, 'pending', 'independent recomputation requested', ?, ?, ?)",
                     (aid, wuid, n + 1, w['provenance'], now(), now()))
        if w['status'] in ('submitted',):
            conn.execute("UPDATE work_units SET status='verifying', updated_at=? WHERE id=?", (now(), wuid))
        audit.record(conn, me, 'verification.recompute_requested', 'work_unit', wuid, after={'assignment': aid},
                     reason=reason, request=ctx)
    return {'assignment_id': aid, 'note': 'Runs when a worker of a different owner leases it (ROADMAP stage 2 scheduler).'}


@router.post('/verifications/{vid}/reject')
def reject(vid: str, body: dict = Body(...), me=admin('verify:control'), conn=Conn, ctx=Ctx):
    """Reject a result. Credited results cannot be silently rejected: they need a ledger correction."""
    reason = need_reason(body)
    with tx(conn):
        v = get_or_404(conn, 'verifications', vid, 'verification')
        need_confirm(body, v['work_unit_id'], 'work unit id')
        if v['verdict'] == 'rejected':
            raise ApiError(409, 'invalid_transition', 'Already rejected.')
        if conn.execute("SELECT 1 FROM ledger_entries WHERE verification_id=? AND kind != 'correction'", (vid,)).fetchone():
            raise ApiError(409, 'credited_use_correction',
                           'Credit was issued for this result. Open a ledger correction (two admins) first.')
        conn.execute("UPDATE verifications SET verdict='rejected', decided_by='admin', decided_at=? WHERE id=?", (now(), vid))
        conn.execute("UPDATE work_units SET status='ready', updated_at=? WHERE id=?", (now(), v['work_unit_id']))
        audit.record(conn, me, 'verification.reject', 'verification', vid, before={'verdict': v['verdict']},
                     after={'verdict': 'rejected', 'work_unit': 'requeued'}, reason=reason, request=ctx)
    return get_verification(vid, me, conn)


@router.get('/investigations')
def list_investigations(me=admin('read'), conn=Conn):
    return listing(rows(conn.execute('SELECT * FROM investigations ORDER BY created_at DESC')))


@router.post('/investigations', status_code=201)
def open_investigation(body: dict = Body(...), me=admin('verify:control'), conn=Conn, ctx=Ctx):
    reason = need_reason(body)
    if not body.get('verification_id') and not body.get('worker_id'):
        raise ApiError(422, 'target_required', 'Give verification_id or worker_id.')
    with tx(conn):
        iid = new_id('inv')
        conn.execute("INSERT INTO investigations (id, verification_id, worker_id, opened_by, reason, status, created_at) "
                     "VALUES (?, ?, ?, ?, ?, 'open', ?)", (iid, body.get('verification_id'), body.get('worker_id'), me['id'], reason, now()))
        audit.record(conn, me, 'investigation.open', 'investigation', iid, after=body, reason=reason, request=ctx)
    return {'id': iid}


@router.post('/investigations/{iid}/close')
def close_investigation(iid: str, body: dict = Body(...), me=admin('verify:control'), conn=Conn, ctx=Ctx):
    conclusion = (body.get('conclusion') or '').strip()
    if not conclusion:
        raise ApiError(422, 'conclusion_required', 'Write the conclusion.')
    with tx(conn):
        i = get_or_404(conn, 'investigations', iid, 'investigation')
        if i['status'] != 'open':
            raise ApiError(409, 'invalid_transition', 'Already closed.')
        conn.execute("UPDATE investigations SET status='closed', conclusion=?, closed_at=? WHERE id=?", (conclusion, now(), iid))
        audit.record(conn, me, 'investigation.close', 'investigation', iid, after={'conclusion': conclusion},
                     reason=conclusion, request=ctx)
    return get_or_404(conn, 'investigations', iid)


# ---------------------------------------------------------------- ledger


@router.get('/ledger/summary')
def ledger_summary(me=admin('read'), conn=Conn):
    return {'live': ledger.summary(conn, 'live'), 'mock': ledger.summary(conn, 'mock'), 'provenance': 'mixed'}


@router.get('/ledger/entries')
def ledger_entries(provenance: str | None = None, kind: str | None = None, worker_id: str | None = None,
                   account_id: str | None = None, limit: int = 500, me=admin('read'), conn=Conn):
    q, a = 'SELECT * FROM ledger_entries WHERE 1=1', []
    for col, val in (('provenance', provenance), ('kind', kind), ('worker_id', worker_id), ('account_id', account_id)):
        if val:
            q += f' AND {col}=?'
            a.append(val)
    return listing(rows(conn.execute(q + ' ORDER BY seq DESC LIMIT ?', a + [limit])))


@router.get('/ledger/contributions')
def contributions(by: str = 'worker', me=admin('read'), conn=Conn):
    col = {'worker': 'worker_id', 'user': 'account_id', 'module': 'physics_module', 'kind': 'kind'}.get(by)
    if col is None:
        raise ApiError(422, 'bad_group', 'by must be worker, user, module or kind.')
    return listing(rows(conn.execute(
        f'SELECT {col} AS key, provenance, SUM(amount) net, COUNT(*) entries, COUNT(DISTINCT work_unit_id) work_units '
        f'FROM ledger_entries GROUP BY {col}, provenance ORDER BY net DESC')))


@router.get('/ledger/chain-check')
def ledger_chain(me=admin('read'), conn=Conn):
    return {'ledger': ledger.check_chain(conn), 'audit': audit.check(conn), 'provenance': 'live'}


@router.get('/ledger/corrections')
def list_corrections(me=admin('read'), conn=Conn):
    return listing(rows(conn.execute('SELECT * FROM correction_requests ORDER BY created_at DESC')))


@router.post('/ledger/corrections', status_code=201)
def create_correction(body: dict = Body(...), me=admin('ledger:correct'), conn=Conn, ctx=Ctx):
    reason = need_reason(body)
    if not body.get('evidence_ref'):
        raise ApiError(422, 'evidence_required', 'Link the verification or investigation that justifies the correction.')
    with tx(conn):
        try:
            cid = ledger.request_correction(conn, body.get('entry_id'), reason, body['evidence_ref'], me['id'])
        except LookupError:
            raise ApiError(404, 'not_found', 'Ledger entry not found.')
        except ValueError as e:
            raise ApiError(409, 'invalid_correction', str(e))
        audit.record(conn, me, 'ledger.correction_requested', 'ledger_entry', body.get('entry_id'),
                     after={'correction_request': cid, 'evidence': body['evidence_ref']}, reason=reason, request=ctx)
    return {'id': cid}


@router.post('/ledger/corrections/{cid}/{decision}')
def decide_correction(cid: str, decision: str, body: dict = Body(default={}), me=admin('ledger:correct'), conn=Conn, ctx=Ctx):
    if decision not in ('approve', 'reject'):
        raise ApiError(404, 'unknown_action', 'Use approve or reject.')
    reason = need_reason(body)
    with tx(conn):
        try:
            entry = ledger.decide_correction(conn, cid, me['id'], decision == 'approve')
        except LookupError:
            raise ApiError(404, 'not_found', 'Correction request not found.')
        except PermissionError as e:
            raise ApiError(403, 'four_eyes', str(e))
        except ValueError as e:
            raise ApiError(409, 'invalid_transition', str(e))
        audit.record(conn, me, f'ledger.correction_{decision}d', 'correction_request', cid,
                     after={'reversal_entry': entry['id'] if entry else None}, reason=reason, request=ctx)
    return get_or_404(conn, 'correction_requests', cid)


# ---------------------------------------------------------------- scientific analysis (engine output, read-only)

RUN = RESULTS / 'run'


@router.get('/analysis/reference-run')
def reference_run(me=admin('read')):
    if not RUN.exists():
        return {'present': False, 'provenance': 'live'}
    grid = np.geomspace(.02, 1., 101)  # run.py schedule

    def table(path):
        return np.loadtxt(path).tolist()
    pk = []
    for p in sorted(RUN.glob('pk-*.txt')):
        i = int(p.stem.split('-')[1])
        d = np.loadtxt(p)
        pk.append({'index': i, 'a': float(grid[i]), 'z': float(1 / grid[i] - 1), 'k': d[:, 0].tolist(),
                   'power': d[:, 1].tolist(), 'modes': d[:, 2].tolist()})
    state = RUN / 'state.h5'
    return {
        'present': True, 'provenance': 'live', 'source': 'results/run (engine run.py, seed 42, 32^3 particles, 64^3 mesh, L=64 Mpc/h)',
        'power_note': 'raw CIC shell-averaged P(k) before window and shot-noise correction (README)',
        'power_spectra': pk,
        'linear_z0': table(RUN / 'linear-z0.txt') if (RUN / 'linear-z0.txt').exists() else None,
        'density_frames': [{'index': int(p.stem.split('-')[1]), 'z': float(1 / grid[int(p.stem.split('-')[1])] - 1),
                            'url': f'/v1/admin/analysis/files/{p.name}'} for p in sorted(RUN.glob('density-*.png'))],
        'animation_url': '/v1/admin/analysis/files/evolution.gif' if (RUN / 'evolution.gif').exists() else None,
        'snapshot': {'file': 'results/run/state.h5', 'bytes': state.stat().st_size, 'sha256': sha256_file(state),
                     'download': '/v1/admin/analysis/files/state.h5'} if state.exists() else None,
        'unavailable': {
            'gas_density': 'hydrodynamics not implemented', 'temperature': 'hydrodynamics not implemented',
            'stellar_distribution': 'star formation not implemented', 'halo_mass_function': 'halo finder not implemented',
            'serial_vs_distributed': 'needs distributed PM (ROADMAP 2)',
            'resolution_convergence': 'engine has not published a convergence run yet'},
    }


@router.get('/analysis/files/{name}')
def analysis_file(name: str, me=admin('read')):
    path = (RUN / name).resolve()
    if path.parent != RUN.resolve() or not path.is_file() or path.suffix not in ('.png', '.gif', '.txt', '.h5'):
        raise ApiError(404, 'not_found', 'No such output file.')
    return FileResponse(path)


# ---------------------------------------------------------------- audit and logs


@router.get('/audit')
def audit_events(limit: int = 200, target_id: str | None = None, me=admin('read'), conn=Conn):
    q, a = 'SELECT * FROM audit_events', []
    if target_id:
        q, a = q + ' WHERE target_id=?', [target_id]
    items = [decode(r, 'before_json', 'after_json') for r in rows(conn.execute(q + ' ORDER BY seq DESC LIMIT ?', a + [limit]))]
    return {'items': items, 'provenance': 'live'}


@router.get('/api-log')
def api_log(limit: int = 200, me=admin('logs:read'), conn=Conn):
    return {'items': rows(conn.execute('SELECT * FROM api_log ORDER BY id DESC LIMIT ?', (limit,))), 'provenance': 'live'}
