"""Server contract and invariant tests.  Run:  python -m pytest dev_server/tests -q  (from apps/admin-portal)."""
import os
import sqlite3

import pytest

os.environ['UNIVERSE_NO_APP'] = '1'
from fastapi.testclient import TestClient  # noqa: E402

from dev_server import db  # noqa: E402
from dev_server.app import create_app  # noqa: E402
from dev_server.auth import create_account  # noqa: E402


@pytest.fixture()
def env(tmp_path, monkeypatch):
    path = tmp_path / 'u.db'
    app = create_app(path, background=False)
    conn = app.state.conn
    with db.tx(conn):
        create_account(conn, 'admin', 'ops@x.invalid', 'ops', 'pw-ops-123', ['operator', 'worker_admin', 'verifier', 'ledger_auditor'])
        create_account(conn, 'admin', 'aud@x.invalid', 'aud', 'pw-aud-123', ['ledger_auditor'])
        create_account(conn, 'admin', 'view@x.invalid', 'view', 'pw-view-123', ['viewer'])
        create_account(conn, 'admin', 'sec@x.invalid', 'sec', 'pw-sec-123', ['security_admin'])
    monkeypatch.setenv('UNIVERSE_ALLOW_MOCK', '1')
    from dev_server.fixtures import seed
    seed(conn)
    c = TestClient(app)

    def login(email, pw, kind='admin'):
        r = c.post('/v1/admin/auth/signin' if kind == 'admin' else '/v1/auth/signin', json={'email': email, 'password': pw})
        assert r.status_code == 200, r.text
        return {'Authorization': 'Bearer ' + r.json()['token']}
    c.post('/v1/auth/signup', json={'email': 'u@x.invalid', 'password': 'user-pass-1'})
    return c, conn, {'ops': login('ops@x.invalid', 'pw-ops-123'), 'aud': login('aud@x.invalid', 'pw-aud-123'),
                     'view': login('view@x.invalid', 'pw-view-123'), 'sec': login('sec@x.invalid', 'pw-sec-123'),
                     'user': login('u@x.invalid', 'user-pass-1', 'user')}


CFG = {'box': 64.0, 'mesh': 32, 'particles': 16, 'z_initial': 49, 'z_final': 0, 'steps': 20, 'seed': 1}


def audit_count(conn):
    return conn.execute('SELECT COUNT(*) FROM audit_events').fetchone()[0]


# ---------------------------------------------------------------- RBAC lives on the server


def test_every_admin_route_declares_a_permission():
    app = create_app(':memory:', background=False)
    open_routes = {'/v1/admin/auth/signin'}
    for r in app.routes:
        if getattr(r, 'path', '').startswith('/v1/admin') and r.path not in open_routes:
            perms = [getattr(d.call, 'permission', None) for d in r.dependant.dependencies]
            assert any(perms), f'{r.path} has no permission dependency'


def test_sessions_do_not_cross_portals(env):
    c, _, h = env
    assert c.get('/v1/admin/network', headers=h['user']).status_code == 403
    assert c.get('/v1/me/workers', headers=h['ops']).status_code == 403
    assert c.get('/v1/admin/network').status_code == 401


def test_viewer_cannot_change_anything(env):
    c, conn, h = env
    n = audit_count(conn)
    r = c.post('/v1/admin/simulations', json={'name': 'x', 'config': CFG}, headers=h['view'])
    assert r.status_code == 403 and r.json()['code'] == 'forbidden'
    assert c.post('/v1/admin/workers/wkr_fixture01/actions/suspend', json={'reason': 'r'}, headers=h['view']).status_code == 403
    assert audit_count(conn) == n


# ---------------------------------------------------------------- simulations


def test_create_validates_against_engine_capabilities(env):
    c, _, h = env
    r = c.post('/v1/admin/simulations', json={'name': 'bad', 'config': {**CFG, 'particles': 17,
                                                                        'modules': ['dark_matter_gravity', 'star_formation']}}, headers=h['ops'])
    assert r.status_code == 422
    codes = {(e['field'], e['code']) for e in r.json()['detail']}
    assert ('particles', 'even') in codes and ('modules', 'dependency') in codes and ('modules', 'unsupported') in codes


def test_lifecycle_audit_and_confirmation(env):
    c, conn, h = env
    sid = c.post('/v1/admin/simulations', json={'name': 'small', 'config': CFG}, headers=h['ops']).json()['simulation_id']
    assert c.post(f'/v1/admin/simulations/{sid}/actions/start', json={}, headers=h['ops']).json()['code'] == 'reason_required'
    r = c.post(f'/v1/admin/simulations/{sid}/actions/start', json={'reason': 'test'}, headers=h['ops']).json()
    assert r['status'] == 'queued' and 'ROADMAP stage 2' in r['status_note'] and r['config_locked']
    assert c.post(f'/v1/admin/simulations/{sid}/actions/start', json={'reason': 'again'}, headers=h['ops']).status_code == 409
    assert c.post(f'/v1/admin/simulations/{sid}/actions/cancel', json={'reason': 'x', 'confirm': 'wrong'}, headers=h['ops']).status_code == 422
    assert c.post(f'/v1/admin/simulations/{sid}/actions/cancel', json={'reason': 'x', 'confirm': 'small'}, headers=h['ops']).json()['status'] == 'cancelled'
    actions = [r[0] for r in conn.execute("SELECT action FROM audit_events WHERE target_id=? ORDER BY seq", (sid,))]
    assert actions == ['simulation.create', 'simulation.start', 'simulation.cancel']


