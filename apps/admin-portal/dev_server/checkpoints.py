"""Real engine checkpoints as read-only simulations and snapshots for both portals.

The server never imports engine/. It reads the engine's HDF5 checkpoints directly (state schema 1 or 2, see
engine/storage.py), verifies the schema-2 SHA-256 state hash with the same canonical rules, and serves particle
LODs for the 3D viewer. Every value shown (a, z, step count, box, particle count) is read from the files.

Where runs are found (each directory that holds state.h5 is one run):
  <repo>/results/**                       runs committed on the current branch (e.g. results/run, Phase 1B)
  $UNIVERSE_EXTRA_RESULTS/**              read-only copies of another branch's results/, default
                                          apps/user-portal/dev/.engine-results/results (gitignored), filled by
                                          `pnpm --filter user-portal fetch-results` from origin/feature/distributed-pm
                                          with git archive, so Codex's branch is never merged or modified

Snapshots of a run, in step order: <run>/initial.h5, <run>/snapshots/*.h5, <run>/state.h5 (only files that exist).
Identifiers follow the user portal's convention:
  simulation  sim_ref_<key>          key = run path below the results root with '/' -> '-' (run, phase-2a-run)
  snapshot    ref.<key>.<step:03d>
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np

from .engine_info import RESULTS, ROOT

EXTRA = Path(os.environ.get('UNIVERSE_EXTRA_RESULTS', ROOT / 'apps/user-portal/dev/.engine-results/results'))
EXTRA_BRANCH = os.environ.get('UNIVERSE_EXTRA_BRANCH', 'feature/distributed-pm')
LOD_COUNTS = (8_192, None)  # None = all particles. Same permutation seed (0) as both viewer exporters.
PERMUTATION_SEED = 0
_lock = threading.Lock()


def _canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def _state_hash(meta, arrays):
    """Read-only mirror of engine/storage.py checksum() (schema 2)."""
    digest = hashlib.sha256(_canonical(meta))
    for name, arr in sorted(arrays.items()):
        data = np.ascontiguousarray(arr, dtype=arr.dtype.newbyteorder('<'))
        digest.update(_canonical([name, data.dtype.str, data.shape]))
        digest.update(data.tobytes())
    return digest.hexdigest()


def cosmic_time(a, omega_m):
    """Age at scale factor a in units of 1/H0 for the engine's flat matter + Lambda model (DESIGN.md)."""
    ol = 1.0 - omega_m
    if ol <= 0:
        return 2.0 / 3.0 * a ** 1.5 / math.sqrt(omega_m)
    return 2.0 / (3.0 * math.sqrt(ol)) * math.asinh(math.sqrt(ol / omega_m) * a ** 1.5)


def _header(path: Path) -> dict:
    """Metadata only (cheap): schema, step, a, config, schedule."""
    import h5py
    with h5py.File(path, 'r') as f:
        schema = int(f.attrs['schema'])
        schedule = f['schedule'][:] if 'schedule' in f else None
        if schema == 1:
            cfg = json.loads(f.attrs['config'])
            return dict(schema=1, step=int(f.attrs['step']), a=float(f.attrs['a']), config=cfg, engine=None,
                        state_hash=None, schedule=schedule, n=int(f['x'].shape[0]))
        if schema == 2:
            meta = json.loads(f.attrs['manifest'])
            h = f.attrs['state_hash']
            return dict(schema=2, step=int(meta['step']), a=float(meta['a']), config=meta['config'],
                        engine=meta.get('engine'), state_hash=h.decode() if isinstance(h, bytes) else str(h),
                        schedule=schedule, n=int(f['x'].shape[0]))
    raise ValueError(f'{path}: unsupported checkpoint schema {schema}')


def _arrays(path: Path):
    """Positions and global ids; schema-2 hash verified before use."""
    import h5py
    with h5py.File(path, 'r') as f:
        schema = int(f.attrs['schema'])
        if schema == 1:
            x = f['x'][:]
            return x, np.arange(len(x), dtype=np.uint64), None
        meta = json.loads(f.attrs['manifest'])
        arrays = {k: f[k][:] for k in ('x', 'p', 'ids', 'mass', 'schedule')}
        stored = f.attrs['state_hash']
        stored = stored.decode() if isinstance(stored, bytes) else str(stored)
    ok = _state_hash(meta, arrays) == stored
    if not ok:
        raise ValueError(f'{path}: state hash mismatch')
    return arrays['x'], arrays['ids'], stored


def _roots():
    seen = []
    for base in (RESULTS, EXTRA):
        if base.is_dir() and base.resolve() not in [s.resolve() for s in seen]:
            seen.append(base)
    return seen


