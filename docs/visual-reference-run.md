# Visualization reference run (64³ particles, 128³ mesh)

**Purpose: visualization only.** This run feeds the portals' 3D viewer, density maps and P(k) plots with a denser,
full-history universe than `results/run` (32³, schema v1, one final checkpoint). It is **not** a phase acceptance run
and certifies nothing about the engine at this resolution or in the nonlinear regime.

## What produced it

| Item | Value |
|---|---|
| Engine | `engine/` unchanged, `ENGINE = 'pm-interlaced-cic-1'` (Phase 1B accepted, `fix/phase-1b @ 467dd0a`; identical `engine/` and `run.py` on `feature/distributed-pm`, `feature/remote-pm`) |
| Solver | serial interlaced two-grid CIC PM, KDK in a (`engine.step.advance`). **No Global–Local / regional solver**, no distributed code |
| Driver | `visualization/reference_run.py` (this branch). Imports `engine/` and `run.observe`; edits neither |
| Box, particles, mesh | L = 64 Mpc/h, 64³ = 262,144 particles (1 Mpc/h spacing), 128³ mesh (0.5 Mpc/h cells) |
| Cosmology | Ωm = 0.315, flat ΛCDM, h = 0.674, Ωb = 0.049 |
| Initial conditions | Zel'dovich (`engine.initial.initial_state`), seed 42, a = 0.02 (z = 49). CAMB linear z=0 spectrum from `engine.initial.linear_table` with the **original amplitude** A_s = 2.1×10⁻⁹, n_s = 0.965, no rescaling. Table saved as `run/linear-z0.txt` |
| Time steps | 256 steps log-spaced in a from 0.02 to 1 (Δln a = 0.0153). Rationale below |
| Snapshots | every 8 steps: 33 engine checkpoints (step 0, 8, …, 256) |

### Time-step choice

- `run.py` uses 100 log steps for z = 49 → 0 (Δln a = 0.039).
- Phase 3B (`feature/gravity-convergence`, `results/phase-3b/report.md`): endpoint displacement errors 8.39 / 2.42 / 0.86 %
  for 8 / 16 / 32 steps over a = 0.02–0.04 (Δln a = 0.087 / 0.043 / 0.022), consistent with second order.
- Phase 3C (`results/phase-3c/report.md`): Layzer–Irvine changes ≤ 0.016 %p between 16/32 and 20/40 steps; 64 fine steps
  through z = 0 serve as the late serial reference at 32³/64³.
- This run doubles the spatial resolution, so it uses 256 steps: finer than the 32-step 0.86 % setting and four times the
  64-step late reference. The **same initial state is rerun with 128 and 512 steps** and compared at all 33 snapshot
  epochs; results are in `convergence.json`.

### Measured time-step control (convergence.json)

Same initial state, compared with the 256-step run at the shared epochs (mean particle spacing is 1 Mpc/h):

| Control | z = 6.07 rms Δx | z = 1.66 rms Δx | z = 0 rms Δx | z = 0 max Δx | z = 0 rms Δp / rms p | z = 0 max P(k) shell diff |
|---|---:|---:|---:|---:|---:|---:|
| 128 steps | 6.6e−5 Mpc/h | 5.0e−4 | 4.3e−3 | 0.089 | 0.62 % | 1.14 % |
| 512 steps | 1.6e−5 Mpc/h | 1.3e−4 | 1.3e−3 | 0.080 | 0.17 % | 0.29 % |

The 128-step difference is 3.4–4× the 512-step difference, as expected for the second-order KDK integrator. The
Richardson estimate of the 256-step run's own time-step error at z = 0 is ≈ 1.7×10⁻³ Mpc/h rms displacement and
≈ 0.4 % in shell power. The largest individual displacements (≈ 0.08 Mpc/h) sit in the densest regions, where
trajectories are chaotic; they do not shrink between 256 and 512 steps the way the rms does.

Other recorded diagnostics: mesh mass conserved to 1.1×10⁻¹⁶ in all 33 snapshots; the second P(k) shell
(k = 0.22 h/Mpc) follows linear D(a)² within 0.1 % at a = 0.023 and is 4.4 % above it by a = 0.098 (single realization,
few modes, onset of mode coupling). Main run 396 s, all three runs 23 min, peak RSS 1.36 GB on an M-series Mac.

## Where the files are

Snapshots are about 17 MB each (≈ 0.6 GB in total), so they are **not committed**. On the project lead's Mac:

```
/Users/jimin/OU/results/visual-reference-64/      (self-ignored: its .gitignore is "*")
  manifest.json            format "visual-reference/1" — read this first
  convergence.json         128 / 512-step controls vs the 256-step run, per snapshot epoch
  run.log                  console output
  run/initial.h5           step 0
  run/snapshots/step-NNN.h5   steps 8 … 248
  run/state.h5             step 256 (z = 0)
  run/density-NNN.png      CIC density projection, run.py colours (log10 ρ/ρ̄, −0.6 … 0.8)
  run/density-NNN.npy      float32 [128, 128] projected CIC density / mean (summed along z)
  run/pk-NNN.txt           raw CIC P(k): k [h/Mpc], P [(Mpc/h)³], mode count
  run/linear-z0.txt        CAMB table used for the IC
```

Regenerate anywhere (about 25 minutes on an M-series laptop including the controls):

```bash
python -m visualization.reference_run --out results/visual-reference-64
```

The lightweight parts (manifest, convergence, P(k), density PNG/NPY) are copied into this branch under
`results/visual-reference-64/` for review without the HDF5 files.

## Reading it (portal / viewer contract)

- Layout matches the portals' checkpoint reader: `<run>/initial.h5`, `<run>/snapshots/*.h5` in step order, `<run>/state.h5`.
- Every file is an engine checkpoint **schema v2**: datasets `x`, `p` [N,3] float64 (Mpc/h, canonical p = a² dx/dt),
  `ids` [N] uint64, `mass` [N] float64, `schedule` [257] float64; attributes `manifest` (canonical JSON with engine,
  units, config, config_hash, step, a) and `state_hash` (SHA-256). Load with `engine.storage.load` to verify.
- **Particle IDs are 0 … 262,143 in ascending order in every snapshot**; row i is the same particle in all files.
  The driver re-loads each file with `engine.storage.load`, which rejects a missing, duplicated or reordered ID set.
- `manifest.json → snapshots[]`: `index, step, a, z, file, bytes, file_sha256, state_hash, density_png, density_npy,
  power_spectrum, total_mass, mesh_mass`.
- Redshift z = 1/a − 1; the step index NNN is the engine step (0 … 256).
- P(k) is the raw CIC estimate from `run.observe` (no window deconvolution, no shot-noise subtraction); shells up to
  k = π·particles/box (the engine's force cutoff).

## Numerical status recorded with the run

- Engine: Phase 1B accepted 9/9 for the **early linear regime only** (fundamental modes k ≈ 0.098 h/Mpc, a = 0.02–0.04,
  32³/64³). Late nonlinear evolution, the full k range, this resolution and cross-hardware reproducibility are not certified.
- This run: diagnostics only (no acceptance gate): mesh mass conservation, ID and hash checks on every file, early
  low-k growth vs linear D(a)², and the 128 / 256 / 512-step control in `convergence.json`.
- Use for visualization and qualitative explanation. Do not quote it as a validated nonlinear power spectrum or halo result.
