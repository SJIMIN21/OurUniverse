"""User + admin portal integration on one server and one SQLite database.

Covers the scenario in docs/portal/integration-report.md: sign-up, worker pairing and consent, start, the same worker
in the admin API, assignment and verification (DEV mock compute), equal credits in both APIs, stop and consent
withdrawal, permission boundaries, retries and duplicate submissions, and audit/ledger consistency.
Run from apps/admin-portal:  python -m pytest dev_server/tests -q
"""
import os
import sqlite3

import pytest

os.environ['UNIVERSE_NO_APP'] = '1'
from fastapi.testclient import TestClient  # noqa: E402

from dev_server import db, ledger, mock_compute  # noqa: E402
from dev_server.app import create_app  # noqa: E402
from dev_server.auth import create_account  # noqa: E402


@pytest.fixture()
def S(tmp_path, monkeypatch):
    monkeypatch.setenv('UNIVERSE_ALLOW_MOCK', '1')
    app = create_app(tmp_path / 'i.db', background=False)
    conn = app.state.conn
    with db.tx(conn):
        create_account(conn, 'admin', 'ops@x.invalid', 'ops', 'pw-ops-123', ['operator', 'worker_admin', 'verifier', 'ledger_auditor'])
        create_account(conn, 'admin', 'aud@x.invalid', 'aud', 'pw-aud-123', ['ledger_auditor'])
        create_account(conn, 'admin', 'view@x.invalid', 'view', 'pw-view-123', ['viewer'])
    c = TestClient(app, raise_server_exceptions=False)

    class Ns:
        pass
    s = Ns()
    s.c, s.conn = c, conn
    s.ops = _admin(c, 'ops@x.invalid', 'pw-ops-123')
    s.aud = _admin(c, 'aud@x.invalid', 'pw-aud-123')
    s.view = _admin(c, 'view@x.invalid', 'pw-view-123')
    return s


def _admin(c, email, pw):
    r = c.post('/v1/admin/auth/signin', json={'email': email, 'password': pw})
    assert r.status_code == 200, r.text
    return {'Authorization': 'Bearer ' + r.json()['token']}


def _user(c, email='ana@x.invalid'):
    r = c.post('/v1/auth/signup', json={'email': email, 'password': 'user-pass-1', 'display_name': email.split('@')[0]})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body['token'] and body['user']['user_id'] == body['account_id'] and body['provenance'] == 'live'
    return {'Authorization': 'Bearer ' + body['token']}, body['account_id']


def _worker(c, uh, name='Lab PC'):
    code = c.post('/v1/me/pairing-codes', headers=uh).json()['code']
    r = c.post('/v1/worker/pair', json={'code': code, 'name': name, 'worker_version': 't',
                                         'hardware': {'os': 'linux', 'os_version': 'Ubuntu 24.04', 'arch': 'x86_64', 'cpu_cores': 8}})
    assert r.status_code == 201, r.text
    return r.json()['worker_id'], {'Authorization': 'Bearer ' + r.json()['token']}


def _ready(c, uh, wid, wh):
    assert c.post(f'/v1/me/workers/{wid}/consent', json={'granted': True}, headers=uh).status_code == 200
    assert c.post(f'/v1/me/workers/{wid}/commands', json={'command': 'start', 'request_id': f'start-{wid}'}, headers=uh).status_code == 202
    hb = c.post('/v1/worker/heartbeat', json={'activity': 'idle'}, headers=wh).json()
    assert hb['may_compute'] and hb['desired_state'] == 'started'


def _mock_sim(s, steps=2):
    r = s.c.post('/v1/admin/dev/mock-simulations', json={'steps': steps}, headers=s.ops)
    assert r.status_code == 201, r.text
    sid = r.json()['simulation_id']
    r = s.c.post(f'/v1/admin/simulations/{sid}/actions/start', json={'reason': 'integration test'}, headers=s.ops)
    assert r.status_code == 200 and r.json()['status'] == 'running', r.text
    return sid