def _run_dirs():
    out = []
    for base in _roots():
        for state in sorted(base.rglob('state.h5')):
            run = state.parent
            key = str(run.relative_to(base)).replace(os.sep, '-')
            if key == '.':
                continue
            out.append((key, run, base))
    uniq = {}
    for key, run, base in out:  # results/ on this branch wins over the fetched copy
        uniq.setdefault(key, (run, base))
    return uniq


def _files(run: Path):
    files = []
    if (run / 'initial.h5').exists():
        files.append(run / 'initial.h5')
    if (run / 'snapshots').is_dir():
        files += sorted((run / 'snapshots').glob('*.h5'))
    files.append(run / 'state.h5')
    return files


def _report(run: Path):
    """Engine report next to the run (Phase 2A: results/phase-2a/{report.md, measurements.json, criteria.md})."""
    phase = run.parent
    out = {}
    for name in ('report.md', 'criteria.md', 'measurements.json', 'standalone.json'):
        p = phase / name
        if p.is_file():
            out[name] = p
    return out


@lru_cache(maxsize=32)
def _run_info_cached(key: str, mtime: float):
    run, base = _run_dirs()[key]
    snaps = []
    for f in _files(run):
        h = _header(f)
        h['file'] = f
        snaps.append(h)
    by_step = {}
    for s in sorted(snaps, key=lambda s: s['step']):
        by_step.setdefault(s['step'], s)
    snaps = list(by_step.values())
    cfg = snaps[-1]['config']
    sched = next((s['schedule'] for s in reversed(snaps) if s['schedule'] is not None), None)
    rel = run.relative_to(base)
    origin = 'results/' + str(rel).replace(os.sep, '/')
    branch = None if base == RESULTS else EXTRA_BRANCH
    return dict(key=key, dir=run, origin=origin, branch=branch, config=cfg, snapshots=snaps,
                schedule=None if sched is None else [float(v) for v in sched], reports=_report(run))


def runs():
    out = []
    for key, (run, _) in sorted(_run_dirs().items()):
        mtime = max(f.stat().st_mtime for f in _files(run) if f.exists())
        try:
            out.append(_run_info_cached(key, mtime))
        except (OSError, ValueError, KeyError) as e:
            print('checkpoint catalog: skipping', run, e)
    return out


def run_by_sim(sim_id: str):
    return next((r for r in runs() if f'sim_ref_{r["key"]}' == sim_id), None)


def _z(a):
    return 1.0 / a - 1.0


def simulation(r) -> dict:
    cfg, sched, snaps = r['config'], r['schedule'], r['snapshots']
    last = snaps[-1]
    total = (len(sched) - 1) if sched else None
    a_start = sched[0] if sched else snaps[0]['a']
    a_end = sched[-1] if sched else last['a']
    distributed = 'phase-2a' in r['origin']
    om = float(cfg.get('omega_m', 0.315))
    return {
        'simulation_id': f'sim_ref_{r["key"]}', 'name': f'{"Local distributed PM" if distributed else "Reference run"} · {r["origin"]}',
        'description': ('Real output of the Phase 2A local distributed PM: two worker processes on one computer, '
                        'compared step by step with the serial engine (results report PASS).') if distributed else
                       'Real output of the single-computer PM engine (ROADMAP 1B), computed on one machine.',
        'status': 'completed' if total is not None and last['step'] >= total else 'running',
        'step': last['step'], 'total_steps': total, 'a': last['a'], 'target_a': a_end,
        'a_start': a_start, 'z_start': _z(a_start), 'z_end': _z(a_end), 'current_z': _z(last['a']),
        'time_start_h0inv': cosmic_time(a_start, om), 'time_end_h0inv': cosmic_time(a_end, om),
        'accepted_snapshot_id': None,  # no snapshot has passed the server validator (ROADMAP 4)
        'box_mpc_h': float(cfg['box']), 'particles_per_side': int(cfg['particles']), 'mesh': int(cfg['mesh']),
        'omega_m': om, 'mode': 'local_distributed' if distributed else 'reference',
        'partition': partition(r) if distributed else None,
        'source': {'path': r['origin'], 'branch': r['branch'] or 'current', 'engine': last['engine'],
                   'schema': last['schema']},
        'provenance': 'live',
    }


