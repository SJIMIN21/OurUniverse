"""Public API (/v1/*, used by apps/user-portal) and Worker API (/v1/worker/*).

Contract: docs/portal/api-contract.md. Shapes follow DESIGN.md "포털 공통 API v1" and extend it with the fields the
user portal's src/api/types.ts declares. Conventions shared with the admin API:
  * a resource is a flat JSON object carrying `provenance` (live | mock | example | mixed);
  * a list is {items: [...], provenance};
  * an error is {code, message[, detail]} with 401 unauthenticated, 403 forbidden / wrong portal, 404, 409 conflict, 422 invalid;
  * missing values are null; times are ISO-8601 UTC with Z; credits and costs are numbers (floats).
Public resources name their key <resource>_id (worker_id, simulation_id, snapshot_id, work_id, entry_id, user_id);
the admin API returns the same rows with `id`. The mapping is in the contract document and tested in
tests/test_integration.py::test_same_worker_and_credits_in_both_apis.
"""
import json
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Body, Depends, Header, Request, Response
from fastapi.responses import FileResponse

from . import audit, checkpoints, mock_compute
from .auth import context, create_account, get_conn, sign_in, token_hash, user
from .common import get_or_404, listing, provenance_of
from .db import new_id, now, rows, tx
from .engine_info import public_status as engine_status
from .errors import ApiError

router = APIRouter(prefix='/v1')
Conn = Depends(get_conn)
Ctx = Depends(context)
CONNECTED_SECONDS = 120

# ---------------------------------------------------------------- settings (owned by the worker's owner)

SCHEDULE = {'enabled': False, 'start': '22:00', 'end': '07:00', 'days': [0, 1, 2, 3, 4, 5, 6]}
PRESETS = {
    'light': {'preset': 'light', 'cpu_limit_pct': 25, 'gpu_enabled': False, 'gpu_limit_pct': 0, 'memory_limit_gb': 2, 'disk_limit_gb': 5,
              'network_limit_mbps': 5, 'idle_only': True, 'battery_protection': True, 'thermal_protection': True, 'schedule': SCHEDULE},
    'balanced': {'preset': 'balanced', 'cpu_limit_pct': 50, 'gpu_enabled': False, 'gpu_limit_pct': 0, 'memory_limit_gb': 4,
                 'disk_limit_gb': 10, 'network_limit_mbps': 10, 'idle_only': True, 'battery_protection': True,
                 'thermal_protection': True, 'schedule': SCHEDULE},
    'maximum': {'preset': 'maximum', 'cpu_limit_pct': 90, 'gpu_enabled': True, 'gpu_limit_pct': 80, 'memory_limit_gb': 8,
                'disk_limit_gb': 20, 'network_limit_mbps': 50, 'idle_only': False, 'battery_protection': True,
                'thermal_protection': True, 'schedule': SCHEDULE},
}
DEFAULT_SETTINGS = PRESETS['light']  # conservative default for a newly connected computer


def _clamp(v, lo, hi, d):
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return d


def validate_settings(b):
    if not isinstance(b, dict):
        raise ApiError(422, 'invalid_settings', 'Settings body required.')
    preset = b.get('preset')
    if preset and preset != 'custom' and preset not in PRESETS:
        raise ApiError(422, 'invalid_preset', 'Unknown preset.')
    if preset in PRESETS:
        return {**PRESETS[preset], 'schedule': b.get('schedule') or SCHEDULE}
    s = {**DEFAULT_SETTINGS, **b}
    hhmm = lambda v, d: v if isinstance(v, str) and re.fullmatch(r'\d{2}:\d{2}', v) else d
    sch = s.get('schedule') or {}
    return {
        'preset': 'custom', 'cpu_limit_pct': _clamp(s['cpu_limit_pct'], 5, 100, 25), 'gpu_enabled': bool(s['gpu_enabled']),
        'gpu_limit_pct': _clamp(s['gpu_limit_pct'], 0, 100, 0), 'memory_limit_gb': _clamp(s['memory_limit_gb'], .5, 256, 2),
        'disk_limit_gb': _clamp(s['disk_limit_gb'], 1, 2000, 5), 'network_limit_mbps': _clamp(s['network_limit_mbps'], 1, 1000, 5),
        'idle_only': bool(s['idle_only']), 'battery_protection': bool(s['battery_protection']),
        'thermal_protection': bool(s['thermal_protection']),
        'schedule': {'enabled': bool(sch.get('enabled')), 'start': hhmm(sch.get('start'), '22:00'), 'end': hhmm(sch.get('end'), '07:00'),
                     'days': [d for d in sch.get('days', SCHEDULE['days']) if isinstance(d, int) and 0 <= d <= 6]},
    }


# ---------------------------------------------------------------- auth


def _user_view(acc):
    return {'user_id': acc['id'], 'display_name': acc['display_name'], 'email': acc['email'], 'created_at': acc['created_at']}


def _session_response(conn, acc, token):
    return {'token': token, 'account_id': acc['id'], 'user': _user_view(acc), 'provenance': 'live'}