def _claim(c, wh):
    r = c.post('/v1/worker/claim', headers=wh)
    assert r.status_code == 200, r.text
    return r.json()['lease']


def _submit(c, wh, lease, good=True):
    return c.post('/v1/worker/submit', headers=wh, json={'assignment_id': lease['assignment_id'], 'wall_seconds': 0.1,
                                                         'output_hash': mock_compute.mock_output(lease['input_hash']) if good else 'f' * 64})


def _ledger_rows(conn):
    return conn.execute('SELECT * FROM ledger_entries ORDER BY seq').fetchall()


# ---------------------------------------------------------------- end-to-end scenario


def test_end_to_end_user_and_admin_see_the_same_worker_work_and_credit(S):
    c = S.c
    uh, uid = _user(c)
    assert c.get('/v1/me', headers=uh).json()['user_id'] == uid
    # sign-in also works and returns the same shape
    r = c.post('/v1/auth/signin', json={'email': 'ana@x.invalid', 'password': 'user-pass-1'})
    assert r.status_code == 200 and r.json()['user']['email'] == 'ana@x.invalid'

    wid, wh = _worker(c, uh)
    mine = c.get('/v1/me/workers', headers=uh).json()
    assert mine['items'][0]['worker_id'] == wid and mine['items'][0]['consent']['granted'] is False  # pairing is not consent
    assert c.post('/v1/worker/claim', headers=wh).json()['code'] == 'consent_required'
    assert c.post(f'/v1/me/workers/{wid}/commands', json={'command': 'start', 'request_id': 'x'}, headers=uh).status_code == 409

    _ready(c, uh, wid, wh)
    # the admin portal sees the same worker, owner, consent and switch
    aw = c.get(f'/v1/admin/workers/{wid}', headers=S.view).json()
    uw = c.get(f'/v1/me/workers/{wid}', headers=uh).json()
    assert aw['id'] == uw['worker_id'] and aw['owner_id'] == uid
    assert aw['consent']['granted'] is uw['consent']['granted'] is True
    assert aw['desired_state'] == uw['desired_state'] == 'started'
    assert aw['provenance'] == uw['provenance'] == 'live'

    sid = _mock_sim(S, steps=2)
    lease = _claim(c, wh)
    assert lease['compute'] == 'mock' and lease['kind'] == 'mass_assignment'
    # admin scheduler shows the lease to this worker
    wu = c.get(f'/v1/admin/work-units/{lease["work_id"]}', headers=S.view).json()
    assert wu['status'] == 'leased' and wu['assignments'][-1]['worker_id'] == wid and wu['provenance'] == 'mock'
    assert c.get(f'/v1/me/workers/{wid}', headers=uh).json()['current_work_id'] == lease['work_id']

    r = _submit(c, wh, lease)
    assert r.status_code == 200 and r.json()['verdict'] == 'passed' and r.json()['credited'] == 1.0
    v = c.get('/v1/admin/verifications', headers=S.view).json()['items'][0]
    assert v['verdict'] == 'passed' and v['decided_by'] == 'system' and v['original_worker'] == wid

    # run the simulation to the end: 2 steps x (2 deposits + 2 kick_drift)
    n = 1
    while (lease := _claim(c, wh)) is not None:
        assert _submit(c, wh, lease).json()['verdict'] == 'passed'
        n += 1
    assert n == 8
    sim_admin = c.get(f'/v1/admin/simulations/{sid}', headers=S.view).json()
    assert sim_admin['step'] == 2 and len(sim_admin['checkpoints']) == 2
    with db.tx(S.conn):
        mock_compute.ensure_work(S.conn)
    sim_pub = c.get(f'/v1/simulations/{sid}').json()
    assert sim_pub['status'] == 'completed' and sim_pub['step'] == sim_pub['total_steps'] == 2
    assert sim_pub['compute'] == 'mock' and sim_pub['provenance'] == 'mock'
    assert [x['step'] for x in c.get(f'/v1/simulations/{sid}/snapshots').json()['items']] == [1, 2]

    # credits match in both portals
    mine = c.get('/v1/me/contribution', headers=uh).json()
    assert mine['verified_credits'] == 2 * (2 * 1.0 + 2 * 2.0) == 12.0
    assert mine['completed_work_units'] == 8 and mine['pending_credits'] == 0 and mine['provenance'] == 'mock'
    by_user = {r['key']: r for r in c.get('/v1/admin/ledger/contributions?by=user', headers=S.view).json()['items']}
    assert by_user[uid]['net'] == mine['verified_credits'] and by_user[uid]['work_units'] == 8
    assert c.get('/v1/admin/ledger/summary', headers=S.view).json()['mock']['net'] == 12.0
    assert c.get('/v1/admin/ledger/summary', headers=S.view).json()['live']['net'] == 0  # mock never counts as live
    my_ledger = c.get('/v1/me/ledger?limit=100', headers=uh).json()['items']
    admin_ledger = c.get(f'/v1/admin/ledger/entries?account_id={uid}', headers=S.view).json()['items']
    assert sorted(e['entry_id'] for e in my_ledger) == sorted(e['id'] for e in admin_ledger)
    assert {e['entry_id']: e['amount'] for e in my_ledger} == {e['id']: e['amount'] for e in admin_ledger}
    assert c.get(f'/v1/me/simulations/{sid}/my-work', headers=uh).json()['particle_ranges'] == [[0, 16384], [16384, 32768]]