def partition(r):
    """Phase 2A splits sorted global ids with np.array_split into two workers (results/phase-2a/report.md).
    The engine does not yet write the partition into its outputs, so this is declared by the portal."""
    n = r['snapshots'][-1]['n']
    bounds = np.array_split(np.arange(n), 2)
    return {'scheme': 'contiguous_id_ranges', 'source': 'distributed/local.py · np.array_split(sorted ids, 2)',
            'declared_by': 'portal',
            'workers': [{'worker': f'Local worker {i + 1}', 'id_start': int(b[0]), 'id_end': int(b[-1]) + 1} for i, b in enumerate(bounds)]}


def snapshot_id(r, s):
    return f'ref.{r["key"]}.{s["step"]:03d}'


def snapshots(r) -> list[dict]:
    cfg = r['config']
    om = float(cfg.get('omega_m', 0.315))
    out = []
    n_all = r['snapshots'][-1]['n']
    lods = [{'level': i, 'particle_count': n_all if c is None else min(c, n_all)} for i, c in enumerate(LOD_COUNTS)]
    for s in r['snapshots']:
        frame = r['dir'] / f'density-{s["step"]:03d}.png'
        sid = snapshot_id(r, s)
        out.append({
            'snapshot_id': sid, 'simulation_id': f'sim_ref_{r["key"]}', 'step': s['step'], 'a': s['a'], 'z': _z(s['a']),
            'time_h0inv': cosmic_time(s['a'], om),
            'fields': [{'name': 'positions', 'units': 'Mpc/h', 'shape': [s['n'], 3],
                        'hash': f'sha256:{s["state_hash"]}' if s['state_hash'] else None,
                        'download': f'/v1/snapshots/{sid}/checkpoint'}] +
                      ([{'name': 'density_projection', 'units': 'log10(projected density / mean)', 'shape': [cfg['mesh'], cfg['mesh']],
                         'hash': None, 'download': f'/v1/snapshots/{sid}/density.png'}] if frame.exists() else []),
            'work_refs': [], 'provenance': 'live', 'validation': 'unvalidated',
            'source_note': (f'Engine checkpoint {r["origin"]}/{s["file"].name} (schema v{s["schema"]}'
                            f'{", SHA-256 state hash verified on read" if s["state_hash"] else ""}). '
                            'Not accepted through the server validator yet.'),
            'source_file': f'{r["origin"]}/{s["file"].name}', 'schema': s['schema'], 'engine': s['engine'],
            'lods': lods, 'density_image': f'/v1/snapshots/{sid}/density.png' if frame.exists() else None,
        })
    return out


def find_snapshot(snap_id: str):
    for r in runs():
        for s in r['snapshots']:
            if snapshot_id(r, s) == snap_id:
                return r, s
    return None, None


@lru_cache(maxsize=16)
def _lod_cached(path: str, mtime: float, box: float, lod: int):
    x, ids, _ = _arrays(Path(path))
    n = len(ids)
    if n and int(ids.max()) >= 2 ** 32:
        raise ValueError('ids exceed uint32; the viewer format needs u64 ids first')
    order = np.random.default_rng(PERMUTATION_SEED).permutation(n)
    counts = sorted({n if c is None else min(c, n) for c in LOD_COUNTS})
    rows = order[:counts[min(lod, len(counts) - 1)]]
    unit = np.mod(x / box, 1.0).astype('<f4')
    unit[unit >= 1.0] = 0.0
    return unit[rows].tobytes(), ids[rows].astype('<u4').tobytes()


def particles(r, s, lod: int, field: str) -> bytes:
    with _lock:  # h5py is not thread-safe
        pos, ids = _lod_cached(str(s['file']), s['file'].stat().st_mtime, float(r['config']['box']), int(lod))
    return ids if field == 'ids' else pos


