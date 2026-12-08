"""Public API (/v1/*, owner-scoped, used by apps/user-portal) and Worker API (/v1/worker/*).

Shapes follow DESIGN.md "포털 공통 API v1"; extra fields requested by the user portal are optional and null when unknown.
"""
import json
import secrets

from fastapi import APIRouter, Body, Depends, Header, Request

from . import ledger
from . import audit
from .auth import context, create_account, get_conn, sign_in, token_hash, user
from .common import decode, get_or_404, listing
from .db import new_id, now, row, rows, tx
from .engine_info import status as engine_status
from .errors import ApiError

router = APIRouter(prefix='/v1')
Conn = Depends(get_conn)
Ctx = Depends(context)
DEFAULT_SETTINGS = {'preset': 'balanced', 'cpu_percent': 50, 'gpu_percent': 0, 'memory_gb': 2, 'disk_gb': 5,
                    'network_mbps': 10, 'idle_only': True, 'schedule': None, 'battery_protection': True,
                    'thermal_protection': True}


@router.post('/auth/signup', status_code=201)
def signup(body: dict = Body(...), conn=Conn, ctx=Ctx):
    email, pw = (body.get('email') or '').strip(), body.get('password') or ''
    if '@' not in email or len(pw) < 8:
        raise ApiError(422, 'invalid_signup', 'Valid email and a password of 8+ characters are required.')
    if conn.execute('SELECT 1 FROM accounts WHERE email=?', (email.lower(),)).fetchone():
        raise ApiError(409, 'email_taken', 'This email is already registered.')
    with tx(conn):
        aid = create_account(conn, 'user', email, body.get('display_name') or email.split('@')[0], pw)
        audit.record(conn, {'id': aid, 'roles': []}, 'user.signup', 'account', aid, request=ctx)
    return {'account_id': aid}


@router.post('/auth/signin')
def signin(body: dict = Body(...), conn=Conn):
    with tx(conn):
        token, acc = sign_in(conn, 'user', body.get('email', ''), body.get('password', ''))
    return {'token': token, 'account_id': acc['id']}


@router.post('/auth/signout')
def signout(request: Request, me=user(), conn=Conn):
    conn.execute('DELETE FROM sessions WHERE token_hash=?', (token_hash(request.headers['authorization'][7:].strip()),))
    return {'ok': True}


@router.get('/me')
def get_me(me=user()):
    return {**me, 'provenance': 'live'}


# ---------------------------------------------------------------- my workers


def _settings(conn, wid):
    s = conn.execute('SELECT * FROM worker_settings WHERE worker_id=? ORDER BY version DESC LIMIT 1', (wid,)).fetchone()
    ack = conn.execute('SELECT applied_version FROM worker_acks WHERE worker_id=?', (wid,)).fetchone()
    return s, (ack['applied_version'] if ack else None)


def _my_worker(conn, me, wid):
    w = conn.execute('SELECT * FROM workers WHERE id=? AND owner_id=?', (wid, me['id'])).fetchone()
    if w is None:
        raise ApiError(404, 'not_found', 'Worker not found.')
    return dict(w)


def _worker_view(conn, w):
    s, applied = _settings(conn, w['id'])
    cur = conn.execute("SELECT w.id, w.kind, w.step, w.a_start, w.a_end FROM assignments a JOIN work_units w ON w.id=a.work_unit_id "
                       "WHERE a.worker_id=? AND a.status='leased' ORDER BY a.created_at DESC LIMIT 1", (w['id'],)).fetchone()
    return {
        'worker_id': w['id'], 'name': w['name'],
        'connected': bool(w['last_heartbeat'] and w['last_heartbeat'] >= now(-120)),
        'computing': w['activity'] == 'computing', 'current_work_id': cur['id'] if cur else None,
        'hardware': {'os': w['os'], 'arch': w['arch'], 'cpu_model': w['cpu_model'], 'cpu_cores': w['cpu_cores'],
                     'memory_gb': w['memory_gb'], 'gpu': w['gpu']},
        'last_heartbeat': w['last_heartbeat'],
        'consent': {'granted': bool(s['consent_granted']) if s else False, 'granted_at': s['consent_granted_at'] if s else None},
        'desired_state': w['desired_state'], 'activity': w['activity'], 'activity_reason': w['activity_reason'],
        'usage': None, 'current_work': ({**dict(cur), 'progress': None} if cur else None),
        'settings_version': s['version'] if s else None, 'applied_settings_version': applied,
        'status': w['status'], 'provenance': w['provenance'],
    }


