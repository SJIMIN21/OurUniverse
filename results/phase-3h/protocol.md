# Phase 3H preregistered full-history protocol

Status: implementation staged; full-history execution and acceptance pending.
Base: d673564671dada82c10ba3b853156213710f50e5. Production remains unchanged.

- Development seed 42; new holdout seed 316927 (fixed before any full-history run).
- L=192 Mpc/h, n=24^3, mesh=96^3; independently generate full-amplitude CAMB/Zel'dovich IC, including modes longer than 128 Mpc/h. Do not extrapolate the archived spectrum below its first k.
- Same force law as 3G: spline epsilon=.2, Gaussian split=2.5, pair cutoff=12.5 Mpc/h, TSC compensated PM.
- Fix 128 global intervals, eta=.01, buffer=13.5 Mpc/h. Slabs 2,4,8; brick controls 2x2x1,2x2x2. Never pick a configuration based on the reserved seed.
- Reference: 1024 vs 2048 uniform log-a steps, nine matched epochs, energy at every step; if reference gates fail, record failure and use a separately executed 4096-step reference and new comparison.
- Preserve Phase 3G force RMS <1%, maximum <5%, boundary bins <2%, inner-shell power <2%, correlation >.999, relative momentum drift <1e-6 at every global endpoint, exact IDs/masses, |historical LI|<1%, and no fully replicated tile. Audit actual applied short forces at all outer endpoints; independent Ewald oracle at initial and common accepted substeps of five intervals. Boundary bins use distance to nearest partition face, normalized by full target RMS. No claim for private epochs without common endpoints.
- Strong scaling: same IC and fixed box, varying partition. Only compare passed configurations for accuracy-controlled performance conclusions. Weak scaling: fresh 96 Mpc/h, 12^3 particles, 48^3 mesh, 2 slabs vs 192 Mpc/h and 4x2x2 bricks (mean 864 owners per tile, same nominal tile dimensions). This comparison changes transverse periodic topology and is not perfect geometrical weak scaling; explicitly record that limitation. Snapshot tiling is a separate workload-only control, not a full-history substitute.
- Count every evaluated short pair (including rejected trials) by a separately timed neighbor count. Record total sequential measured tile compute excluding count overhead, ideal parallel estimate (sum of per-interval max tile times + coordinator), separately measured coordinator time, memory in fresh worker processes at three epochs, maximum sampled imbalance, and payload estimate (88 B per included and 56 B per returned owner). These are not network measurements. No parallel speedup claim.
- Momentum: worst interval by net momentum increment, replay four conditions (private vs full source, independent vs union clocks), report signed vector contrasts and interaction. No correction is fed back.
- Keep new output separate from 3G. Record missing or failed runs, and do not claim production approval.