@router.post('/auth/signup', status_code=201)
def signup(body: dict = Body(...), conn=Conn, ctx=Ctx):
    email, pw = (body.get('email') or '').strip(), body.get('password') or ''
    if not re.fullmatch(r'\S+@\S+\.\S+', email) or len(pw) < 8:
        raise ApiError(422, 'invalid_signup', 'Valid email and a password of 8+ characters are required.')
    if conn.execute('SELECT 1 FROM accounts WHERE email=?', (email.lower(),)).fetchone():
        raise ApiError(409, 'email_taken', 'This email is already registered.')
    with tx(conn):
        aid = create_account(conn, 'user', email, (body.get('display_name') or email.split('@')[0])[:40], pw)
        audit.record(conn, {'id': aid, 'roles': []}, 'user.signup', 'account', aid, request=ctx)
        token, acc = sign_in(conn, 'user', email, pw)
    return _session_response(conn, acc, token)


@router.post('/auth/signin')
def signin(body: dict = Body(...), conn=Conn):
    with tx(conn):
        token, acc = sign_in(conn, 'user', body.get('email', ''), body.get('password', ''))
    return _session_response(conn, acc, token)


@router.post('/auth/demo')
def demo():
    raise ApiError(404, 'demo_unavailable', 'Demo sign-in exists only on the UI fixture server. Create an account instead.')


@router.post('/auth/signout')
def signout(request: Request, me=user(), conn=Conn):
    conn.execute('DELETE FROM sessions WHERE token_hash=?', (token_hash(request.headers['authorization'][7:].strip()),))
    return {'ok': True, 'provenance': 'live'}


@router.get('/me')
def get_me(me=user(), conn=Conn):
    acc = conn.execute('SELECT * FROM accounts WHERE id=?', (me['id'],)).fetchone()
    return {**_user_view(acc), 'provenance': 'live'}


# ---------------------------------------------------------------- work units and ledger, public shape


def _range(s):
    if not s:
        return None
    try:
        lo, hi = s.split('-')
        return [int(lo), int(hi)]
    except ValueError:
        return None


def work_view(w, a=None):
    """WorkUnit as the user portal types it. `a` is the caller's assignment row, if any."""
    return {'work_id': w['id'], 'simulation_id': w['simulation_id'], 'kind': w['kind'], 'step': w['step'],
            'a_start': w['a_start'], 'a_end': w['a_end'], 'particle_range': _range(w['particle_range']),
            'domain_id': None, 'engine_build': (a or {}).get('engine_build_id'), 'input_hash': w['input_hash'],
            'output_hash': (a or {}).get('output_hash'), 'status': w['status'], 'progress': None,
            'started_at': (a or {}).get('created_at'),
            'completed_at': (a or {}).get('updated_at') if (a or {}).get('status') == 'submitted' else None,
            'assignment_status': (a or {}).get('status'), 'compute': 'mock' if w['provenance'] == 'mock' else 'engine',
            'provenance': w['provenance']}


def ledger_view(e):
    note = None
    if e['kind'] == 'correction':
        note = f'Reversal of {e["reverses_entry_id"]} (approved correction)'
    elif e['provenance'] == 'mock':
        note = 'Development mock compute credit (no physics)'
    return {'entry_id': e['id'], 'kind': e['kind'], 'work_id': e['work_unit_id'], 'simulation_id': e['simulation_id'],
            'worker_id': e['worker_id'], 'verification_id': e['verification_id'], 'amount': e['amount'],
            'policy_version': e['policy_version'], 'reverses_entry_id': e['reverses_entry_id'], 'created_at': e['created_at'],
            'note': note, 'provenance': e['provenance']}


# ---------------------------------------------------------------- my workers

OS_MAP = (('windows', 'windows'), ('mac', 'macos'), ('darwin', 'macos'), ('linux', 'linux'), ('ubuntu', 'linux'))


def _settings(conn, wid):
    s = conn.execute('SELECT * FROM worker_settings WHERE worker_id=? ORDER BY version DESC LIMIT 1', (wid,)).fetchone()
    ack = conn.execute('SELECT applied_version FROM worker_acks WHERE worker_id=?', (wid,)).fetchone()
    return s, (ack['applied_version'] if ack else None)


def _my_worker(conn, me, wid):
    w = conn.execute("SELECT * FROM workers WHERE id=? AND owner_id=? AND status != 'retired'", (wid, me['id'])).fetchone()
    if w is None:
        raise ApiError(404, 'not_found', 'Worker not found.')
    return dict(w)


def connected(w):
    return bool(w['last_heartbeat'] and w['last_heartbeat'] >= now(-CONNECTED_SECONDS))


