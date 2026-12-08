# Phase 3C · reference accuracy and global–local convergence

**Decision: retain D as experimental.** All eight archived Phase 3B development/holdout D cases reproduced for seeds 42/43/44/97, including the three original-amplitude failures. The primary Phase 3C experiments use the original CAMB amplitude. The frozen two-domain 32³/64³ setting failed the unchanged 1% LI gate on fresh seed 613921 both early (1.265%) and through z=0 (1.625%). The matched-sampling serial trajectory gave 1.296% and 0.935%. Early acceptance cannot be decided by agreement with a failing serial reference. At late times the serial passes this gate and D fails. Across the two runs the maxima of shell-power errors were 0.0134% and 0.389%. See holdout.json for every synchronized epoch and inner-forces.json for owner force samples inside selected outer steps.

## What the serial energy audit measures

With scaled grid potential ψ and each grid's CIC weights S, differentiating W=(1/2a)〈δψ〉 with respect to positions differentiates the weights. The factor 1/2 cancels by symmetry of the periodic Green operator. The discrete spatial work defect per d ln a is 〈(sum ψ∇S + g)·dx/d ln a〉/a, averaged over both mesh registrations. Here g is the actual interpolated spectral force. We integrate this term with Simpson; independently we compute Δ(T+W)+trap(2T+W,d ln a), and trap−Simpson on the same samples. All three terms share the original integrated absolute-work denominator. The remaining term includes KDK trajectory error and unresolved quadrature of the defect, particularly at CIC cell crossings. It is not an exact decomposition into continuum physics and time error. Derivatives at a cell face use the chosen side of the CIC stencil. On a fixed off-face state the analytic and finite-difference work defects agree to 6.6e−12 absolute; the independent reconstruction reproduces the runtime force.

|Original-amplitude PM case|Signed LI|Spatial work|Diagnostic trap−Simpson|Remainder|
|---|---:|---:|---:|---:|
|Seed 43, 16³/32³, 16 steps|−1.481%|−1.501%|+0.016%|+0.004%|
|Same IC, 32 steps|−1.496%|−1.501%|+0.004%|+0.001%|
|Seed 97, 32³/64³, 20 steps|−1.191%|−1.208%|+0.010%|+0.007%|
|Same IC, 40 steps|−1.202%|−1.205%|+0.003%|+0.0003%|

For the controlled spatial sweep, positions and momenta derive from identical band-limited displacement modes; Fourier resampling changes particle sampling while keeping physical cutoff fixed. At fixed 16³ particles and 16 steps, meshes 32³/48³/64³ yield LI magnitudes 1.48/0.92/0.61%. At fixed mesh 32³, particle sides 16/24/32 give 1.48/36.16/1.32%. The non-monotonic sampling experiment includes grid/lattice registration effects; increasing particle count alone does not establish convergence. Changing only the cutoff index from 16 to 12 or 24 gives 0.67% or 9.94%, with a different resolved force law. One registration vs two vs eight gives +6.22%, −1.48%, −1.48%. On 119 fixed low Fourier modes direct particle summation separates window attenuation (6.46% relative L2) and sampling aliases (19.94% single origin; 9.04% phase-aligned two-origin density). This is a density diagnostic, not a claim that the production force averages these densities before solving. Independent scatter-only/gather-only planar controls are in assignment.json.

## Global–local controls and high frequencies

The six one-factor axes in sweep.json use the same full-amplitude 16³/32³ seed 43. Change the outer interval holding the fine timestep fixed; change the local timestep at fixed outer epochs; vary Gaussian scale, cutoff, buffer or domain count individually. Each outer endpoint evaluates regional and reference force at the identical owned positions and records boundary-bin errors. The fresh-snapshot comparison measures missing sources. A second diagnostic records the *actually used* short field and ghost trajectories at inner steps and compares to the reference at the merged instantaneous owner positions, adding an instantaneous long force for comparison. This isolates local-force consistency; it does not erase the separate long-kick timing error. In the holdout late run, peak sampled inner-step force error (normalized by reference RMS) was 8.01e−7. Good instantaneous forces did not ensure a passing integrated trajectory.

