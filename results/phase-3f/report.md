# Phase 3F · physically matched Global–Local gravity

**Decision: research-only.** The spline pair correction recovers the intended periodic force at sampled particle positions. The fixed regional configuration fails density and energy gates on both the development and reserved seeds. Its default 16 Mpc/h buffer duplicates the entire 64 Mpc/h box across two slabs. It does not justify a network implementation.

## Reproduction

Reran the review energy audit on both its original Git blob and the Phase 3E series. Reran all eight native-window integration cases locally with the archived CAMB spectrum. The largest absolute scientific-value differences from commit 064a46c were 4.45e-16 for energy and 3.78e-15 for the integration controls. Excluded wall time from equality checks. [Reproduction record](reproduction.json)

## Physical reference and implementation

The common target is equal-mass periodic Newtonian gravity with the GADGET-4 compact cubic spline, comoving Plummer-equivalent epsilon=0.2 Mpc/h and support 2.8 epsilon. Test 512 particles in a 64 Mpc/h box, 32³ PM mesh, original CAMB amplitude, z=49 through 0. This is a small algorithm test. The upstream source at c64a4a2 sets ForceSoftening=2.8 SofteningTable. In OU comoving units the pair prefactor is 1.5 Ωm L³/(4πN). Define M_h(r) as spline mass enclosed and M_G(r)=erf(u)−2u exp(−u²)/√π, u=r/(2s). Use the central pair correction proportional to (M_h−M_G) Δx/r³. The scalar short potential is shifted to vanish at cutoff; the force has a finite cutoff discontinuity. The cutoff and finite PM bandwidth introduce approximation error.

The reference evaluates all particle pairs within the minimum-image half-box sphere, integrates the spline by Gauss quadrature in the core, and evaluates the periodic Gaussian long force using independent nonuniform Fourier sums. Its split is 3.5 Mpc/h, with physical Fourier cutoff 1.55 h/Mpc. Varying the reference split to 4 Mpc/h checks the real/reciprocal truncations. The candidate uses s=2.5, pair cutoff 12.5 Mpc/h, compensated interlaced TSC or PCS, and mesh Nyquist cutoff. Pair enumeration is via a periodic neighbor index; this prototype evaluates pairs directly. The scalar potential and force were checked by directional differences on either side of the spline knots and cutoff. The complete periodic force and the accuracy of a time-integrated orbit are separate validation targets.

On identical final seed-42 reference positions, vector RMS errors were 0.00392% (TSC), 0.00372% (PCS) and 99.3% (D). Changing the reference split gave 1.44e-9 relative RMS. D reconstructs the native band-limited CIC response and therefore has a different intended force law. Its large discrepancy quantifies that physical difference. The ablations change just one long-field operation at fixed positions. Removing Gaussian smoothing changed TSC/PCS long forces by 231/232% RMS, removing assignment compensation by 5.48/7.11%, and restoring the particle-Nyquist cutoff by 16.0/16.0%. These percentages describe response changes relative to the baseline long force.

## External check

Executed the same official single-rank GADGET-4 TreePM binary as Phase 3E with identical IDs, positions, converted momenta, particle masses, periodic box and spline softening. GADGET uses its own mesh split (ASMTH=2 cells), tree opening and adaptive integrator. The shared physical softening fixes the target, while these numerical differences persist. Evaluating acceleration on GADGET's actual positions gave relative RMS differences from the periodic sum of 2.97% at z=49 and 0.0421% at z=0. The initial epoch deserves further force-accuracy investigation.

With 257 external snapshots the gauge-invariant LI residual divided by the integral of kinetic energy was +0.167%, compared with −3.12% using only nine. The historical normalized LI was +0.0129% at full cadence. Absolute historical LI of the full serial TSC trajectory fell from 28.55% (128 steps) to 0.0778% (512) and 0.0257% (2048). At 2048 steps the final density correlation with GADGET was 0.98737, with first-shell power ratio 1.0296. The 128-step independent reference trajectory itself has 8.67% historical LI on seed 42. Use it to assess equal-step behavior only; it is not converged orbit truth. Full external series and temporal refinement are in [external.json](external.json).

## Regional evolution

Freeze owner IDs and send the slab plus periodic ghosts at each outer interval. Apply a global half kick, advance local pair KDK substeps on the private arrays, retain owner results, merge by ID, and apply the endpoint global kick. Each shared endpoint reuses the long force. Crossing tests cover both the periodic seam and the internal slab boundary. Regional forces can violate action–reaction if different ghost trajectories contribute to opposite owners. The experiment measures that effect. No symplectic guarantee follows from domain splitting.