def test_config_is_frozen_and_branch_makes_new_simulation(env):
    c, conn, h = env
    sid = c.post('/v1/admin/simulations', json={'name': 'base', 'config': CFG}, headers=h['ops']).json()['simulation_id']
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("UPDATE simulation_versions SET config_json='{}' WHERE simulation_id=?", (sid,))
    r = c.post(f'/v1/admin/simulations/{sid}/branch', json={'reason': 'more steps', 'config_patch': {'steps': 40}}, headers=h['ops'])
    assert r.status_code == 201
    new = c.get(f'/v1/admin/simulations/{r.json()["simulation_id"]}', headers=h['ops']).json()
    assert new['config']['steps'] == 40 and new['versions'][0]['parent_version_id']
    assert c.get(f'/v1/admin/simulations/{sid}', headers=h['ops']).json()['config']['steps'] == 20


# ---------------------------------------------------------------- ledger invariants


def test_ledger_is_append_only_in_the_database(env):
    _, conn, _ = env
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute('UPDATE ledger_entries SET amount = 1000')
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute('DELETE FROM ledger_entries')
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute('DELETE FROM audit_events')


def test_no_credit_without_passed_system_verification(env):
    _, conn, _ = env
    failed = conn.execute("SELECT * FROM verifications WHERE verdict='failed'").fetchone()
    assert failed is not None
    assert not conn.execute('SELECT 1 FROM ledger_entries WHERE verification_id=?', (failed['id'],)).fetchone()
    from dev_server import ledger
    with pytest.raises(ValueError):
        ledger.issue_for_verification(conn, failed['id'])
    with pytest.raises(sqlite3.DatabaseError):  # the trigger blocks a direct insert too
        conn.execute("INSERT INTO ledger_entries (id, kind, work_unit_id, verification_id, assignment_id, reward_role, amount, policy_version, "
                     "physics_module, provenance, created_at, prev_hash, entry_hash) VALUES ('x', 'compute', ?, ?, ?, 'compute', 1, 'p', 'm', "
                     "'mock', 'now', 'a', 'b')", (failed['work_unit_id'], failed['id'], failed['original_assignment_id']))


def test_no_admin_route_creates_or_deletes_credit():
    app = create_app(':memory:', background=False)
    for r in app.routes:
        p = getattr(r, 'path', '')
        if p.startswith('/v1/admin/ledger'):
            assert 'DELETE' not in r.methods and 'PUT' not in r.methods
            assert 'POST' not in r.methods or '/corrections' in p, p


def test_correction_needs_a_second_admin_and_reverses(env):
    c, conn, h = env
    entry = c.get('/v1/admin/ledger/entries?kind=compute&limit=1', headers=h['ops']).json()['items'][0]
    r = c.post('/v1/admin/ledger/corrections', json={'entry_id': entry['id'], 'reason': 'wrong cost', 'evidence_ref': 'inv_x'}, headers=h['ops'])
    cid = r.json()['id']
    assert c.post(f'/v1/admin/ledger/corrections/{cid}/approve', json={'reason': 'self'}, headers=h['ops']).status_code == 403
    assert c.post(f'/v1/admin/ledger/corrections/{cid}/approve', json={'reason': 'checked'}, headers=h['aud']).status_code == 200
    rev = conn.execute('SELECT * FROM ledger_entries WHERE reverses_entry_id=?', (entry['id'],)).fetchone()
    assert rev['amount'] == -entry['amount'] and rev['kind'] == 'correction'
    assert conn.execute('SELECT amount FROM ledger_entries WHERE id=?', (entry['id'],)).fetchone()[0] == entry['amount']
    chain = c.get('/v1/admin/ledger/chain-check', headers=h['ops']).json()
    assert chain['ledger']['ok'] and chain['audit']['ok']


def test_credited_result_cannot_be_rejected_silently(env):
    c, conn, h = env
    v = conn.execute("SELECT v.* FROM verifications v JOIN ledger_entries e ON e.verification_id=v.id LIMIT 1").fetchone()
    r = c.post(f'/v1/admin/verifications/{v["id"]}/reject', json={'reason': 'x', 'confirm': v['work_unit_id']}, headers=h['ops'])
    assert r.status_code == 409 and r.json()['code'] == 'credited_use_correction'


def test_mock_and_live_totals_are_separate(env):
    c, _, h = env
    s = c.get('/v1/admin/ledger/summary', headers=h['ops']).json()
    assert s['live']['total_issued'] == 0 and s['mock']['total_issued'] > 0
    assert s['live']['token']['enabled'] is False


# ---------------------------------------------------------------- workers and consent