To isolate the timing of high frequencies, move only long-kernel modes with k ≥ 0.5 particle Nyquist into the short substeps, preserving the total kernel. This alternative is deliberately noncompact and uses full replicas. At fixed 64 fine steps through z=0 and 8/16/32 outer intervals, conventional final momentum RMS discrepancies vs fine serial were 4.57/1.21/0.248%. Routing those modes to the faster clock reduced the discrepancies to 3.71/0.930/0.188%. At eight outer intervals about 30% of reference force RMS is in that long-field high-frequency band at the final positions. The early weakly evolved interval shows little or adverse change. Thus these modes contribute to a late cadence limit, but moving them does not resolve all time-splitting error. Compare trajectories and power along with LI: changing outer cadence also changes how often energy is sampled. The serial reference normally uses at least 32 fine steps. When that count does not align with the outer epochs, the harness uses the candidate fine grid (20 steps in the early holdout). The late holdout uses 64 steps in both paths.

## True local integration cost

Both the initial short kick and every short force after drift use slab_field on the evolving owned+ghost array. Each interlacing origin recomputes the shortest cyclic cover of active base planes, then adds convolution and CIC padding; a large halo can still span the whole periodic box. The long solve remains global. Only owner rows are committed, sorted by ID. The synthetic bulk-velocity fixture migrated 512/1024/2048 owners in 2/4/8 domains with complete identity and mass recovery.

|32³ particles / 64³ mesh, 8 fine steps|Full FFT per slab: s / MiB|Regional FFT: s / MiB|Largest x workspace|Particle payload MB|Ghost copies|
|---|---:|---:|---:|---:|---:|
|2 domains|2.95 / 257|3.68 / 284|64|23.06|98,122|
|4 domains|4.39 / 271|9.24 / 256|61|29.34|196,282|
|8 domains|6.13 / 259|10.66 / 293|53|41.94|393,216|

Numerical agreement was ≤1.43e−14 in x and ≤1.53e−16 in p at all compared endpoints. Timings cover the actual sequential region loops and retain four snapshots for verification; peak RSS is the whole fresh process including imports, global kernels and those snapshots. Per-configuration measurements are single runs on one host; concurrent experiments can affect their times. Serialized particle payload estimates count 64 bytes per sent owned/ghost and returned owner; no WAN transport, grid preloading, packet overhead or parallel speedup is measured. Global and local impulse arrays remain resident; smaller slab work arrays do not guarantee smaller process RSS. Increasing domains with a fixed physical buffer increases ghost duplication.

## Independent physical references and limitations

D's planar EdS growing displacement differed by 0.535% after doubling a. In the fixed dense Gaussian cloud, direct reciprocal-space periodic gravity with softening s=1 Mpc/h gave 10.35% force discrepancy for D and 0.548% for C. Applying a quintic force window in the last 20% of C's pair cutoff reduced the pathological fundamental-mode relative error from 375.16 to 0.0622 (6.22%); the cloud discrepancy became 0.555%. This limited force test does not qualify C for production. The smoother pair law changes the physical force near the cutoff.

For a full-amplitude evolved seed-43 cloud at z=0 (16³/32³), peak CIC densities were 114.24 and 113.69 times mean for serial and regional D; raw density correlation was 0.999989. Direct periodic Fourier gravity on eight dense tracers using **s=2 Mpc/h** differs from both full-source D and PM by 84.46% RMS. Increasing direct summation bandwidth from ±18 to ±22 modes changed the benchmark by 5.9e−8. This comparison measures both filter mismatch and mesh error, not PM error against its own discrete kernel. The PM target has an interlaced CIC window, hard particle cutoff and no equivalent single Gaussian softening. Neither the cloud sample nor high density correlation certifies nonlinear halo physics.

## Artifacts and execution

Use the repository Python environment. Execute tests.convergence_audit, tests.convergence_assignment, tests.convergence_reference, tests.convergence_workspace, tests.convergence_inner and tests.convergence_nonlinear as Python modules. Run tests.convergence_d separately with sweep, frequency, late-frequency and holdout arguments. Render figures with tests.convergence_plots. Raw rows include failed results. Standard serial regression output is in serial-regression.txt. For the experimental loop, distributed.global_local_run accepts --kernel D --local-domains 2 --split-scale 2 --cutoff 8 --buffer 12 --inner-steps 2 with an input checkpoint and empty output destination.

Figures: pm-audit.png (spatial/time budget); sync.png (cadence and power); accuracy-bytes.png (trajectory error vs projected payload); workspaces.png (whole-loop cost). Production approval remains withheld.