@router.get('/me/workers')
def my_workers(me=user(), conn=Conn):
    return listing([_worker_view(conn, w) for w in rows(conn.execute('SELECT * FROM workers WHERE owner_id=? ORDER BY created_at', (me['id'],)))])


@router.get('/me/workers/{wid}')
def my_worker(wid: str, me=user(), conn=Conn):
    return _worker_view(conn, _my_worker(conn, me, wid))


@router.post('/me/pairing-codes', status_code=201)
def pairing_code(me=user(), conn=Conn):
    code = '-'.join(secrets.token_hex(2).upper() for _ in range(3))
    conn.execute('INSERT INTO pairing_codes (code, owner_id, expires_at) VALUES (?, ?, ?)', (code, me['id'], now(600)))
    return {'code': code, 'expires_at': now(600)}


@router.post('/me/workers/{wid}/consent')
def consent(wid: str, body: dict = Body(...), me=user(), conn=Conn, ctx=Ctx):
    with tx(conn):
        w = _my_worker(conn, me, wid)
        s, _ = _settings(conn, wid)
        granted = bool(body.get('granted'))
        settings = json.loads(s['settings_json']) if s else DEFAULT_SETTINGS
        v = (s['version'] if s else 0) + 1
        conn.execute('INSERT INTO worker_settings (worker_id, version, consent_granted, consent_granted_at, settings_json, set_by, created_at) '
                     'VALUES (?, ?, ?, ?, ?, ?, ?)', (wid, v, int(granted), now() if granted else None, json.dumps(settings), me['id'], now()))
        if not granted:
            conn.execute("UPDATE workers SET desired_state='stopped' WHERE id=?", (wid,))
        audit.record(conn, {'id': me['id'], 'roles': []}, 'worker.consent', 'worker', wid, after={'granted': granted, 'version': v}, request=ctx)
    return _worker_view(conn, _my_worker(conn, me, wid))


@router.get('/me/workers/{wid}/settings')
def get_settings(wid: str, me=user(), conn=Conn):
    _my_worker(conn, me, wid)
    s, applied = _settings(conn, wid)
    return {'version': s['version'] if s else None, 'settings': json.loads(s['settings_json']) if s else DEFAULT_SETTINGS,
            'applied_version': applied, 'provenance': 'live'}


@router.put('/me/workers/{wid}/settings')
def put_settings(wid: str, body: dict = Body(...), me=user(), conn=Conn, ctx=Ctx):
    with tx(conn):
        _my_worker(conn, me, wid)
        s, _ = _settings(conn, wid)
        if s and body.get('base_version') not in (None, s['version']):
            raise ApiError(409, 'stale_settings', 'Settings changed since you loaded them.', {'version': s['version']})
        settings = {**DEFAULT_SETTINGS, **(json.loads(s['settings_json']) if s else {}), **(body.get('settings') or {})}
        v = (s['version'] if s else 0) + 1
        conn.execute('INSERT INTO worker_settings (worker_id, version, consent_granted, consent_granted_at, settings_json, set_by, created_at) '
                     'VALUES (?, ?, ?, ?, ?, ?, ?)', (wid, v, s['consent_granted'] if s else 0, s['consent_granted_at'] if s else None,
                                                     json.dumps(settings), me['id'], now()))
        audit.record(conn, {'id': me['id'], 'roles': []}, 'worker.settings', 'worker', wid, after={'version': v, 'settings': settings}, request=ctx)
    return get_settings(wid, me, conn)