def distributed_report(r):
    """Phase 2A split-vs-serial acceptance as the engine wrote it (results/phase-2a). Same shape and rules as the user
    portal's DistributedReport type. Thresholds are transcribed from criteria.md (prose, recorded before the run)."""
    rep = r['reports']
    if 'measurements.json' not in rep:
        return None
    m = json.loads(rep['measurements.json'].read_text())
    st = json.loads(rep['standalone.json'].read_text()) if 'standalone.json' in rep else None
    phase_rel = r['origin'].rsplit('/', 1)[0]

    def max_err(steps):
        return {'position': max(s[0] for s in steps), 'momentum': max(s[1] for s in steps), 'power': max(s[2] for s in steps)}
    runs_ = []
    for k in ('normal', 'recovery'):
        d = m.get(k)
        if not isinstance(d, dict):
            continue
        runs_.append({
            'name': 'Normal run' if k == 'normal' else 'Forced-kill recovery',
            'description': ('Both workers run to the end; an already accepted task is resubmitted to test duplicate rejection.'
                            if k == 'normal' else
                            "A worker process is killed right after receiving a step-6 task; the same input is reassigned to a new process."),
            'accepted': d.get('accepted'), 'retries': d.get('retries'), 'duplicate_rejections': d.get('duplicate_rejections'),
            'max_mass_error': d.get('max_mass_error'), 'max_errors': max_err(d['steps']),
            'seconds_including_checkpoint': d.get('seconds_including_checkpoint')})
    if not runs_:
        return None
    worst = lambda f: max(x['max_errors'][f] for x in runs_)
    mass = max(x['max_mass_error'] for x in runs_)
    steps = len(m['normal']['steps']) if 'normal' in m else len(m[next(iter(m))]['steps'])
    rec = next((x for x in runs_ if x['name'].startswith('Forced')), None)
    checks = [
        {'name': 'Split equals serial · positions', 'description': f'Largest periodic position difference vs the one-process engine over {steps} steps.',
         'measured': worst('position'), 'unit': 'native units', 'tolerance': '< 1e-10', 'passed': worst('position') < 1e-10},
        {'name': 'Split equals serial · momenta', 'description': f'Largest canonical momentum difference vs the one-process engine over {steps} steps.',
         'measured': worst('momentum'), 'unit': 'native units', 'tolerance': '< 1e-10', 'passed': worst('momentum') < 1e-10},
        {'name': 'Split equals serial · power spectrum', 'description': 'Largest shell-averaged CIC power relative difference vs serial.',
         'measured': worst('power'), 'unit': 'relative', 'tolerance': '< 1e-9', 'passed': worst('power') < 1e-9},
        {'name': 'Mass conservation', 'description': 'Largest relative error of total mass on the two deposit grids.',
         'measured': mass, 'unit': 'relative', 'tolerance': '< 1e-12', 'passed': mass < 1e-12},
        {'name': 'Each task accepted once', 'description': 'Task id = SHA-256 of the bytes sent; the coordinator accepts each id once.',
         'measured': ' / '.join(str(x['accepted']) for x in runs_), 'unit': 'tasks (normal / recovery)', 'tolerance': 'each once', 'passed': None},
        {'name': 'Duplicate submission rejected', 'description': 'An already accepted task id is presented again.',
         'measured': runs_[0]['duplicate_rejections'], 'unit': 'rejected', 'tolerance': None, 'passed': (runs_[0]['duplicate_rejections'] or 0) >= 1},
    ]
    if rec:
        checks.append({'name': 'Recovery after a killed worker', 'description': "The killed worker's task is reassigned and the run finishes identically.",
                       'measured': rec['retries'], 'unit': 'retry', 'tolerance': None,
                       'passed': (rec['retries'] or 0) >= 1 and worst('position') < 1e-10})
    report = rep['report.md'].read_text() if 'report.md' in rep else ''
    import re
    verdict = 'pass' if re.search(r'판정:\s*PASS|Verdict:\s*PASS', report, re.I) else \
        'fail' if re.search(r'판정:\s*FAIL|Verdict:\s*FAIL', report, re.I) else None
    cfg = r['config']
    part = partition(r)
    return {
        'simulation_id': f'sim_ref_{r["key"]}', 'phase': '2A', 'verdict': verdict,
        'source': f'{phase_rel}/measurements.json, standalone.json, report.md',
        'config': f'{cfg["particles"]}³ particles · {cfg["mesh"]}³ mesh · {cfg["box"]} Mpc/h box · {steps} steps',
        'workers': len(part['workers']), 'transport': 'Local child processes over OS pipes (trusted, one machine)',
        'checks': checks, 'runs': runs_,
        'performance': None if st is None else {
            'source': f'{phase_rel}/standalone.json', 'wall_seconds': st.get('wall_seconds'),
            'serial_compute_seconds': m.get('serial_compute_seconds'), 'reduce_fft_seconds': st.get('reduce_fft_seconds'),
            'dispatch_seconds': st.get('dispatch_seconds'), 'coordinator_peak_mib': st.get('coordinator_peak_mib'),
            'worker_peak_mib': st.get('worker_peak_mib'), 'bytes_sent': st.get('bytes_sent'), 'bytes_received': st.get('bytes_received'),
            'caveats': ['The full force field is currently sent to each worker, so data movement is large.',
                        'Dispatch time mixes serialization, transfer and worker arithmetic; they are not separated.',
                        "Memory is each process's own peak, not the combined total.",
                        'Some measurements overlapped with other validation runs; do not read them as a speed benchmark.']},
        'provenance': 'live',
    }
