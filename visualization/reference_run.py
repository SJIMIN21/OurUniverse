"""Visualization reference run: 64³ particles, 128³ mesh, L = 64 Mpc/h, z = 49 -> 0.

VISUALIZATION REFERENCE ONLY. This is not a phase acceptance run and certifies nothing about the engine. It drives the
accepted serial engine (engine.step.advance = interlaced two-grid CIC PM, ENGINE 'pm-interlaced-cic-1') without
changing it: no Global-Local / regional solver, no distributed code. The serial engine is imported, never edited.

    python -m visualization.reference_run --out results/visual-reference-64 [--steps 256] [--every 8] [--controls 128 512]

Writes (layout read by the portals' checkpoint reader):
    <out>/run/initial.h5                 step 0, engine checkpoint schema v2 (state hash)
    <out>/run/snapshots/step-NNN.h5      every --every steps
    <out>/run/state.h5                   final step
    <out>/run/density-NNN.png            CIC density projection (run.py's observe, same colour range)
    <out>/run/density-NNN.npy            float32 [mesh, mesh] projected CIC density / mean (z axis summed)
    <out>/run/pk-NNN.txt                 raw CIC P(k) shells (run.py's observe)
    <out>/run/linear-z0.txt              CAMB linear z=0 table used for the initial conditions
    <out>/manifest.json                  format 'visual-reference/1': config, IC, schedule, every snapshot, checks
    <out>/convergence.json               time-step control: the same IC with --controls step counts
NNN is the engine step index. Particle IDs are the engine's global uint64 IDs 0..N-1 in every snapshot.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import resource
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np

from engine.initial import initial_state, linear_table
from engine.mesh import density
from engine.model import Config, growth
from engine.step import advance
from engine.storage import ENGINE, UNITS, load, save
from run import observe

FORMAT = 'visual-reference/1'
SEED = 42
A0, A1 = 1 / 50, 1.0  # z = 49 -> 0, as run.py
CAMB = dict(h=.674, omega_b=.049, amplitude=2.1e-9, tilt=.965)  # engine.initial.linear_table defaults (original amplitude)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def git(*args):
    try:
        return subprocess.run(['git', *args], capture_output=True, text=True, timeout=10).stdout.strip() or None
    except Exception:
        return None


def periodic(d, box):
    return (d + box / 2) % box - box / 2


def evolve(state, grid, c, keep):
    """Advance through grid; return {step: (x, p)} at the steps in keep (aligned epochs for the controls)."""
    out = {0: (state.x.copy(), state.p.copy())} if 0 in keep else {}
    for i in range(1, len(grid)):
        state = advance(state, grid[i], c)
        if i in keep:
            out[i] = (state.x.copy(), state.p.copy())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, default=Path('results/visual-reference-64'))
    ap.add_argument('--steps', type=int, default=256)
    ap.add_argument('--every', type=int, default=8)
    ap.add_argument('--controls', type=int, nargs='*', default=[128, 512])
    ap.add_argument('--particles', type=int, default=64)
    ap.add_argument('--mesh', type=int, default=128)
    ap.add_argument('--box', type=float, default=64.0)
    args = ap.parse_args()
    if args.steps % args.every:
        ap.error('--steps must be a multiple of --every')
    t0 = time.perf_counter()
    out, run = args.out, args.out / 'run'
    (run / 'snapshots').mkdir(parents=True, exist_ok=True)
    if any((run / 'snapshots').iterdir()) or (run / 'state.h5').exists():
        ap.error('output already holds a run; use an empty --out')

    c = Config(args.box, args.mesh, .315, args.particles)
    table = linear_table(c)  # CAMB, original amplitude A_s = 2.1e-9
    np.savetxt(run / 'linear-z0.txt', table, header='k [h/Mpc], linear P(k, z=0) [(Mpc/h)^3] from CAMB (engine.initial.linear_table defaults)')
    grid = np.geomspace(A0, A1, args.steps + 1)
    ids = np.arange(args.particles ** 3, dtype=np.uint64)

    state0 = initial_state(c, grid[0], SEED, table)
    state = state0
    snaps = []

    def write(state, i):
        path = run / ('initial.h5' if i == 0 else 'state.h5' if i == args.steps else f'snapshots/step-{i:03d}.h5')
        save(path, state, c, i, grid)
        back, c2, step, sched = load(path)  # hash, IDs, schedule and config re-validated by the engine itself
        assert step == i and c2 == c and np.array_equal(back.ids, ids) and np.array_equal(back.x, state.x)
        observe(state, c, run, i)
        rho = density(state.x, c)
        np.save(run / f'density-{i:03d}.npy', (rho.sum(axis=2) / (rho.sum() / c.mesh ** 2)).astype(np.float32))
        with __import__('h5py').File(path) as f:
            state_hash = str(f.attrs['state_hash'])
        snaps.append(dict(index=len(snaps), step=i, a=float(state.a), z=float(1 / state.a - 1),
                          file=str(path.relative_to(out)), bytes=path.stat().st_size, file_sha256=sha256(path),
                          state_hash=state_hash, density_png=f'run/density-{i:03d}.png',
                          density_npy=f'run/density-{i:03d}.npy', power_spectrum=f'run/pk-{i:03d}.txt',
                          total_mass=float(state.mass.sum()), mesh_mass=float(rho.sum())))
        print(f'step {i:4d}  a={state.a:.5f}  z={1 / state.a - 1:7.3f}  {path.name}', flush=True)

    write(state, 0)
    keep = set(range(0, args.steps + 1, args.every))
    ref = {0: (state.x.copy(), state.p.copy())}
    t_main = time.perf_counter()
    for i in range(1, args.steps + 1):
        state = advance(state, grid[i], c)
        if i in keep:
            write(state, i)
            ref[i] = (state.x.copy(), state.p.copy())
    main_seconds = time.perf_counter() - t_main

    # ---- time-step control: same IC, same schedule shape, other step counts, compared at the shared epochs
    conv = []
    for n in args.controls:
        if (n * args.every) % args.steps:
            print(f'skip control {n}: epochs do not align', flush=True)
            continue
        g = np.geomspace(A0, A1, n + 1)
        stride = n * args.every // args.steps  # control steps per main snapshot interval
        t = time.perf_counter()
        got = evolve(state0, g, c, {k * stride for k in range(len(keep))})
        rows = []
        for k, i in enumerate(sorted(keep)):
            x, p = got[k * stride]
            assert abs(g[k * stride] - grid[i]) < 1e-12 * grid[i]
            dx = periodic(x - ref[i][0], c.box)
            prms = np.sqrt(np.mean(ref[i][1] ** 2))
            rows.append(dict(step_main=i, a=float(grid[i]), z=float(1 / grid[i] - 1),
                             rms_dx_mpc_h=float(np.sqrt(np.mean(np.sum(dx ** 2, 1)))),
                             max_dx_mpc_h=float(np.sqrt(np.max(np.sum(dx ** 2, 1)))),
                             rms_dp_rel=float(np.sqrt(np.mean((p - ref[i][1]) ** 2)) / prms)))
        # P(k) of the control at the final epoch vs the main run
        k_main, p_main, _ = np.loadtxt(run / f'pk-{args.steps:03d}.txt').T
        from engine.model import State
        tmp = out / '_control_pk'
        tmp.mkdir(exist_ok=True)
        x, p = got[n]
        observe(State(x, p, g[-1]), c, tmp, 0)
        k_c, p_c, _ = np.loadtxt(tmp / 'pk-000.txt').T
        for f in tmp.iterdir():
            f.unlink()
        tmp.rmdir()
        ok = np.isfinite(p_main) & (p_main > 0)
        conv.append(dict(steps=n, dlna=float(np.log(A1 / A0) / n), seconds=time.perf_counter() - t,
                         final_max_rel_power_diff=float(np.max(np.abs(p_c[ok] / p_main[ok] - 1))),
                         epochs=rows))
        print(f'control {n}: final rms dx {rows[-1]["rms_dx_mpc_h"]:.4g} Mpc/h, rms dp {rows[-1]["rms_dp_rel"]:.3g}', flush=True)
    (out / 'convergence.json').write_text(json.dumps(dict(
        main_steps=args.steps, main_dlna=float(np.log(A1 / A0) / args.steps), compared_at='every main snapshot epoch',
        note='Differences are against THIS run (main step count), not against an exact solution. A second-order '
             'integrator should show the 2N-step control about 4x closer to the main run than the N/2-step control is.',
        controls=conv), indent=1))

    # ---- checks recorded for the viewer (diagnostics, not acceptance gates)
    n = args.particles ** 3
    k0, p0, cnt = np.loadtxt(run / 'pk-000.txt').T
    D0 = growth(A0, c)[0]
    growth_rows = []
    for s in snaps:
        if s['a'] > 0.1:
            break
        k, pw, _ = np.loadtxt(out / s['power_spectrum']).T
        D = growth(s['a'], c)[0]
        growth_rows.append(dict(a=s['a'], measured_over_initial=float(pw[1] / p0[1]), linear_D2_ratio=float((D / D0) ** 2)))
    checks = dict(
        particle_ids='identical uint64 0..N-1 in every snapshot (engine load() re-validates the full ID set and order)',
        state_hash='every file re-loaded with engine.storage.load (SHA-256 state hash verified)',
        mass_conservation_max_rel=float(max(abs(s['mesh_mass'] / n - 1) for s in snaps)),
        snapshots=len(snaps),
        linear_growth_low_k=dict(shell_k_h_mpc=float(k0[1]), note='second shell, early snapshots only (a <= 0.1); raw CIC, '
                                 'cosmic variance with few modes', rows=growth_rows),
    )
    engine_commit = git('log', '-1', '--format=%H', '--', 'engine')
    manifest = dict(
        format=FORMAT,
        purpose='VISUALIZATION REFERENCE RUN. For the portals\' 3D viewer and density / P(k) displays. Not a phase acceptance run; '
                'nothing here certifies the engine at this resolution or in the nonlinear regime.',
        engine=dict(name=ENGINE, units=UNITS, solver='serial interlaced two-grid CIC PM, KDK in a (engine.step.advance)',
                    engine_last_commit=engine_commit, repository_head=git('rev-parse', 'HEAD'),
                    engine_tree_matches='fix/phase-1b @ 467dd0a (Phase 1B accepted engine); identical engine/ and run.py on '
                                        'feature/distributed-pm and feature/remote-pm',
                    global_local_solver=False, distributed=False, modified=False,
                    driver='visualization/reference_run.py (imports engine/ and run.observe; does not change them)'),
        validation_status=dict(
            engine='Phase 1B accepted 9/9 (results/fix-1b/report.md): early linear regime only (fundamental modes k≈0.098 h/Mpc, '
                   'a=0.02–0.04, 32³/64³). Late nonlinear evolution, the full k range, this 64³/128³ resolution and '
                   'cross-hardware reproducibility are NOT certified.',
            this_run='visualization only; diagnostics below and convergence.json are recorded, no acceptance gate is applied'),
        config=dict(asdict(c), particle_count=n, mean_spacing_mpc_h=c.box / c.particles, mesh_cell_mpc_h=c.box / c.mesh,
                    force_cutoff='engine default: modes with k >= particle Nyquist (pi * particles / box) are removed'),
        initial_conditions=dict(method='Zel\'dovich, engine.initial.initial_state', seed=SEED, a=A0, z=1 / A0 - 1,
                                spectrum='CAMB linear z=0 (engine.initial.linear_table), original amplitude, no rescaling',
                                camb=dict(CAMB, omega_m=c.omega_m, mnu=0, omk=0, nonlinear='none'),
                                table='run/linear-z0.txt'),
        schedule=dict(kind='log-spaced in a (as run.py)', a_start=A0, a_end=A1, steps=args.steps,
                      dlna=float(np.log(A1 / A0) / args.steps), snapshot_every_steps=args.every,
                      rationale=TIMESTEP_RATIONALE, control='convergence.json'),
        layout=dict(initial='run/initial.h5', snapshots='run/snapshots/step-NNN.h5', final='run/state.h5',
                    checkpoint='engine checkpoint schema v2: datasets x, p [N,3] float64 (Mpc/h, a^2 dx/dt), ids [N] uint64, '
                               'mass [N] float64, schedule [steps+1] float64; attrs manifest, state_hash',
                    density_png='run/density-NNN.png (run.py colours, log10 projected density/mean, vmin -0.6 vmax 0.8)',
                    density_npy='run/density-NNN.npy float32 [mesh, mesh], projected CIC density / mean along z',
                    power_spectrum='run/pk-NNN.txt columns k [h/Mpc], raw CIC P [(Mpc/h)^3], mode count; no window or shot-noise correction',
                    viewer_export='python -m visualization.portal_export <out>/run (portal branch) builds LODs from these files'),
        snapshots=snaps,
        checks=checks,
        runtime=dict(main_seconds=main_seconds, total_seconds=time.perf_counter() - t0,
                     peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (2 ** 20 if sys.platform == 'darwin' else 1024),
                     host=f'{platform.system()} {platform.machine()}', python=platform.python_version(), numpy=np.__version__),
    )
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    print(json.dumps(manifest['runtime']))


TIMESTEP_RATIONALE = (
    'run.py uses 100 log steps for z=49->0 (dlna 0.039). Phase 3B (feature/gravity-convergence: results/phase-3b/report.md) measured endpoint displacement '
    'errors 8.39/2.42/0.86% for 8/16/32 steps over a=0.02-0.04 (dlna 0.087/0.043/0.022), i.e. second order; Phase 3C '
    '(results/phase-3c/report.md) found Layzer-Irvine changes of <=0.016%p between 16/32 and 20/40 steps and uses 64 fine '
    'steps through z=0 as its late serial reference at 32^3/64^3. This run doubles spatial resolution (0.5 Mpc/h cells), so '
    'it takes 256 steps (dlna 0.0153): finer than the 32-step 0.86% setting and 4x the 64-step late reference. The same IC is '
    'rerun with 128 and 512 steps and compared at every snapshot epoch (convergence.json) to confirm the choice at this resolution.')

if __name__ == '__main__':
    main()