@router.post('/me/workers/{wid}/commands', status_code=202)
def command(wid: str, body: dict = Body(...), me=user(), conn=Conn, ctx=Ctx):
    cmd, rid = body.get('command'), body.get('request_id')
    if cmd not in ('start', 'stop') or not rid:
        raise ApiError(422, 'invalid_command', 'command must be start or stop, with request_id.')
    with tx(conn):
        w = _my_worker(conn, me, wid)
        old = conn.execute('SELECT id FROM worker_commands WHERE worker_id=? AND request_id=?', (wid, rid)).fetchone()
        if old:
            return {'command_id': old['id']}
        s, _ = _settings(conn, wid)
        if cmd == 'start' and not (s and s['consent_granted']):
            raise ApiError(409, 'consent_required', 'Grant consent before starting this worker.')
        if cmd == 'start' and w['status'] != 'active':
            raise ApiError(409, 'worker_unavailable', f'Worker is {w["status"]}.')
        cid = new_id('cmd')
        conn.execute("INSERT INTO worker_commands (id, worker_id, command, request_id, status, created_at) VALUES (?, ?, ?, ?, 'pending', ?)",
                     (cid, wid, cmd, rid, now()))
        conn.execute('UPDATE workers SET desired_state=? WHERE id=?', ('started' if cmd == 'start' else 'stopped', wid))
        audit.record(conn, {'id': me['id'], 'roles': []}, f'worker.command.{cmd}', 'worker', wid, after={'command': cid}, request=ctx)
    return {'command_id': cid}


# ---------------------------------------------------------------- my contribution


@router.get('/me/contribution')
def contribution(me=user(), conn=Conn):
    q = lambda sql: conn.execute(sql, (me['id'],)).fetchone()[0] or 0
    verified = q("SELECT SUM(amount) FROM ledger_entries WHERE account_id=?")
    pending = q("SELECT SUM(w.cost_units) FROM assignments a JOIN workers k ON k.id=a.worker_id JOIN work_units w ON w.id=a.work_unit_id "
                "WHERE k.owner_id=? AND a.status='submitted' AND w.status IN ('submitted','verifying')")
    lifetime = q("SELECT SUM(w.cost_units) FROM assignments a JOIN workers k ON k.id=a.worker_id JOIN work_units w ON w.id=a.work_unit_id "
                 "WHERE k.owner_id=? AND a.status='submitted'")
    done = q("SELECT COUNT(DISTINCT work_unit_id) FROM ledger_entries WHERE account_id=? AND kind!='correction'")
    by_kind = rows(conn.execute("SELECT w.kind, SUM(e.amount) credits FROM ledger_entries e JOIN work_units w ON w.id=e.work_unit_id "
                                "WHERE e.account_id=? GROUP BY w.kind", (me['id'],)))
    by_sim = rows(conn.execute("SELECT w.simulation_id, SUM(e.amount) credits FROM ledger_entries e JOIN work_units w ON w.id=e.work_unit_id "
                               "WHERE e.account_id=? GROUP BY w.simulation_id", (me['id'],)))
    prov = {r[0] for r in conn.execute('SELECT DISTINCT provenance FROM ledger_entries WHERE account_id=?', (me['id'],))} or {'live'}
    return {'pending_credits': pending, 'verified_credits': verified, 'lifetime_work': lifetime,
            'completed_work_units': done, 'by_kind': by_kind, 'by_simulation': by_sim, 'timeline': None,
            'achievements': None, 'acknowledgements': None, 'token': {'enabled': False, 'balance': None},
            'provenance': prov.pop() if len(prov) == 1 else 'mixed'}