def test_admin_cannot_exceed_consent(env):
    c, conn, h = env
    app_routes = create_app(':memory:', background=False).routes
    assert not [r for r in app_routes if getattr(r, 'path', '').startswith('/v1/admin') and 'settings' in r.path]
    r = c.post('/v1/admin/workers/wkr_fixture06/actions/diagnose', json={'reason': 'check'}, headers=h['ops'])
    assert r.status_code == 409 and r.json()['code'] == 'consent_required'
    r = c.post('/v1/admin/workers/wkr_fixture05/actions/diagnose', json={'reason': 'check'}, headers=h['ops'])
    assert r.status_code == 409 and r.json()['code'] == 'worker_not_started'
    assert c.post('/v1/admin/workers/wkr_fixture01/actions/diagnose', json={'reason': 'check'}, headers=h['ops']).status_code == 200


def test_quarantine_requeues_work_and_needs_security_to_lift(env):
    c, conn, h = env
    wid = conn.execute("SELECT worker_id FROM assignments WHERE status='leased' LIMIT 1").fetchone()[0]
    r = c.post(f'/v1/admin/workers/{wid}/actions/quarantine', json={'reason': 'suspicious', 'confirm': wid}, headers=h['ops'])
    assert r.status_code == 200 and r.json()['reassigned_work_units']
    assert c.post(f'/v1/admin/workers/{wid}/actions/unquarantine', json={'reason': 'ok'}, headers=h['ops']).status_code == 403
    assert c.post(f'/v1/admin/workers/{wid}/actions/unquarantine', json={'reason': 'ok'}, headers=h['sec']).status_code == 403  # lacks worker:control
    assert not conn.execute("SELECT 1 FROM assignments WHERE worker_id=? AND status='leased'", (wid,)).fetchone()


def test_expired_lease_is_requeued(env):
    _, conn, _ = env
    from dev_server.routes_admin import sweep_expired_leases
    a = conn.execute("SELECT id, work_unit_id FROM assignments WHERE status='leased' LIMIT 1").fetchone()
    conn.execute("UPDATE assignments SET lease_expires_at='2000-01-01T00:00:00Z' WHERE id=?", (a['id'],))
    assert sweep_expired_leases(conn) == 1
    assert conn.execute('SELECT status FROM work_units WHERE id=?', (a['work_unit_id'],)).fetchone()[0] == 'ready'


# ---------------------------------------------------------------- DESIGN.md public contract and worker pairing


def test_public_contract_shapes(env):
    c, _, h = env
    assert set(c.get('/v1/me/contribution', headers=h['user']).json()) >= {'pending_credits', 'verified_credits', 'lifetime_work'}
    code = c.post('/v1/me/pairing-codes', headers=h['user']).json()['code']
    paired = c.post('/v1/worker/pair', json={'code': code, 'hardware': {'os': 'Linux', 'cpu_cores': 4}}).json()
    wid, wtok = paired['worker_id'], {'Authorization': 'Bearer ' + paired['token']}
    w = c.get('/v1/me/workers', headers=h['user']).json()['items'][0]
    assert {'worker_id', 'connected', 'computing', 'current_work_id'} <= set(w) and w['provenance'] == 'live'
    r = c.post(f'/v1/me/workers/{wid}/commands', json={'command': 'start', 'request_id': 'r1'}, headers=h['user'])
    assert r.status_code == 409 and r.json()['code'] == 'consent_required'
    c.post(f'/v1/me/workers/{wid}/consent', json={'granted': True}, headers=h['user'])
    r = c.post(f'/v1/me/workers/{wid}/commands', json={'command': 'start', 'request_id': 'r1'}, headers=h['user'])
    assert r.status_code == 202 and 'command_id' in r.json()
    assert c.post(f'/v1/me/workers/{wid}/commands', json={'command': 'start', 'request_id': 'r1'}, headers=h['user']).json() == r.json()
    hb = c.post('/v1/worker/heartbeat', json={'activity': 'idle', 'applied_settings_version': 1}, headers=wtok).json()
    assert hb['desired_state'] == 'started' and hb['commands'][0]['command'] == 'start'
    dag = c.get('/v1/admin/simulations/sim_fixture01/dag', headers=h['ops']).json()
    assert dag['nodes'] and dag['edges'] and dag['provenance'] == 'mock'
    s = c.get('/v1/simulations/sim_fixture01').json()
    assert {'status', 'step', 'a', 'target_a', 'accepted_snapshot_id'} <= set(s) and s['provenance'] == 'mock'
    assert c.get('/v1/simulations/nope').json() == {'code': 'not_found', 'message': 'simulation nope not found.'}


def test_engine_status_reports_engine_results_without_relaxing(env):
    c, _, h = env
    st = c.get('/v1/admin/engine/status', headers=h['view']).json()
    v = st['current_build']['validation']
    assert st['provenance'] == 'live' and v
    growth = [i for i in v if 'growth' in i['test']]
    assert growth and growth[0]['tolerance'] == '|ratio/2 - 1| < 1%'
    unjudged = [i for i in v if i['passed'] is None]
    if unjudged:
        assert st['current_build']['scientific_status'] == 'not_accepted'