|Seed|Default density correlation¹|Historical LI|Inner-shell power gate|Overall|
|---|---:|---:|---|---|
|42|0.97023|+29.60%|Pass|Fail|
|738251 (reserved)|0.95815|+36.66%|Fail|Fail|

¹ Against the independent 128-step trajectory. The default has 128 local steps, two substeps per global interval and a 16 Mpc/h buffer. Both seeds pass sampled instantaneous force, boundary, momentum and identity checks. The holdout remained at its prespecified operating point.

With 128 local steps and buffer 16, strides 1/2/4 gave 129/65/33 long solves, 12/6/3 MiB projected exchange, and final density correlations 1.0000/0.98545/0.95677 against the equal-step serial TSC trajectory. With fixed global cadence, doubling local resolution from 128 to 256 steps reduced historical LI from +29.60% to +1.86%. The retained payload model counts 64 bytes per included particle and returned owner per interval; it excludes transport, headers, retries and implementation-specific force broadcast costs. The independent short-force check reconstructs all owner positions after each private drift, before refreshing ghosts.

|Candidate|Buffer (Mpc/h)|Peak substep RMS error²|Projected bytes|Regional integration seconds³|
|---|---:|---:|---:|---:|
|TSC|6|34.89%|4,761,216|0.64|
|TSC|12.5|0.00842%|5,774,784|0.71|
|TSC|16|0|6,291,456|0.80|
|PCS|16|0|6,291,456|0.91|
|D|16|<1e-13%|6,291,456|2.72|

² Actual local short force minus full-box short force on the merged owner positions, normalized by full-force RMS. For buffer 6 the worst boundary bin reached 69.8%. ³ Single-host timings include observer copies and exclude comparison FFTs/energy diagnostics outside the timed step; they are not network measurements. See [subcycle measurements](subcycles-42.json), [development](seed-42.json), [holdout](seed-738251.json) and [comparison figure](comparison.png).

## Next experiment and work-unit boundary

Keep TSC plus spline correction as the first candidate for further testing. Concentrate on timestep selection for close encounters, the early GADGET force discrepancy, and an operating point with a materially smaller ghost fraction. Use more particles and slabs wide compared with the cutoff. A small box with fully duplicated slabs only establishes algorithmic equivalence at that buffer.

For a future regional work unit, bind the input state hash to the pair law/version, units, global field epoch, owner and ghost ID lists, cutoff, slab extent and complete KDK schedule. The coordinator supplies the initial global half kick, workers return owner position/momentum immediately before the endpoint kick, and the coordinator verifies disjoint coverage before computing that kick. Retry against the identical input, reject stale epochs, and record ghost coverage and boundary migration. Existing serial and distributed paths stay available while the research gates remain open.

## Reproduce locally

From the repository root, use the Phase 3E environment and the pinned GADGET checkout/binary. The review audit can be repeated by passing comparison-16.json to benchmarks.audit_energy; benchmarks.native_window_control writes the historical output path under results/phase-3e, so move the new result into results/phase-3f before running tests.treepm_reproduction. Run tests.treepm_contract, tests.treepm_matched with each seed, tests.treepm_subcycles with seed 42, benchmarks.treepm_gadget with a fresh external data directory and the pinned source directory, tests.treepm_external with that data directory, tests.treepm_refined with seed 42, and tests.treepm_figure. All are Python modules invoked with python -m. Use OMP_NUM_THREADS=1. The GADGET snapshot series can be regenerated outside Git.

### Time-refined same-solver regional control

Follow-up on seed 42, using the independent-region TSC scheme with buffer 12.5, two substeps per outer interval and a 2048-step full-box serial TSC trajectory as reference. At 512 local steps the final density correlation was 0.999984, positional RMS difference 0.00838 Mpc/h, historical LI −0.0801%, normalized momentum drift 6.33e-10 and projected traffic 23.10 MB. At 2048 local steps those values were 0.999999999997, 3.57e-6 Mpc/h, −0.0258%, 3.91e-11 and 92.41 MB. This measures the extra error of regional evolution for the same force law. The fixed holdout result and the external density discrepancy still apply. See [matched temporal refinement](refined-42.json).