def test_stop_releases_the_lease_and_admin_sees_it(S):
    c = S.c
    uh, _ = _user(c)
    wid, wh = _worker(c, uh)
    _ready(c, uh, wid, wh)
    _mock_sim(S)
    lease = _claim(c, wh)
    r = c.post(f'/v1/me/workers/{wid}/commands', json={'command': 'stop', 'request_id': 'stop-1'}, headers=uh)
    assert r.status_code == 202
    aw = c.get(f'/v1/admin/workers/{wid}', headers=S.view).json()
    assert aw['desired_state'] == 'stopped' and aw['assigned_work_unit'] is None
    assert aw['assignments'][0]['status'] == 'cancelled' and 'stopped' in aw['assignments'][0]['end_reason']
    assert c.get(f'/v1/admin/work-units/{lease["work_id"]}', headers=S.view).json()['status'] == 'ready'
    # the late result is refused and earns nothing; the worker may not claim more
    assert _submit(c, wh, lease).json()['code'] == 'lease_ended'
    assert c.post('/v1/worker/claim', headers=wh).json()['code'] == 'stopped_by_owner'
    hb = c.post('/v1/worker/heartbeat', json={'activity': 'stopped'}, headers=wh).json()
    assert hb['desired_state'] == 'stopped' and not hb['may_compute'] and hb['commands'][-1]['command'] == 'stop'
    assert _ledger_rows(S.conn) == []
    assert c.get(f'/v1/me/workers/{wid}', headers=uh).json()['computing'] is False


def test_consent_withdrawal_stops_work_and_blocks_restart(S):
    c = S.c
    uh, _ = _user(c)
    wid, wh = _worker(c, uh)
    _ready(c, uh, wid, wh)
    _mock_sim(S)
    lease = _claim(c, wh)
    w = c.post(f'/v1/me/workers/{wid}/consent', json={'granted': False}, headers=uh).json()
    assert w['consent']['granted'] is False and w['desired_state'] == 'stopped' and w['current_work_id'] is None
    assert _submit(c, wh, lease).json()['code'] == 'lease_ended'
    assert c.post('/v1/worker/claim', headers=wh).json()['code'] == 'consent_required'
    assert c.post(f'/v1/me/workers/{wid}/commands', json={'command': 'start', 'request_id': 'again'}, headers=uh).json()['code'] == 'consent_required'
    # admins cannot get around it either
    assert c.post(f'/v1/admin/workers/{wid}/actions/diagnose', json={'reason': 'check'}, headers=S.ops).json()['code'] == 'consent_required'
    acts = [e['action'] for e in c.get(f'/v1/admin/audit?target_id={wid}', headers=S.view).json()['items']]
    assert 'worker.consent' in acts