def worker_view(conn, w):
    s, applied = _settings(conn, w['id'])
    online = connected(w)
    cur = conn.execute("SELECT a.*, a.id AS assignment_id FROM assignments a WHERE a.worker_id=? AND a.status='leased' "
                       'ORDER BY a.created_at DESC LIMIT 1', (w['id'],)).fetchone()
    cur_wu = conn.execute('SELECT * FROM work_units WHERE id=?', (cur['work_unit_id'],)).fetchone() if cur else None
    os_raw = (w['os'] or '').lower()
    os_name = next((v for k, v in OS_MAP if k in os_raw), 'other') if w['os'] else None
    usage = json.loads(w['usage_json']) if w['usage_json'] else None
    return {
        'worker_id': w['id'], 'name': w['name'],
        'connected': online,
        'computing': online and w['activity'] == 'computing' and cur is not None,
        'current_work_id': cur['work_unit_id'] if cur else None,
        'hardware': None if not w['os'] and not w['cpu_model'] else {
            'os': os_name, 'os_version': w['os_version'], 'arch': w['arch'] if w['arch'] in ('x86_64', 'arm64') else 'other',
            'cpu_model': w['cpu_model'], 'cpu_cores': w['cpu_cores'], 'memory_gb': w['memory_gb'],
            'gpu': {'name': w['gpu'], 'memory_gb': None} if w['gpu'] else None},
        'last_heartbeat': w['last_heartbeat'],
        'consent': {'granted': bool(s['consent_granted']) if s else False, 'granted_at': s['consent_granted_at'] if s else None},
        'desired_state': w['desired_state'], 'activity': w['activity'] if online else None,
        'activity_reason': w['activity_reason'] if online else None, 'usage': usage if online else None,
        'current_work': work_view(dict(cur_wu), dict(cur)) if cur_wu else None,
        'settings_version': s['version'] if s else None, 'applied_settings_version': applied,
        'status': w['status'], 'provenance': w['provenance'],
    }


@router.get('/me/workers')
def my_workers(me=user(), conn=Conn):
    return listing([worker_view(conn, w) for w in rows(conn.execute(
        "SELECT * FROM workers WHERE owner_id=? AND status != 'retired' ORDER BY created_at", (me['id'],)))])


@router.get('/me/workers/{wid}')
def my_worker(wid: str, me=user(), conn=Conn):
    return worker_view(conn, _my_worker(conn, me, wid))


@router.patch('/me/workers/{wid}')
def rename_worker(wid: str, body: dict = Body(...), me=user(), conn=Conn, ctx=Ctx):
    name = str(body.get('name') or '').strip()[:40]
    if not name:
        raise ApiError(422, 'name_required', 'Give the computer a name.')
    with tx(conn):
        _my_worker(conn, me, wid)
        conn.execute('UPDATE workers SET name=? WHERE id=?', (name, wid))
        audit.record(conn, {'id': me['id'], 'roles': []}, 'worker.rename', 'worker', wid, after={'name': name}, request=ctx)
    return worker_view(conn, _my_worker(conn, me, wid))


@router.delete('/me/workers/{wid}')
def remove_worker(wid: str, me=user(), conn=Conn, ctx=Ctx):
    """Disconnect a computer: consent withdrawn, leases ended, token revoked. The row stays for the ledger and audit."""
    with tx(conn):
        w = _my_worker(conn, me, wid)
        _write_settings(conn, wid, me, granted=False)
        mock_compute.release_worker(conn, wid, 'owner removed the computer')
        conn.execute("UPDATE workers SET status='retired', desired_state='stopped', token_hash=NULL WHERE id=?", (wid,))
        audit.record(conn, {'id': me['id'], 'roles': []}, 'worker.remove', 'worker', wid, before={'status': w['status']},
                     after={'status': 'retired'}, request=ctx)
    return {'ok': True, 'provenance': 'live'}


@router.post('/me/pairing-codes', status_code=201)
def pairing_code(me=user(), conn=Conn):
    alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    raw = ''.join(secrets.choice(alphabet) for _ in range(6))
    code = f'{raw[:3]}-{raw[3:]}'
    conn.execute('INSERT INTO pairing_codes (code, owner_id, expires_at) VALUES (?, ?, ?)', (code, me['id'], now(600)))
    return {'code': code, 'expires_at': now(600), 'provenance': 'live'}


def _write_settings(conn, wid, me, granted=None, settings=None):
    s, _ = _settings(conn, wid)
    g = bool(s['consent_granted']) if (granted is None and s) else bool(granted)
    v = (s['version'] if s else 0) + 1
    cur = json.loads(s['settings_json']) if s else DEFAULT_SETTINGS
    at = (s['consent_granted_at'] if s and s['consent_granted'] and granted is None else (now() if g else None))
    conn.execute('INSERT INTO worker_settings (worker_id, version, consent_granted, consent_granted_at, settings_json, set_by, created_at) '
                 'VALUES (?, ?, ?, ?, ?, ?, ?)', (wid, v, int(g), at, json.dumps(settings or cur), me['id'], now()))
    return v


