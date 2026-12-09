"""Phase 2B remote PM validation is read from results/phase-2b as written, judged against the report's own thresholds,
never relaxed, served to both portals, and never presented as a live Coordinator or as credit.
The last test runs against Codex's real files when they were fetched (scripts/dev-portals.sh --fetch); otherwise it skips.
"""
import json
import os

import pytest

os.environ['UNIVERSE_NO_APP'] = '1'
from fastapi.testclient import TestClient  # noqa: E402

from dev_server import db, remote_pm  # noqa: E402
from dev_server.app import create_app  # noqa: E402
from dev_server.auth import create_account  # noqa: E402
from dev_server.checkpoints import EXTRA as REAL_EXTRA  # noqa: E402
from dev_server.engine_info import validate_config  # noqa: E402


def _case(err=0.0, mass=0.0, reassignments=0, steps=2):
    return {'metrics': {'bytes_sent': 1000, 'bytes_received': 500, 'compute_worker_seconds': .1,
                        'transport_and_wait_worker_seconds': .2, 'reduce_fft_seconds': .05, 'max_mass_error': mass,
                        'reassignments': reassignments, 'heartbeats': 0, 'cached': 0, 'failed_lease_seconds': 0.0,
                        'failed_bytes_sent': 0, 'failed_bytes_received': 0},
            'step_errors': [[err, err, err]] * steps, 'reuse_max_p': 0.0}


def _write(root, cases, regression='normal [0. 0. 0.] 0\nrecovery [0. 0. 0.] 1\n'):
    d = root / 'phase-2b'
    d.mkdir(parents=True)
    (d / 'loopback.json').write_text(json.dumps(cases))
    (d / 'phase2a-regression.txt').write_text(regression)
    (d / 'report.md').write_text('This saves 19 of 40 two-grid solves in this 20-step trajectory.')
    (d / 'SOURCE.json').write_text(json.dumps({'branch': 'feature/remote-pm', 'commit': 'abc1234def'}))


@pytest.fixture()
def env(tmp_path, monkeypatch):
    extra, results = tmp_path / 'extra', tmp_path / 'results'
    extra.mkdir()
    results.mkdir()
    monkeypatch.setattr(remote_pm, 'EXTRA', extra)
    monkeypatch.setattr(remote_pm, 'RESULTS', results)
    app = create_app(tmp_path / 'r.db', background=False)
    with db.tx(app.state.conn):
        create_account(app.state.conn, 'admin', 'v@x.invalid', 'v', 'pw-view-123', ['viewer'])
    c = TestClient(app, raise_server_exceptions=False)
    tok = c.post('/v1/admin/auth/signin', json={'email': 'v@x.invalid', 'password': 'pw-view-123'}).json()['token']
    return c, extra, {'Authorization': f'Bearer {tok}'}


def test_absent_results_are_404_not_invented(env):
    c, _, adm = env
    assert c.get('/v1/engine/remote-validation').status_code == 404
    assert c.get('/v1/admin/engine/remote-validation', headers=adm).json()['code'] == 'not_found'


def test_exact_results_pass_and_are_served_to_both_portals(env):
    c, extra, adm = env
    _write(extra, {'normal': _case(steps=20), 'disconnect': _case(reassignments=1), 'stall': _case(reassignments=1)})
    pub = c.get('/v1/engine/remote-validation').json()
    assert pub == c.get('/v1/admin/engine/remote-validation', headers=adm).json()
    assert pub['verdict'] == 'pass' and pub['provenance'] == 'live'
    assert pub['source'] == {'branch': 'feature/remote-pm', 'commit': 'abc1234def', 'location': 'fetched copy',
                             'files': ['results/phase-2b/loopback.json', 'results/phase-2b/phase2a-regression.txt',
                                       'results/phase-2b/report.md']}
    assert pub['live_coordinator']['connected'] is False
    assert any('contribution accounting' in x for x in pub['caveats'])
    assert pub['field_reuse'] == {'solves_saved': 19, 'solves_total': 40, 'bitwise_equal': True, 'enabled_by_default': False}
    assert [s['stage'] for s in pub['pipeline'] if s['global']] == ['reduce + FFT solve'] * 2
    assert {x['case']: x['steps'] for x in pub['cases']} == {'normal': 20, 'disconnect': 2, 'stall': 2}


def test_thresholds_are_not_relaxed(env):
    c, extra, _ = env
    _write(extra, {'normal': _case(err=2e-10), 'mass': _case(mass=1e-11)})
    r = c.get('/v1/engine/remote-validation').json()
    assert r['verdict'] == 'fail'
    assert [x['passed'] for x in r['cases']] == [False, False]
    assert r['checks'][0]['passed'] is False and r['checks'][2]['passed'] is False


def test_failed_regression_or_missing_reassignment_fails(env):
    c, extra, _ = env
    _write(extra, {'normal': _case(), 'stall': _case(reassignments=0)}, regression='recovery [1e-8 0. 0.] 1\n')
    r = c.get('/v1/engine/remote-validation').json()
    by = {x['name']: x['passed'] for x in r['checks']}
    assert by['Lost or stalled worker is reassigned'] is False
    assert by['Phase 2A regression rerun'] is False
    assert r['verdict'] == 'fail'


def test_validated_distributed_modes_stay_unselectable():
    for opt, val in (('execution', 'remote_tls_workers'), ('execution', 'local_processes'),
                     ('domain_decomposition', 'particle_chunks'), ('force_field_reuse', 'on')):
        errs = validate_config({'options': {opt: val}})
        assert [e['code'] for e in errs] == ['unsupported'], (opt, val, errs)


@pytest.mark.skipif(not (REAL_EXTRA / 'phase-2b' / 'loopback.json').exists(), reason='results/phase-2b not fetched')
def test_codex_phase_2b_results():
    r = remote_pm.report()
    assert r['verdict'] == 'pass'
    normal = next(x for x in r['cases'] if x['case'] == 'normal')
    assert normal['steps'] == 20 and normal['bytes_sent'] + normal['bytes_received'] == 1593945194
    assert {x['case']: x['reassignments'] for x in r['cases']} == {
        'normal': 0, 'limited': 0, 'disconnect': 1, 'stall': 1, 'duplicate': 1, 'heartbeat': 0}
    assert [x['retries'] for x in r['phase2a_regression']] == [0, 1]