def test_removed_worker_loses_its_token(S):
    c = S.c
    uh, _ = _user(c)
    wid, wh = _worker(c, uh)
    assert c.delete(f'/v1/me/workers/{wid}', headers=uh).status_code == 200
    assert c.post('/v1/worker/heartbeat', json={}, headers=wh).status_code == 401
    assert c.get('/v1/me/workers', headers=uh).json()['items'] == []
    assert c.get(f'/v1/admin/workers/{wid}', headers=S.view).json()['status'] == 'retired'


# ---------------------------------------------------------------- permission boundaries


def test_user_and_admin_sessions_cannot_cross(S):
    c = S.c
    uh, _ = _user(c)
    wid, wh = _worker(c, uh)
    for path in ('/v1/admin/workers', '/v1/admin/ledger/entries', '/v1/admin/audit', '/v1/admin/network'):
        r = c.get(path, headers=uh)
        assert r.status_code == 403 and r.json()['code'] == 'wrong_portal', path
    assert c.post('/v1/admin/dev/mock-simulations', json={}, headers=uh).status_code == 403
    for path in ('/v1/me', '/v1/me/workers', '/v1/me/contribution'):
        assert c.get(path, headers=S.ops).json()['code'] == 'wrong_portal'
    # admins have no route that writes an owner's consent or switch; the user routes refuse admin sessions
    assert c.post(f'/v1/me/workers/{wid}/consent', json={'granted': True}, headers=S.ops).status_code == 403
    assert c.post(f'/v1/me/workers/{wid}/commands', json={'command': 'start', 'request_id': 'a'}, headers=S.ops).status_code == 403
    # worker tokens are not sessions
    assert c.get('/v1/me', headers=wh).status_code == 401
    assert c.get('/v1/admin/workers', headers=wh).status_code == 401
    assert c.get('/v1/me/workers').status_code == 401


def test_users_cannot_touch_each_others_workers(S):
    c = S.c
    ah, _ = _user(c, 'a@x.invalid')
    bh, _ = _user(c, 'b@x.invalid')
    wid, _ = _worker(c, ah)
    for call in (lambda: c.get(f'/v1/me/workers/{wid}', headers=bh),
                 lambda: c.post(f'/v1/me/workers/{wid}/consent', json={'granted': True}, headers=bh),
                 lambda: c.post(f'/v1/me/workers/{wid}/commands', json={'command': 'start', 'request_id': 'z'}, headers=bh),
                 lambda: c.put(f'/v1/me/workers/{wid}/settings', json={'preset': 'maximum'}, headers=bh),
                 lambda: c.delete(f'/v1/me/workers/{wid}', headers=bh)):
        assert call().status_code == 404
    assert c.get('/v1/me/workers', headers=bh).json()['items'] == []


def test_admin_roles_are_checked_on_the_server(S):
    c = S.c
    assert c.post('/v1/admin/dev/mock-simulations', json={}, headers=S.view).json()['code'] == 'forbidden'
    sid = _mock_sim(S)
    assert c.post(f'/v1/admin/simulations/{sid}/actions/pause', json={'reason': 'x'}, headers=S.view).status_code == 403
    assert c.post('/v1/admin/ledger/corrections', json={'entry_id': 'x', 'reason': 'r', 'evidence_ref': 'e'}, headers=S.view).status_code == 403


def test_mock_simulations_need_the_dev_flag(S, monkeypatch):
    monkeypatch.delenv('UNIVERSE_ALLOW_MOCK')
    assert S.c.post('/v1/admin/dev/mock-simulations', json={}, headers=S.ops).json()['code'] == 'mock_disabled'


# ---------------------------------------------------------------- retries, duplicates, ledger and audit