@router.post('/me/workers/{wid}/consent')
def consent(wid: str, body: dict = Body(...), me=user(), conn=Conn, ctx=Ctx):
    granted = body.get('granted')
    if not isinstance(granted, bool):
        raise ApiError(422, 'invalid_consent', 'granted must be true or false.')
    with tx(conn):
        _my_worker(conn, me, wid)
        v = _write_settings(conn, wid, me, granted=granted)
        released = []
        if not granted:
            conn.execute("UPDATE workers SET desired_state='stopped' WHERE id=?", (wid,))
            released = mock_compute.release_worker(conn, wid, 'owner withdrew consent')
        audit.record(conn, {'id': me['id'], 'roles': []}, 'worker.consent', 'worker', wid,
                     after={'granted': granted, 'version': v, 'released_work_units': released}, request=ctx)
    return worker_view(conn, _my_worker(conn, me, wid))


def _settings_state(conn, w):
    s, applied = _settings(conn, w['id'])
    return {'worker_id': w['id'], 'settings': json.loads(s['settings_json']) if s else DEFAULT_SETTINGS,
            'version': s['version'] if s else 0, 'applied_version': applied, 'connected': connected(w), 'provenance': 'live'}


@router.get('/me/workers/{wid}/settings')
def get_settings(wid: str, me=user(), conn=Conn):
    return _settings_state(conn, _my_worker(conn, me, wid))


@router.put('/me/workers/{wid}/settings')
def put_settings(wid: str, body: dict = Body(...), me=user(), conn=Conn, ctx=Ctx):
    """Body is ComputeSettings, or {settings: ComputeSettings, base_version} for optimistic concurrency."""
    raw = body.get('settings') if isinstance(body.get('settings'), dict) else body
    settings = validate_settings({k: v for k, v in raw.items() if k != 'base_version'})
    with tx(conn):
        w = _my_worker(conn, me, wid)
        s, _ = _settings(conn, wid)
        if s and body.get('base_version') not in (None, s['version']):
            raise ApiError(409, 'stale_settings', 'Settings changed since you loaded them.', {'version': s['version']})
        v = _write_settings(conn, wid, me, settings=settings)
        audit.record(conn, {'id': me['id'], 'roles': []}, 'worker.settings', 'worker', wid, after={'version': v, 'settings': settings}, request=ctx)
    return _settings_state(conn, w)


@router.post('/me/workers/{wid}/commands', status_code=202)
def command(wid: str, body: dict = Body(...), me=user(), conn=Conn, ctx=Ctx):
    """DESIGN: start|stop + request_id -> command_id. The worker's own heartbeat changes what it reports."""
    cmd, rid = body.get('command'), body.get('request_id')
    if cmd not in ('start', 'stop') or not rid:
        raise ApiError(422, 'invalid_command', 'command must be start or stop, with request_id.')
    with tx(conn):
        w = _my_worker(conn, me, wid)
        old = conn.execute('SELECT id FROM worker_commands WHERE worker_id=? AND request_id=?', (wid, rid)).fetchone()
        if old:
            return {'command_id': old['id'], 'provenance': 'live'}
        s, _ = _settings(conn, wid)
        if cmd == 'start' and not (s and s['consent_granted']):
            raise ApiError(409, 'consent_required', 'Grant consent before starting this worker.')
        if cmd == 'start' and w['status'] != 'active':
            raise ApiError(409, 'worker_unavailable', f'Worker is {w["status"]}.')
        cid = new_id('cmd')
        conn.execute("INSERT INTO worker_commands (id, worker_id, command, request_id, status, created_at) VALUES (?, ?, ?, ?, 'pending', ?)",
                     (cid, wid, cmd, rid, now()))
        conn.execute('UPDATE workers SET desired_state=? WHERE id=?', ('started' if cmd == 'start' else 'stopped', wid))
        released = mock_compute.release_worker(conn, wid, 'owner stopped the worker') if cmd == 'stop' else []
        audit.record(conn, {'id': me['id'], 'roles': []}, f'worker.command.{cmd}', 'worker', wid,
                     after={'command': cid, 'released_work_units': released}, request=ctx)
    return {'command_id': cid, 'provenance': 'live'}


# ---------------------------------------------------------------- my contribution


def _reversed_ids(conn):
    return {r[0] for r in conn.execute('SELECT reverses_entry_id FROM ledger_entries WHERE reverses_entry_id IS NOT NULL')}