@router.get('/me/work-units')
def my_work_units(limit: int = 50, me=user(), conn=Conn):
    return listing(rows(conn.execute(
        'SELECT w.id, w.simulation_id, w.kind, w.step, w.a_start, w.a_end, w.domain_id AS domain_tile_id, w.status, '
        'a.worker_id AS assigned_worker, a.status AS assignment_status, w.provenance FROM assignments a '
        'JOIN workers k ON k.id=a.worker_id JOIN work_units w ON w.id=a.work_unit_id WHERE k.owner_id=? '
        'ORDER BY a.created_at DESC LIMIT ?', (me['id'], limit))))


@router.get('/me/ledger')
def my_ledger(limit: int = 50, me=user(), conn=Conn):
    return listing(rows(conn.execute('SELECT id, kind, worker_id, work_unit_id, verification_id, reward_role, amount, policy_version, '
                                     'reverses_entry_id, provenance, created_at FROM ledger_entries WHERE account_id=? '
                                     'ORDER BY seq DESC LIMIT ?', (me['id'], limit))))


@router.get('/me/tiles')
def my_tiles(simulation_id: str, me=user(), conn=Conn):
    sim = get_or_404(conn, 'simulations', simulation_id, 'simulation')
    tiles = [decode(d, 'bounds_json') for d in rows(conn.execute('SELECT * FROM domains WHERE version_id=?', (sim['current_version_id'],)))]
    for t in tiles:
        t['mine'] = bool(conn.execute(
            'SELECT 1 FROM assignments a JOIN workers k ON k.id=a.worker_id JOIN work_units w ON w.id=a.work_unit_id '
            'WHERE k.owner_id=? AND w.simulation_id=?', (me['id'], simulation_id)).fetchone())
        t['provenance'] = sim['provenance']
    return listing(tiles)


# ---------------------------------------------------------------- simulations, snapshots, network, engine (public read)


@router.get('/simulations')
def simulations():
    raise ApiError(404, 'not_found', 'Use GET /v1/simulations/{id}.')


@router.get('/simulations/{sid}')
def simulation(sid: str, conn=Conn):
    s = get_or_404(conn, 'simulations', sid, 'simulation')
    v = conn.execute('SELECT config_json FROM simulation_versions WHERE id=?', (s['current_version_id'],)).fetchone()
    cfg = json.loads(v[0]) if v else {}
    return {'id': s['id'], 'name': s['name'], 'status': s['status'], 'step': s['step'], 'a': s['a'], 'target_a': s['target_a'],
            'accepted_snapshot_id': s['accepted_snapshot_id'], 'z_initial': cfg.get('z_initial'), 'z_final': cfg.get('z_final'),
            'current_z': (1 / s['a'] - 1) if s['a'] else None, 'physics_modules': cfg.get('modules'), 'provenance': s['provenance']}


@router.get('/snapshots/{snap_id}')
def snapshot(snap_id: str, conn=Conn):
    c = get_or_404(conn, 'checkpoints', snap_id, 'snapshot')
    return {'id': c['id'], 'simulation_id': c['simulation_id'], 'step': c['step'], 'a': c['a'],
            'fields': [{'name': 'x', 'units': 'Mpc/h', 'shape': None, 'hash': c['state_hash'], 'download': c['uri']},
                       {'name': 'p', 'units': 'a^2 dx/dt [Mpc/h H0]', 'shape': None, 'hash': c['state_hash'], 'download': c['uri']}],
            'work_refs': [r[0] for r in conn.execute("SELECT id FROM work_units WHERE simulation_id=? AND step<=? AND status='verified'",
                                                     (c['simulation_id'], c['step']))],
            'provenance': c['provenance'], 'validation': None}


@router.get('/network/stats')
def network_stats(conn=Conn):
    from .routes_admin import _counts
    live = _counts(conn, 'live')
    return {k: live[k] for k in ('registered_workers', 'active_workers', 'available_cpu_cores', 'work_units', 'verification_pass_rate')} \
        | {'provenance': 'live'}


@router.get('/engine/status')
def public_engine_status():
    return engine_status()