def test_duplicate_submission_and_reverification_pay_once(S):
    c = S.c
    uh, _ = _user(c)
    wid, wh = _worker(c, uh)
    _ready(c, uh, wid, wh)
    _mock_sim(S)
    lease = _claim(c, wh)
    assert _submit(c, wh, lease).json()['credited'] == 1.0
    r = _submit(c, wh, lease)
    assert r.status_code == 409 and r.json()['code'] == 'duplicate_submission'
    vid = S.conn.execute('SELECT id FROM verifications').fetchone()[0]
    with db.tx(S.conn):
        assert ledger.issue_for_verification(S.conn, vid) == []  # re-running the approval issues nothing
    assert len(_ledger_rows(S.conn)) == 1
    # even a hand-written second award is refused by the database
    e = dict(_ledger_rows(S.conn)[0])
    with pytest.raises(sqlite3.IntegrityError, match='already credited'):
        with db.tx(S.conn):
            S.conn.execute('INSERT INTO ledger_entries (id, kind, account_id, worker_id, work_unit_id, verification_id, assignment_id, '
                           'reward_role, amount, policy_version, physics_module, provenance, created_at, prev_hash, entry_hash) '
                           'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           ('cle_dup', 'compute', e['account_id'], e['worker_id'], e['work_unit_id'], e['verification_id'],
                            e['assignment_id'], 'compute', 1.0, e['policy_version'], e['physics_module'], 'mock', e['created_at'],
                            e['entry_hash'], 'x' * 64))


def test_expired_lease_retry_pays_only_the_retry(S, monkeypatch):
    c = S.c
    uh, _ = _user(c)
    wid, wh = _worker(c, uh)
    _ready(c, uh, wid, wh)
    _mock_sim(S)
    monkeypatch.setattr(mock_compute, 'LEASE_SECONDS', -5)
    first = _claim(c, wh)
    r = _submit(c, wh, first)
    assert r.status_code == 409 and r.json()['code'] == 'stale_lease'
    monkeypatch.setattr(mock_compute, 'LEASE_SECONDS', 60)
    retry = _claim(c, wh)
    assert retry['work_id'] == first['work_id'] and retry['assignment_id'] != first['assignment_id']
    assert _submit(c, wh, retry).json()['credited'] == 1.0
    assert _submit(c, wh, first).json()['code'] == 'lease_ended'
    rows = _ledger_rows(S.conn)
    assert len(rows) == 1 and rows[0]['assignment_id'] == retry['assignment_id']
    atts = c.get(f'/v1/admin/work-units/{first["work_id"]}', headers=S.view).json()['assignments']
    assert [a['status'] for a in atts] == ['expired', 'submitted']


def test_wrong_result_fails_verification_and_earns_nothing(S):
    c = S.c
    uh, _ = _user(c)
    wid, wh = _worker(c, uh)
    _ready(c, uh, wid, wh)
    _mock_sim(S)
    lease = _claim(c, wh)
    r = _submit(c, wh, lease, good=False).json()
    assert r['verdict'] == 'failed' and r['credited'] == 0
    assert _ledger_rows(S.conn) == []
    assert c.get(f'/v1/admin/work-units/{lease["work_id"]}', headers=S.view).json()['status'] == 'ready'
    assert any(e['kind'] == 'validation' for e in c.get(f'/v1/admin/workers/{wid}', headers=S.view).json()['events'])
    assert c.get('/v1/me/contribution', headers=uh).json()['verified_credits'] == 0