@router.get('/me/contribution')
def contribution(me=user(), conn=Conn):
    entries = rows(conn.execute('SELECT e.*, w.simulation_id, w.kind AS work_kind, w.cost_units FROM ledger_entries e '
                                'JOIN work_units w ON w.id=e.work_unit_id WHERE e.account_id=? ORDER BY e.seq', (me['id'],)))
    rev = _reversed_ids(conn)
    awards = [e for e in entries if e['kind'] != 'correction' and e['id'] not in rev]
    verified = sum(e['amount'] for e in entries)  # net: awards plus reversals
    pending = conn.execute("SELECT COALESCE(SUM(w.cost_units),0) FROM assignments a JOIN workers k ON k.id=a.worker_id "
                           "JOIN work_units w ON w.id=a.work_unit_id WHERE k.owner_id=? AND a.status='submitted' "
                           "AND w.status IN ('submitted','verifying')", (me['id'],)).fetchone()[0]
    compute_awards = [e for e in awards if e['reward_role'] == 'compute']
    by_kind, by_sim = {}, {}
    for e in awards:
        k = by_kind.setdefault(e['work_kind'], {'kind': e['work_kind'], 'credits': 0.0, 'work_units': 0})
        k['credits'] += e['amount']
        k['work_units'] += 1
        s = by_sim.setdefault(e['simulation_id'], {'simulation_id': e['simulation_id'], 'credits': 0.0, 'work_units': 0})
        s['credits'] += e['amount']
        s['work_units'] += 1
    for s in by_sim.values():
        r = conn.execute('SELECT name FROM simulations WHERE id=?', (s['simulation_id'],)).fetchone()
        s['name'] = r['name'] if r else s['simulation_id']
    today = datetime.now(timezone.utc).date()
    days = {(today - timedelta(days=d)).isoformat(): 0.0 for d in range(59, -1, -1)}
    for e in entries:
        if e['created_at'][:10] in days:
            days[e['created_at'][:10]] += e['amount']
    ach = []
    if compute_awards:
        ach.append({'id': 'first', 'title': 'First verified task', 'description': 'Your first result passed independent verification.',
                    'earned_at': compute_awards[0]['created_at']})
    if len(compute_awards) >= 100:
        ach.append({'id': 'hundred', 'title': '100 verified tasks', 'description': 'One hundred of your results are part of the shared universe.',
                    'earned_at': compute_awards[99]['created_at']})
    return {'verified_credits': verified, 'pending_credits': float(pending),
            'lifetime_work': sum(e['cost_units'] for e in compute_awards),
            'completed_work_units': len({e['work_unit_id'] for e in compute_awards}),
            'by_kind': list(by_kind.values()), 'by_simulation': list(by_sim.values()),
            'timeline': [{'date': d, 'credits': c} for d, c in days.items()], 'achievements': ach, 'acknowledgements': [],
            'token': {'enabled': False, 'balance': None}, 'provenance': provenance_of(entries)}


@router.get('/me/work-units')
def my_work_units(limit: int = 50, me=user(), conn=Conn):
    out = []
    for a in rows(conn.execute('SELECT a.* FROM assignments a JOIN workers k ON k.id=a.worker_id WHERE k.owner_id=? '
                               'ORDER BY a.created_at DESC LIMIT ?', (me['id'], max(1, min(limit, 200))))):
        w = dict(conn.execute('SELECT * FROM work_units WHERE id=?', (a['work_unit_id'],)).fetchone())
        out.append(work_view(w, a))
    return listing(out)


@router.get('/me/ledger')
def my_ledger(limit: int = 50, me=user(), conn=Conn):
    return listing([ledger_view(e) for e in rows(conn.execute(
        'SELECT e.*, w.simulation_id FROM ledger_entries e JOIN work_units w ON w.id=e.work_unit_id WHERE e.account_id=? '
        'ORDER BY e.seq DESC LIMIT ?', (me['id'], max(1, min(limit, 200)))))])


@router.get('/me/simulations/{sid}/my-work')
def my_work(sid: str, me=user(), conn=Conn):
    """Particle id ranges the caller's verified, credited work touched in a simulation."""
    rs = {r[0] for r in conn.execute(
        "SELECT DISTINCT w.particle_range FROM ledger_entries e JOIN work_units w ON w.id=e.work_unit_id "
        "WHERE e.account_id=? AND w.simulation_id=? AND w.status='verified' AND e.kind='compute'", (me['id'], sid))}
    ranges = sorted(r for r in (_range(x) for x in rs) if r)
    return {'simulation_id': sid, 'particle_ranges': ranges, 'domain_ids': [],
            'provenance': 'mock' if ranges and sid.startswith('sim_') and not sid.startswith('sim_ref_') else 'live'}


# ---------------------------------------------------------------- simulations and snapshots (public read)


def _db_sim_view(conn, s):
    v = conn.execute('SELECT config_json FROM simulation_versions WHERE id=?', (s['current_version_id'],)).fetchone()
    cfg = json.loads(v[0]) if v else {}
    a0 = 1 / (1 + cfg['z_initial']) if cfg.get('z_initial') is not None else None
    n = (cfg.get('particles') or 0) ** 3
    ranges = mock_compute._ranges(cfg) if cfg.get('chunks') else None
    return {
        'simulation_id': s['id'], 'name': s['name'], 'description': s['status_note'] or '',
        'status': s['status'], 'step': s['step'], 'total_steps': cfg.get('steps'), 'a': s['a'], 'target_a': s['target_a'],
        'a_start': a0, 'z_start': cfg.get('z_initial'), 'z_end': cfg.get('z_final'),
        'current_z': (1 / s['a'] - 1) if s['a'] else None,
        'time_start_h0inv': checkpoints.cosmic_time(a0, cfg.get('omega_m', .315)) if a0 else None,
        'time_end_h0inv': checkpoints.cosmic_time(s['target_a'], cfg.get('omega_m', .315)) if s['target_a'] else None,
        'accepted_snapshot_id': s['accepted_snapshot_id'], 'box_mpc_h': cfg.get('box'), 'particles_per_side': cfg.get('particles'),
        'mesh': cfg.get('mesh'), 'omega_m': cfg.get('omega_m'), 'physics_modules': cfg.get('modules'),
        'mode': 'distributed',
        'partition': {'scheme': 'contiguous_id_ranges', 'source': 'dev mock scheduler (server)', 'declared_by': 'portal',
                      'workers': [{'worker': f'chunk {i + 1}', 'id_start': lo, 'id_end': hi} for i, (lo, hi) in enumerate(ranges)]}
        if ranges and n else None,
        'compute': 'mock' if s['provenance'] == 'mock' else 'engine',
        'provenance': s['provenance'],
    }


