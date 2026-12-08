"""Real engine checkpoints served to both portals: a/z/time ranges come from the files, schema-2 hashes are checked,
particle ids line up between snapshots, and a tampered checkpoint is refused.
The Phase 2A test runs when results/phase-2a was fetched (pnpm --filter user-portal fetch-results); otherwise it skips.
"""
import hashlib
import json
import os

import numpy as np
import pytest

os.environ['UNIVERSE_NO_APP'] = '1'
from fastapi.testclient import TestClient  # noqa: E402

from dev_server import checkpoints  # noqa: E402
from dev_server.app import create_app  # noqa: E402

PHASE2A = checkpoints.EXTRA / 'phase-2a' / 'run'


def _write_v2(path, step, a, schedule, n_side=4, box=8.0, shift=0.0):
    import h5py
    n = n_side ** 3
    ids = np.arange(n, dtype=np.uint64)
    g = (np.indices((n_side,) * 3).reshape(3, -1).T + .5) * box / n_side
    x = np.mod(g + shift, box)
    arrays = dict(x=x, p=np.zeros_like(x), ids=ids, mass=np.ones(n), schedule=np.asarray(schedule, dtype=np.float64))
    cfg = {'box': box, 'mesh': 8, 'omega_m': 0.3, 'particles': n_side}
    meta = dict(schema=2, state_schema=2, config_schema=1, engine='test', units='u', config=cfg,
                config_hash=hashlib.sha256(checkpoints._canonical(cfg)).hexdigest(), step=step, a=a)
    with h5py.File(path, 'w') as f:
        f.attrs.update(schema=2, manifest=checkpoints._canonical(meta).decode(), state_hash=checkpoints._state_hash(meta, arrays))
        for k, v in arrays.items():
            f.create_dataset(k, data=v)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    extra = tmp_path / 'extra'
    run = extra / 'phase-x' / 'run'
    run.mkdir(parents=True)
    sched = list(np.geomspace(.1, .2, 5))
    _write_v2(run / 'initial.h5', 0, sched[0], sched)
    _write_v2(run / 'state.h5', 4, sched[-1], sched, shift=.3)
    monkeypatch.setattr(checkpoints, 'EXTRA', extra)
    checkpoints._run_info_cached.cache_clear()
    checkpoints._lod_cached.cache_clear()
    return TestClient(create_app(tmp_path / 's.db', background=False), raise_server_exceptions=False), run


def test_ranges_come_from_the_checkpoint_files(client):
    c, run = client
    sim = c.get('/v1/simulations/sim_ref_phase-x-run').json()
    assert sim['a_start'] == pytest.approx(.1) and sim['target_a'] == pytest.approx(.2)
    assert sim['z_start'] == pytest.approx(9) and sim['z_end'] == pytest.approx(4)
    assert sim['total_steps'] == 4 and sim['step'] == 4 and sim['status'] == 'completed' and sim['provenance'] == 'live'
    assert sim['time_start_h0inv'] < sim['time_end_h0inv']
    snaps = c.get('/v1/simulations/sim_ref_phase-x-run/snapshots').json()['items']
    assert [s['snapshot_id'] for s in snaps] == ['ref.phase-x-run.000', 'ref.phase-x-run.004']
    assert snaps[0]['fields'][0]['hash'].startswith('sha256:') and snaps[0]['lods'][-1]['particle_count'] == 64


def test_particles_line_up_between_snapshots(client):
    c, _ = client
    get = lambda sid, f: c.get(f'/v1/snapshots/{sid}/particles?lod=1&field={f}')
    r0, r1 = get('ref.phase-x-run.000', 'positions'), get('ref.phase-x-run.004', 'positions')
    assert r0.headers['x-provenance'] == 'live' and len(r0.content) == 64 * 3 * 4
    assert get('ref.phase-x-run.000', 'ids').content == get('ref.phase-x-run.004', 'ids').content
    p0 = np.frombuffer(r0.content, '<f4').reshape(-1, 3)
    p1 = np.frombuffer(r1.content, '<f4').reshape(-1, 3)
    assert np.all((p0 >= 0) & (p0 < 1)) and np.allclose(np.mod(p1 - p0, 1), .3 / 8, atol=1e-6)


def test_tampered_checkpoint_is_refused(client):
    c, run = client
    import h5py
    with h5py.File(run / 'state.h5', 'r+') as f:
        f['x'][0, 0] += 1e-3
    checkpoints._lod_cached.cache_clear()
    r = c.get('/v1/snapshots/ref.phase-x-run.004/particles?lod=0')
    assert r.status_code == 409 and r.json()['code'] == 'checkpoint_invalid'


@pytest.mark.skipif(not (PHASE2A / 'state.h5').exists(), reason='results/phase-2a not fetched')
def test_phase_2a_initial_and_final(tmp_path):
    checkpoints._run_info_cached.cache_clear()
    c = TestClient(create_app(tmp_path / 'p.db', background=False))
    sim = c.get('/v1/simulations/sim_ref_phase-2a-run').json()
    assert sim['mode'] == 'local_distributed' and sim['step'] == 20 and sim['total_steps'] == 20
    assert sim['a_start'] == pytest.approx(.02) and sim['target_a'] == pytest.approx(.04)
    assert [w['id_end'] - w['id_start'] for w in sim['partition']['workers']] == [16384, 16384]
    snaps = c.get('/v1/simulations/sim_ref_phase-2a-run/snapshots').json()['items']
    assert [(s['step'], s['schema']) for s in snaps] == [(0, 2), (20, 2)]
    # same viewer bytes as Codex's own exporter output for the final state (universe-viewer/1, permutation seed 0)
    viewer = PHASE2A.parent / 'viewer' / 'run'
    if (viewer / 'lod0.pos.f32').exists():
        assert c.get('/v1/snapshots/ref.phase-2a-run.020/particles?lod=0').content == (viewer / 'lod0.pos.f32').read_bytes()
        assert c.get('/v1/snapshots/ref.phase-2a-run.020/particles?lod=0&field=ids').content == (viewer / 'lod0.ids.u32').read_bytes()
    rep = c.get('/v1/simulations/sim_ref_phase-2a-run/distributed-report').json()
    assert rep['verdict'] == 'pass' and all(ch['passed'] is not False for ch in rep['checks'])
    assert json.loads(json.dumps(rep))['runs'][1]['retries'] >= 1