# ---------------------------------------------------------------- worker protocol (pairing + heartbeat; leases arrive with ROADMAP 2)

worker_router = APIRouter(prefix='/v1/worker')


def _worker_from_token(conn, authorization):
    if not authorization or not authorization.lower().startswith('bearer '):
        raise ApiError(401, 'unauthenticated', 'Worker token required.')
    w = conn.execute('SELECT * FROM workers WHERE token_hash=?', (token_hash(authorization[7:].strip()),)).fetchone()
    if w is None:
        raise ApiError(401, 'unauthenticated', 'Unknown worker token.')
    return dict(w)


@worker_router.post('/pair', status_code=201)
def pair(body: dict = Body(...), conn=Conn, ctx=Ctx):
    hw = body.get('hardware') or {}
    with tx(conn):
        pc = conn.execute('SELECT * FROM pairing_codes WHERE code=?', (str(body.get('code', '')).upper(),)).fetchone()
        if pc is None or pc['expires_at'] < now() or pc['claimed_worker_id']:
            raise ApiError(409, 'invalid_pairing_code', 'Pairing code is unknown, expired or used.')
        token = secrets.token_urlsafe(32)
        wid = new_id('wkr')
        conn.execute("INSERT INTO workers (id, owner_id, name, os, arch, cpu_model, cpu_cores, memory_gb, gpu, worker_version, status, "
                     "token_hash, provenance, created_at) VALUES (?,?,?,?,?,?,?,?,?,?, 'active', ?, 'live', ?)",
                     (wid, pc['owner_id'], body.get('name'), hw.get('os'), hw.get('arch'), hw.get('cpu_model'), hw.get('cpu_cores'),
                      hw.get('memory_gb'), hw.get('gpu'), body.get('worker_version'), token_hash(token), now()))
        conn.execute('UPDATE pairing_codes SET claimed_worker_id=? WHERE code=?', (wid, pc['code']))
        conn.execute("INSERT INTO worker_events (worker_id, kind, detail, provenance, created_at) VALUES (?, 'registration', ?, 'live', ?)",
                     (wid, f'paired by code, version {body.get("worker_version")}', now()))
        audit.record(conn, None, 'worker.register', 'worker', wid, after={'owner': pc['owner_id'], 'hardware': hw}, request=ctx)
    return {'worker_id': wid, 'token': token}


@worker_router.post('/heartbeat')
def heartbeat(body: dict = Body(default={}), authorization: str | None = Header(default=None), conn=Conn):
    with tx(conn):
        w = _worker_from_token(conn, authorization)
        activity = body.get('activity') if body.get('activity') in ('idle', 'computing', 'paused_by_rule', 'stopped') else w['activity']
        conn.execute('UPDATE workers SET last_heartbeat=?, activity=?, activity_reason=? WHERE id=?',
                     (now(), activity, body.get('activity_reason'), w['id']))
        if isinstance(body.get('applied_settings_version'), int):
            conn.execute('INSERT INTO worker_acks (worker_id, applied_version, acked_at) VALUES (?, ?, ?) '
                         'ON CONFLICT(worker_id) DO UPDATE SET applied_version=excluded.applied_version, acked_at=excluded.acked_at',
                         (w['id'], body['applied_settings_version'], now()))
        cmds = rows(conn.execute("SELECT id, command, created_at FROM worker_commands WHERE worker_id=? AND status='pending'", (w['id'],)))
        conn.execute("UPDATE worker_commands SET status='acknowledged' WHERE worker_id=? AND status='pending'", (w['id'],))
        s, _ = _settings(conn, w['id'])
    return {'desired_state': w['desired_state'] if w['status'] == 'active' else 'stopped', 'status': w['status'],
            'consent_granted': bool(s and s['consent_granted']),
            'settings_version': s['version'] if s else None, 'settings': json.loads(s['settings_json']) if s else DEFAULT_SETTINGS,
            'commands': cmds}