def test_verification_credit_and_audit_commit_together(S, monkeypatch):
    c = S.c
    uh, _ = _user(c)
    wid, wh = _worker(c, uh)
    _ready(c, uh, wid, wh)
    _mock_sim(S)
    lease = _claim(c, wh)
    audit_before = S.conn.execute('SELECT COUNT(*) FROM audit_events').fetchone()[0]

    def boom(conn, vid):
        raise RuntimeError('crash between verdict and credit')
    monkeypatch.setattr(ledger, 'issue_for_verification', boom)
    assert _submit(c, wh, lease).status_code == 500
    # nothing of the approval survived: no verdict, no credit, no audit, lease intact
    assert S.conn.execute('SELECT COUNT(*) FROM verifications').fetchone()[0] == 0
    assert _ledger_rows(S.conn) == []
    assert S.conn.execute('SELECT COUNT(*) FROM audit_events').fetchone()[0] == audit_before
    assert S.conn.execute('SELECT status FROM assignments WHERE id=?', (lease['assignment_id'],)).fetchone()[0] == 'leased'
    monkeypatch.undo()
    monkeypatch.setenv('UNIVERSE_ALLOW_MOCK', '1')
    assert _submit(c, wh, lease).json()['credited'] == 1.0


def test_every_credit_has_its_audit_event_and_chains_verify(S):
    c = S.c
    uh, uid = _user(c)
    wid, wh = _worker(c, uh)
    _ready(c, uh, wid, wh)
    _mock_sim(S, steps=1)
    while (lease := _claim(c, wh)) is not None:
        _submit(c, wh, lease)
    entries = [dict(r) for r in _ledger_rows(S.conn)]
    events = [e for e in c.get('/v1/admin/audit?limit=500', headers=S.view).json()['items'] if e['action'] == 'verification.decided']
    credited = {cid for e in events for cid in (e['after'] or {}).get('credits', [])}
    assert {e['id'] for e in entries} == credited and len(entries) == 4
    chk = c.get('/v1/admin/ledger/chain-check', headers=S.view).json()
    assert chk['ledger']['ok'] and chk['audit']['ok']
    with pytest.raises(sqlite3.IntegrityError, match='append-only'):
        S.conn.execute('UPDATE ledger_entries SET amount = 99 WHERE seq = 1')
    with pytest.raises(sqlite3.IntegrityError, match='append-only'):
        S.conn.execute('DELETE FROM audit_events WHERE seq = 1')

    # a correction needs two admins and shows up in both portals as a reversal
    e = entries[0]
    cid = c.post('/v1/admin/ledger/corrections', json={'entry_id': e['id'], 'reason': 'test', 'evidence_ref': 'verification'},
                 headers=S.ops).json()['id']
    assert c.post(f'/v1/admin/ledger/corrections/{cid}/approve', json={'reason': 'self'}, headers=S.ops).json()['code'] == 'four_eyes'
    assert c.post(f'/v1/admin/ledger/corrections/{cid}/approve', json={'reason': 'ok'}, headers=S.aud).status_code == 200
    mine = c.get('/v1/me/contribution', headers=uh).json()
    by_user = {r['key']: r for r in c.get('/v1/admin/ledger/contributions?by=user', headers=S.view).json()['items']}
    assert mine['verified_credits'] == by_user[uid]['net'] == sum(x['amount'] for x in entries) - e['amount']
    rev = [x for x in c.get('/v1/me/ledger', headers=uh).json()['items'] if x['kind'] == 'correction']
    assert rev and rev[0]['reverses_entry_id'] == e['id'] and rev[0]['amount'] == -e['amount']
    assert c.get('/v1/admin/ledger/chain-check', headers=S.view).json()['ledger']['ok']


# ---------------------------------------------------------------- response conventions shared by both APIs


def test_errors_and_lists_use_one_shape(S):
    c = S.c
    uh, _ = _user(c)
    for r in (c.get('/v1/me'), c.get('/v1/admin/workers'), c.get('/v1/simulations/nope'), c.get('/v1/admin/workers', headers=uh)):
        body = r.json()
        assert set(body) >= {'code', 'message'} and isinstance(body['code'], str)
    for r in (c.get('/v1/me/workers', headers=uh), c.get('/v1/admin/workers', headers=S.view), c.get('/v1/simulations')):
        body = r.json()
        assert isinstance(body['items'], list) and body['provenance'] in ('live', 'mock', 'example', 'mixed')
