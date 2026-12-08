# Phase 3B · Gravity kernel locality

**Decision.** D is the research candidate. Continue to use the approved serial or remote PM for scientific production. D preserves full-domain PM exactly before time splitting by moving the discarded short-force complement into the long solve. Its long field therefore contains some short-wavelength power. It has finite short support, but does not guarantee that long kicks can be taken infrequently.

## Kernels and comparison conditions

A uses the existing particle-Nyquist hard mask, a Gaussian long multiplier and hard truncation of the measured short mesh impulse. The untruncated A control recovers the original PM. B replaces the mask with a cubic smoothstep from half the particle Nyquist to Nyquist. C keeps a Gaussian spectral long force and evaluates symmetric particle pairs inside the radius via a periodic neighbor tree. The short law is the difference of enclosed Gaussian mass fractions erf(u)−2u exp(−u²)/√π, with u=r/(2s), soft scale h/2 and split scale 2h. This is a TreePM-family force law with direct neighbor sums. D windows the residual mesh impulse with 1−10u³+15u⁴−6u⁵ for u=r/cut below one and zero beyond, then computes its exact global Fourier complement. All mesh forces use the original interlaced CIC convention.

Development used 16³ particles, mesh 32³, L=64 Mpc/h, 8 fine steps from a=.02 to .04, seeds 42/43/44 and z=0 input power multipliers .01 and 1. Cut 12, buffer 16, outer stride 2, split length 4 Mpc/h. Buffer 16 fully replicates the particle load for the two half-box slabs, isolating kernel choice. Using the preregistered ranking, A/B/C each passed 0/6 and D passed 4/6. Seed 97 was reserved for D after selection. Error bands, IDs, momentum, density correlation, spectra and timing are in each row of the JSON files; a single true/false summarizes the pre-existing joint gates. Force and boundary gates are evaluated at the initial epoch. Power, density and momentum are monitored at outer endpoints. Low-k power gates cover the inner half of particle Nyquist. Timing is single-host wall time and includes evolution diagnostics in the trajectory loop.

## Error attribution

The following are paired comparisons, not additive components of one error budget. LI is signed and is always computed against the original PM potential; for a changed kernel it includes changing the target potential as well as integrator error. The control tests cannot equate a new kernel's target-LI residual with its own Hamiltonian drift.

|Mechanism|Force observation|Energy observation|
|---|---|---|
|Fourier cutoff|Untruncated residual L2 fraction beyond 12 Mpc/h: 24.51% hard, 5.67% smooth, 8.52% mesh-Nyquist-only. The smooth taper also modifies resolved forces.|Full buffer, no truncation, stride one, seed 43: LI −0.513% hard, −19.56% smooth, +87.64% without the particle cutoff. Restoring high-k particle-lattice modes changes the evolution.|
|CIC scatter/gather|Independent planar one-harmonic experiment: force error 0.003% exact Fourier/Fourier, 14.10% CIC scatter only, 3.31% CIC gather only, 14.86% both.|Same experiment: LI +0.018%, +6.35%, −21.47%, −13.47%. This is a single-lattice manufactured control with fixed fractional offset, not an estimate for the full 3D run.|
|Truncation|With all sources present, cutting hard-mask residual at 12 changes force RMS from roundoff to 9.26%.|LI −0.513% → −39.29%.|
|Incomplete ghost sources|Only reduce buffer 16→6 at cut 12: 9.26% → 210.74% force RMS. D with buffer 6 has ghost position RMS error about 0.013 Mpc/h over its first outer interval.|For A, LI −39.29% → +170.51%. D also fails with a narrow halo.|
|Multiple time stepping|Full-buffer D, same initial force, stride 1→2: final momentum-array RMS difference to serial increases from roundoff to 0.0249%.|Identical diagnostic sample times: trapezoid −0.315% → −0.060%; Simpson −0.577% → −0.322%. Smaller residual here does not imply better trajectories.|
|Diagnostic quadrature|Identical stored states and forces.|Stride-two D: trapezoid −0.060% vs Simpson −0.322%. On stride-one states, simply halving sample frequency changes trapezoid −0.513% → −0.315%.|

## Physical force and accuracy

A plane wave on an offset particle lattice tests the analytic pre-shell-crossing force g=1.5 Ωm displacement in H0 units. The transfer uses the signed projection on the analytic longitudinal mode; full vector error also detects spurious components. A separate concentrated cloud uses 128 equal masses, eight targets and an independent direct periodic Fourier sum with Gaussian softening s=1 Mpc/h. Extending the reference from ±38 to ±44 modes per dimension changes it by 8.74e−9 relative RMS. Dense-cloud force errors A/B/C/D were **10.35%, 35.54%, 0.548%, 10.35%**. This reference intentionally states a physical smoothing scale; it is not an unsoftened point-force claim.