def _public_sims(conn):
    return rows(conn.execute("SELECT * FROM simulations WHERE status != 'draft' ORDER BY created_at DESC"))


@router.get('/simulations')
def simulations(conn=Conn):
    items = [checkpoints.simulation(r) for r in checkpoints.runs()] + [_db_sim_view(conn, s) for s in _public_sims(conn)]
    return listing(items)


def _sim_or_404(conn, sid):
    r = checkpoints.run_by_sim(sid)
    if r:
        return r, None
    s = conn.execute("SELECT * FROM simulations WHERE id=? AND status != 'draft'", (sid,)).fetchone()
    if s is None:
        raise ApiError(404, 'not_found', f'simulation {sid} not found.')
    return None, dict(s)


@router.get('/simulations/{sid}')
def simulation(sid: str, conn=Conn):
    r, s = _sim_or_404(conn, sid)
    return checkpoints.simulation(r) if r else _db_sim_view(conn, s)


@router.get('/simulations/{sid}/progress')
def progress(sid: str, conn=Conn):
    r, s = _sim_or_404(conn, sid)
    if r:
        raise ApiError(404, 'not_tracked', 'Progress is tracked only for simulations computed through the server.')
    v = _db_sim_view(conn, s)
    cur = rows(conn.execute('SELECT status, kind FROM work_units WHERE simulation_id=? AND step=?', (sid, s['step'] + 1)))
    count = lambda *st: sum(w['status'] in st for w in cur)
    phase = 'idle'
    if s['status'] == 'running' and cur:
        phase = 'kick_drift' if any(w['kind'] == 'kick_drift' and w['status'] != 'blocked' for w in cur) else 'deposit'
    last = conn.execute('SELECT MAX(created_at) FROM checkpoints WHERE simulation_id=?', (sid,)).fetchone()[0]
    active = conn.execute("SELECT COUNT(DISTINCT a.worker_id) FROM assignments a JOIN work_units w ON w.id=a.work_unit_id "
                          "WHERE w.simulation_id=? AND a.status='leased'", (sid,)).fetchone()[0]
    return {'simulation_id': sid, 'step': s['step'], 'total_steps': v['total_steps'], 'a': s['a'], 'target_a': s['target_a'],
            'phase': phase, 'chunks_total': len(cur), 'chunks_leased': count('leased'), 'chunks_submitted': count('submitted', 'verifying'),
            'chunks_verified': count('verified'), 'active_workers': active, 'last_committed_at': last, 'provenance': s['provenance']}


def _db_snapshot_view(conn, c):
    return {'snapshot_id': c['id'], 'simulation_id': c['simulation_id'], 'step': c['step'], 'a': c['a'], 'z': 1 / c['a'] - 1,
            'fields': [{'name': 'state', 'units': None, 'shape': None, 'hash': f'sha256:{c["state_hash"]}', 'download': c['uri']}],
            'work_refs': [r[0] for r in conn.execute("SELECT id FROM work_units WHERE simulation_id=? AND step=? AND status='verified'",
                                                     (c['simulation_id'], c['step']))],
            'provenance': c['provenance'], 'validation': 'passed' if c['provenance'] == 'mock' else 'unvalidated',
            'source_note': ('Mock checkpoint: a hash of mock task outputs. No particle data exists; nothing physical was computed.'
                            if c['provenance'] == 'mock' else 'Checkpoint recorded by the server.'),
            'lods': [], 'density_image': None}


@router.get('/simulations/{sid}/snapshots')
def sim_snapshots(sid: str, conn=Conn):
    r, s = _sim_or_404(conn, sid)
    if r:
        return listing(checkpoints.snapshots(r))
    return listing([_db_snapshot_view(conn, dict(c)) for c in conn.execute(
        'SELECT * FROM checkpoints WHERE simulation_id=? ORDER BY step', (sid,))])


@router.get('/simulations/{sid}/distributed-report')
def distributed_report(sid: str, conn=Conn):
    r, _ = _sim_or_404(conn, sid)
    rep = checkpoints.distributed_report(r) if r else None
    if rep is None:
        raise ApiError(404, 'not_found', 'No split-vs-serial validation report for this simulation.')
    return rep


