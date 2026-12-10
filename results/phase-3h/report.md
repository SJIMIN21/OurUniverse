# Phase 3H · cosmological campaign in progress

Preflight passed on the project Mac with CAMB 2.0.5 and FINUFFT 2.6.0. The independently generated 192 Mpc/h spectrum starts at k=0.0163625 h/Mpc. Seed 42 completed its 1024- and 2048-step target-box references. The z=0 density correlation was 0.9989882902, below the strict >0.999 threshold. Power and LI passed. A 4096-step reference is running under the unchanged protocol. Target-box regional integration is gated on this independent refinement. The 96 Mpc/h development weak-control trajectory passed all nine recorded research gates, with z=0 density correlation 0.9999970, worst momentum drift 1.06e-7 and 41.94 MB modeled payload. The large-box and holdout conclusions are pending. [Weak-control raw evidence](cosmological/raw/n12-seed42/slab2/)

## Historical partial implementation

# Phase 3H · partial implementation and local controls

**INCOMPLETE / research only.** This branch adds a full-history runner, verifier and diagnostics. They have not been executed together in the target repository environment. No Phase 3H cosmological acceptance is asserted. The existing engine, main and portal are unchanged.

## Local execution evidence

The isolated execution container had Python 3.13.5, NumPy 2.3.5, SciPy 1.17.0. GitHub direct git access failed DNS resolution; CAMB and FINUFFT were absent. The archived CAMB table starts at k=0.0490874 h/Mpc, whereas the 192 Mpc/h fundamental is k=0.0327249 h/Mpc. No spectrum extrapolation or fabricated full-history run was used.

We reconstructed the short-pair and adaptive tile subset from the fetched Phase 3F/3G source in a local stand-alone harness. Config/force constants, spline law, neighbor selection and KDK coefficient/step rules were retained. This is a short-only control, not a clone-level regression. Fixture: 13,824 jittered lattice particles plus a relocated 20-particle group near a slab boundary, RNG 738251, at a=.5 to .5155172564941424, zero long field, buffer=13.5, eta=.01. It is not a CAMB IC. A separate static fixture passed ownership and short-force agreement before execution. Raw values are serialized in synthetic-interval.json and synthetic-memory-weak.json (timings are single-host, non-repeated observations).

|slabs|ghost/owner|max included|duplicated initial pairs|payload MB|serial tile s|ideal parallel tile s|largest-included tile peak RSS MiB|
|---|---:|---:|---:|---:|---:|---:|---:|
|2|0.25825|8698|131005|2.304816|0.83043|0.42195|134.26|
|4|0.51570|5268|153347|2.618008|0.82075|0.24892|129.73|
|8|1.03270|3554|198639|3.246944|0.70264|0.15268|127.27|

Static full-source short-force RMS errors were below 2e-16. These are not physical-force oracle checks. The 8-slab clock control reduced normalized momentum drift from 2.5225e-9 to 2.6857e-10 by using a common union schedule; full-box same-schedule drift was 2.8083e-18. These differences are conditional contrasts, not an additive causal decomposition. The full-history diagnostics add a four-way control and interaction term.

The 96 Mpc/h 2-slab synthetic geometry and 192 Mpc/h 4x2x2 geometry have the same mean 864 owner particles and nominal tile dimensions. Ghost/owner was 0.5162 vs 1.3955 because transverse boundaries become inter-region interfaces. This is a topology-changing weak-scaling control, not a full-history result. With 192 Mpc/h and eight bricks (2x2x2), ghost/owner was 0.9878 compared with 1.0327 for eight slabs. Peak RSS here is one fresh-process replay for the largest-included tile only; it is not a bound for all workers.

## Reproduction / status

Read protocol.md first. Preflight and execution are separate. Run from the root of this branch in the Phase 3G Python environment. Every output directory/file is created without overwriting existing run results. The runner uses the existing project TreePM pair law and Phase 3G adaptive tile algorithm; no external source copied. NumPy/SciPy/FINUFFT/CAMB retain their existing project dependency licenses and upstream references. See Phase 3G report for GADGET-4, Abacus and SWIFT design references.

Preflight:
```bash
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python -c 'from tests.phase3h_verify import main; main()' preflight
```

Execution, on a host that passed preflight:
```bash
export DATA="$HOME/OU-data/phase-3h"
python -c 'from research.phase3h_runner import main; main()' prepare "$DATA" 24 42
```

Verify the generated IC before integration:
```bash
python -c 'from tests.phase3h_verify import main; main()' ic --root "$DATA" --n 24 --seed 42
```

Full-history reference and regional runs:
```bash
for steps in 1024 2048; do
  python -c 'from research.phase3h_runner import main; main()' reference "$DATA" 24 42 --steps "$steps"
done
python -c 'from tests.phase3h_verify import main; main()' references --root "$DATA" --n 24 --seed 42
for shape in slab2 slab4 slab8 brick4 brick8 weak16; do
  python -c 'from research.phase3h_runner import main; main()' regional "$DATA" 24 42 --shape "$shape"
done
```

Verification, separately:
```bash
for shape in slab2 slab4 slab8 brick4 brick8 weak16; do
  python -c 'from tests.phase3h_verify import main; main()' acceptance --root "$DATA" --n 24 --seed 42 --shape "$shape"
  python -c 'from tests.phase3h_diagnostics import main; main()' "$DATA" 24 42 "$shape" momentum
  python -c 'from tests.phase3h_diagnostics import main; main()' "$DATA" 24 42 "$shape" memory
done
```

Repeat the frozen protocol with seed 316927 and independent 96 Mpc/h (n=12) IC for the weak control. A separate script for matched snapshot-tiling workload can be used without interpreting that result as physical evolution. Record all gate failures, not just accepted configurations. Copy only small measured JSON results to results/phase-3h; do not commit large NPZ files or overwrite the synthetic record.

Pending: end-to-end import and integration testing on the actual branch with CAMB and FINUFFT; full cosmological run/reference and holdout; full-history acceptance; network performance. Neither the synthetic measurement nor the staged implementation is a production approval.