C's good dense-cloud result did not survive an ordered lattice: a shell of particle pairs sits exactly at r_cut=12; opposite tiny displacements toggle pairs with nonzero force discontinuously. Fundamental-mode relative force error was 375.16 (ratio, not percent), versus 0.067 and 0.057 for 11.99 and 12.01 Mpc/h. This diagnostic does not replace the failing case. B reduces distant tails while attenuating modes. D inherits the absolute force limitations of its target PM even when its agreement with that solver is at roundoff.

## Locality, memory and convergence

In the early weak 32³/64³ comparison, use D with rₛ=2 Mpc/h, cut=8 Mpc/h, buffer=12 Mpc/h, two fine steps per outer period. For seeds 42,43,97 short force RMS was 18.2%, 23.9%, 21.9% of reference RMS (not fractions of energy). LI magnitudes were 0.581%, 0.642%, 0.654%. Keep sufficient margin for both CIC stencils, particle displacement and contamination from ghost trajectories. There is no universal buffer-to-cut ratio. At coarse resolution a uniform momentum offset 0.25 produced 230 owner migrations; no lost or duplicate IDs. With buffer 6 the short-trajectory ghost displacement error remained about 0.013 Mpc/h and force gates failed. At buffer 16 the ghost trajectory matched the full replica. Small density/power changes can conceal large local force or momentum errors.

The padded slab convolution uses a true smaller FFT along x, with full periodic y/z. It places the signed finite-support kernel in the local circulant workspace and computes only interior target interpolations. For a core of w cells and radius R cells it uses at most min(M,w+2(ceil(R)+2)) × M² cells. On mesh 32³, width 4, cut=12 Mpc/h, measured traced peak allocation fell from 6.78 to 3.85 MB, while the two-lattice short-force call took roughly 6.6 vs 7.0 ms. Relative force discrepancy was 1.9e−14. Width 16 gave little memory reduction. These are three-call timings including packing, one host, not RSS. Kernel precomputation and its global storage are excluded. This benchmark still scans global input stencils; only the FFT workspace is slab-local. It is an operator feasibility test, not an end-to-end network speedup.

Resolution experiments using a common physical fundamental mode keep its phase, amplitude and physical split length fixed. At 16³/32³, 8/16/32 fine steps yielded 8.39%, 2.42%, 0.86% endpoint displacement errors relative to the analytic mode. At 16 steps changing the mesh alone to 48³ yielded 0.99%; increasing particles alone from 16³ to 24³ on that mesh yielded 5.21%. Spatial convergence is not monotone. The stochastic resolution sweep changes sampled IC modes when particle count changes and is provided separately.

## Holdout and reproduction

At 16³/32³ D passed seed 97 at weak amplitude. Original amplitude failed LI (1.368%); reaching a=1 failed LI (1.069%) with a serial peak density around 109× the mean. The late run is a finite-resolution stress case and does not qualify halo statistics or converged nonlinear structure. Partial-buffer original-amplitude controls also failed (see partial-holdout.json). The matched serial coarsely sampled LI itself can exceed 1% in some configurations. No production qualification follows from the selected early weak-field case.

Run the following modules from the repository root: tests.kernel_locality, tests.locality_controls, tests.locality_domains, tests.locality_attribution, tests.locality_confirm, tests.locality_plots. Scripts use the archived CAMB table; the existing venv supplies NumPy, SciPy and matplotlib. For an experimental run use distributed.global_local_run with --kernel D --split-scale 2 --cutoff 8 --buffer 12 --inner-steps 2 and the Phase 2A initial checkpoint. Figures: force-transfer.png and power-energy.png. Raw success/failure rows and quantitative controls are retained in this directory.

At the proposed 32³/64³ configuration, original-amplitude seed 97 gave LI magnitudes 1.127% at a=.04 and 1.326% at a=1 (matched serial 1.160% and 0.697%). Late maximum shell power discrepancy was 0.366%. Thus an early weak-field pass does not extend to the nominal-amplitude run.

Additional z=0 seed 44 test with a partial halo (tests.locality_late): the dense-force column compares to serial PM at identical positions in the top 5% of sampled densities. Absolute softened-force validation is separately recorded in crowded.json.

|Kernel|Dense force RMS difference|Max shell power error|LI magnitude|Joint pass|
|---|---:|---:|---:|---|
|A|3.388%|34.382%|38.429%|False|
|B|42.989%|15.442%|34.389%|False|
|C|94.069%|16.374%|1.443%|False|
|D|0.000%|0.123%|1.240%|False|