def _snap(conn, snap_id):
    r, s = checkpoints.find_snapshot(snap_id)
    if r:
        return r, s, None
    c = conn.execute('SELECT * FROM checkpoints WHERE id=?', (snap_id,)).fetchone()
    if c is None:
        raise ApiError(404, 'not_found', f'snapshot {snap_id} not found.')
    return None, None, dict(c)


@router.get('/snapshots/{snap_id}')
def snapshot(snap_id: str, conn=Conn):
    r, s, c = _snap(conn, snap_id)
    if r:
        return next(x for x in checkpoints.snapshots(r) if x['snapshot_id'] == snap_id)
    return _db_snapshot_view(conn, c)


@router.get('/snapshots/{snap_id}/particles')
def snapshot_particles(snap_id: str, lod: int = 0, field: str = 'positions', conn=Conn):
    """Binary little-endian: float32 x,y,z in box units [0,1) (field=positions) or uint32 global ids (field=ids).
    Rows of every LOD and every snapshot of a run follow one fixed permutation (seed 0), so ids line up."""
    r, s, _ = _snap(conn, snap_id)
    if not r:
        raise ApiError(404, 'no_particles', 'This snapshot has no particle data (mock checkpoints hold only a hash).')
    try:
        data = checkpoints.particles(r, s, lod, 'ids' if field == 'ids' else 'positions')
    except ValueError as e:
        raise ApiError(409, 'checkpoint_invalid', str(e))
    return Response(data, media_type='application/octet-stream',
                    headers={'x-provenance': 'live', 'cache-control': 'max-age=600',
                             'x-state-hash': s['state_hash'] or '', 'x-step': str(s['step']), 'x-a': repr(s['a'])})


@router.get('/snapshots/{snap_id}/density.png')
def snapshot_density(snap_id: str, conn=Conn):
    r, s, _ = _snap(conn, snap_id)
    f = r['dir'] / f'density-{s["step"]:03d}.png' if r else None
    if not f or not f.is_file():
        raise ApiError(404, 'not_found', 'The engine wrote no density projection for this step.')
    return FileResponse(f, headers={'x-provenance': 'live'})


@router.get('/snapshots/{snap_id}/checkpoint')
def snapshot_file(snap_id: str, conn=Conn):
    r, s, _ = _snap(conn, snap_id)
    if not r:
        raise ApiError(404, 'not_found', 'No checkpoint file for this snapshot.')
    return FileResponse(s['file'], filename=f'{r["key"]}-{s["file"].name}', headers={'x-provenance': 'live'})


# ---------------------------------------------------------------- network and engine (public read)


@router.get('/network/stats')
def network_stats(conn=Conn):
    from .routes_admin import _counts
    live = _counts(conn, 'live')
    mock = _counts(conn, 'mock')
    verified = conn.execute("SELECT COALESCE(SUM(cost_units),0), COUNT(*) FROM work_units WHERE status='verified'").fetchone()
    sim = conn.execute("SELECT * FROM simulations WHERE status IN ('running','queued','paused') ORDER BY created_at DESC LIMIT 1").fetchone()
    sv = _db_sim_view(conn, dict(sim)) if sim else None
    return {'participants': conn.execute("SELECT COUNT(*) FROM accounts WHERE kind='user' AND provenance='live'").fetchone()[0],
            'active_workers': live['active_workers'], 'registered_workers': live['registered_workers'],
            'available_cpu_cores': live['available_cpu_cores'],
            'verified_work': verified[0], 'verified_work_units': verified[1],
            'work_units': {'live': live['work_units'], 'mock': mock['work_units']},
            'verification_pass_rate': live['verification_pass_rate'] if live['verification_pass_rate'] is not None else mock['verification_pass_rate'],
            'simulation': {k: sv[k] for k in ('simulation_id', 'name', 'status', 'step', 'a', 'target_a')} if sv else None,
            'provenance': 'mixed' if mock['work_units']['completed'] or (sim and sim['provenance'] != 'live') else 'live',
            'provenance_note': 'Participants and workers are live registrations; work units and credits come from DEV mock compute.'}


@router.get('/engine/status')
def public_engine_status():
    return engine_status()


@router.get('/engine/remote-validation')
def public_remote_validation():
    from . import remote_pm
    rep = remote_pm.report()
    if rep is None:
        raise ApiError(404, 'not_found', 'No Phase 2B remote validation results on this server.')
    return rep


# ---------------------------------------------------------------- worker protocol (dev stand-in for Codex's Coordinator)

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
    gpu = hw.get('gpu')
    with tx(conn):
        pc = conn.execute('SELECT * FROM pairing_codes WHERE code=?', (str(body.get('code', '')).upper().strip(),)).fetchone()
        if pc is None or pc['expires_at'] < now() or pc['claimed_worker_id']:
            raise ApiError(409, 'invalid_pairing_code', 'Pairing code is unknown, expired or used.')
        token = secrets.token_urlsafe(32)
        wid = new_id('wkr')
        conn.execute("INSERT INTO workers (id, owner_id, name, os, os_version, arch, cpu_model, cpu_cores, memory_gb, gpu, worker_version, status, "
                     "token_hash, last_heartbeat, activity, provenance, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?, 'active', ?, ?, 'idle', 'live', ?)",
                     (wid, pc['owner_id'], str(body.get('name') or 'My computer')[:40], hw.get('os'), hw.get('os_version'), hw.get('arch'),
                      hw.get('cpu_model'), hw.get('cpu_cores'), hw.get('memory_gb'), gpu.get('name') if isinstance(gpu, dict) else gpu,
                      body.get('worker_version'), token_hash(token), now(), now()))
        conn.execute('UPDATE pairing_codes SET claimed_worker_id=? WHERE code=?', (wid, pc['code']))
        # pairing never implies consent: version 1 settings carry consent_granted = 0
        conn.execute('INSERT INTO worker_settings (worker_id, version, consent_granted, consent_granted_at, settings_json, set_by, created_at) '
                     'VALUES (?, 1, 0, NULL, ?, ?, ?)', (wid, json.dumps(DEFAULT_SETTINGS), pc['owner_id'], now()))
        conn.execute("INSERT INTO worker_events (worker_id, kind, detail, provenance, created_at) VALUES (?, 'registration', ?, 'live', ?)",
                     (wid, f'paired by code, version {body.get("worker_version")}', now()))
        audit.record(conn, None, 'worker.register', 'worker', wid, after={'owner': pc['owner_id'], 'hardware': hw}, request=ctx)
    return {'worker_id': wid, 'token': token, 'worker_token': token}


def _lease_view(conn, wid):
    a = conn.execute("SELECT * FROM assignments WHERE worker_id=? AND status='leased' ORDER BY created_at DESC LIMIT 1", (wid,)).fetchone()
    if not a:
        return None
    wu = conn.execute('SELECT * FROM work_units WHERE id=?', (a['work_unit_id'],)).fetchone()
    return {'assignment_id': a['id'], 'work_id': wu['id'], 'kind': wu['kind'], 'step': wu['step'], 'input_hash': wu['input_hash'],
            'spec': json.loads(wu['spec_json']), 'lease_expires_at': a['lease_expires_at'],
            'compute': 'mock' if wu['provenance'] == 'mock' else 'engine'}


@worker_router.post('/heartbeat')
def heartbeat(body: dict = Body(default={}), authorization: str | None = Header(default=None), conn=Conn):
    with tx(conn):
        w = _worker_from_token(conn, authorization)
        activity = body.get('activity') if body.get('activity') in ('idle', 'computing', 'paused_by_rule', 'stopped') else w['activity']
        conn.execute('UPDATE workers SET last_heartbeat=?, activity=?, activity_reason=?, usage_json=? WHERE id=?',
                     (now(), activity, body.get('activity_reason'), json.dumps(body['usage']) if isinstance(body.get('usage'), dict) else None, w['id']))
        if isinstance(body.get('applied_settings_version'), int):
            conn.execute('INSERT INTO worker_acks (worker_id, applied_version, acked_at) VALUES (?, ?, ?) '
                         'ON CONFLICT(worker_id) DO UPDATE SET applied_version=excluded.applied_version, acked_at=excluded.acked_at',
                         (w['id'], body['applied_settings_version'], now()))
        cmds = rows(conn.execute("SELECT id, command, created_at FROM worker_commands WHERE worker_id=? AND status='pending'", (w['id'],)))
        conn.execute("UPDATE worker_commands SET status='acknowledged' WHERE worker_id=? AND status='pending'", (w['id'],))
        w = dict(conn.execute('SELECT * FROM workers WHERE id=?', (w['id'],)).fetchone())
        s, _ = _settings(conn, w['id'])
        why = mock_compute.may_compute(conn, w)
    return {'desired_state': w['desired_state'] if w['status'] == 'active' else 'stopped', 'status': w['status'],
            'consent_granted': bool(s and s['consent_granted']), 'may_compute': why is None, 'reason': why,
            'settings_version': s['version'] if s else None, 'settings': json.loads(s['settings_json']) if s else DEFAULT_SETTINGS,
            'commands': cmds, 'lease': _lease_view(conn, w['id'])}


@worker_router.post('/claim')
def claim(authorization: str | None = Header(default=None), conn=Conn):
    with tx(conn):
        w = _worker_from_token(conn, authorization)
        lease = mock_compute.claim(conn, w)
    return {'lease': lease}


@worker_router.post('/submit')
def submit(body: dict = Body(...), authorization: str | None = Header(default=None), conn=Conn):
    with tx(conn):
        w = _worker_from_token(conn, authorization)
        out = mock_compute.submit(conn, w, body)
    if not out.get('accepted'):
        raise ApiError(409, out['reason'], 'The lease expired before the result arrived; the work was requeued.')
    return out
