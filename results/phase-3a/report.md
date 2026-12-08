# Phase 3A · global–local gravity

The serial interlaced PM engine remains the numerical reference. This is a two-slab algorithm experiment on one host. Slabs are advanced sequentially in separate private workspaces; within an outer interval neither reads the other's evolving state. No Phase 3A WAN benchmark was performed.

## Kernel and integrator

Use the measured vector impulse response of the existing periodic, band-limited PM solver. Apply exp(−k²rₛ²) to each spectral component to obtain the long field; the complementary multiplier yields the short field. Each field uses both CIC lattices and the global cosmological mean density. Apply the minimum-image radial cutoff to the **discrete mesh impulse**, before deposition/interpolation of particle forces. It is not a sharp particle separation cutoff. CIC broadens the particle-to-particle support. The hard particle Nyquist mask leaves oscillatory tails even though the Fourier split is Gaussian. Full-support reconstruction against the actual particle solver gives RMS 2.17e−14 and maximum 2.71e−14 in units of reference RMS force.

Apply an outer cosmological long half kick, inner short KDKs with the existing cosmological coefficients, and a final outer long half kick evaluated at the merged end positions. Cache the endpoint for the next interval. The short FFT convolution currently allocates a full periodic mesh in each slab for clarity. Owner membership is half-open in wrapped x; ghosts are unique per slab, copied from the synchronized state and advanced locally. Commit only owners, merge by global ID and rebuild membership at the next outer step. Ghosts near the outer buffer edge have incomplete sources, and their trajectories can transmit errors inward. Boundary crossings inside an interval keep the original owner until commit. A dedicated fixture transported particles across both the internal face and the periodic seam. This treatment has no general symplecticity or exact global momentum guarantee.

## Controlled experiment

32³ particles, 64³ mesh, L=64 Mpc/h, archived weak-field seed 42, a=0.02→0.04 over 20 fine steps. Cut, buffer, and inner steps per outer interval were varied independently around (8,12,2) at rₛ=2 Mpc/h. Full-support/full-buffer runs control for truncation and owner effects. Initial per-particle force errors are normalized by the global reference RMS. Boundary bins span [0,2), [2,8), [8,16] Mpc/h. Compare the merged states with the same fine-step serial run at every outer endpoint. Report the largest power mismatch in the first eight rounded shells, minimum raw CIC density correlation, maximum center-of-mass momentum drift normalized by RMS momentum, and Layzer–Irvine residual using the original serial potential as the target. Momentum and energy tests concern a common initial realization, not universal conservation identities for the approximate solver. Energy quadrature samples outer endpoints, so stride changes its sampling as well as the dynamics.

At rₛ=2 the impulse tail outside 8 Mpc/h is 19.86% in L2 norm. Without any domain cut, removing that tail causes 2.69% RMS particle force error. A wider buffer alone cannot recover those omitted interactions. At cutoff 16 with buffer 12 the near-interface RMS error reaches 179%, compared with 2.02% deep inside; the local solve lacks necessary sources. Correlation alone can remain near unity on the sparse common CIC lattice while forces or power fail.

## Synchronization and transport

The --reuse-fields option on both Phase 2 coordinators skips 19 redundant starting solves for 20 consecutive fine steps; a fresh run, changed input or a process restart recomputes the field. Cache lifetime is confined to one coordinator with fixed physics configuration. The exact cached PM reference uses 21 synchronized two-grid solves. Outer stride 2 uses 11 synchronized long solves and 10 owner merge intervals. The candidate's estimated 57.71 MB includes 64 bytes of x,p,ID,mass per owner/ghost sent and per owner returned, including repeated ghost copies. This model assumes the coordinator applies long kicks and prepositions the short kernel on workers. It excludes protocol, acknowledgements, preloading the kernel and retries. It is not comparable to measured Phase 2B payloads without a common transport implementation. Buffer 12 is large relative to a 32 Mpc/h slab width. The current FFT workspace and extensive ghost duplication make speedup uncertain.

## Reproduction

Run python -m tests.split_probe, tests.endpoint_fields, tests.global_local, tests.global_local_profiles and tests.global_local_candidate separately from the repository root. To evolve a new experimental snapshot use:

```sh
python -m distributed.global_local_run results/phase-2a/run/initial.h5 /tmp/ou-gl-trial --split-scale .25 --cutoff 8 --buffer 12 --inner-steps 2
```

Outputs are an experimental snapshot and its algorithm manifest. The measured parameter sweep is in measurements.json, global truncation and boundary profiles in force-profiles.json, and follow-up scales in candidate.json. Parameters explored after the original sweep are identified as follow-up measurements. This early linear interval does not establish accuracy for late-time halos, small-scale nonlinear power, fast boundary crossings, or heterogeneous hardware.

## Recommendation and independent check

For follow-up experiments use rₛ=0.25 Mpc/h, r_cut=8 Mpc/h, buffer=12 Mpc/h, two fine steps per outer interval. Reducing rₛ moves more resolved force into the long solve and makes the independent short component weaker. This candidate passed all gates on seed 42, but missed the unchanged energy criterion on a second realization. Use the cached original interlaced PM for accepted scientific output. There is currently no compact-domain setting demonstrated to pass both seeds.

|Quantity|Seed 42|Holdout seed 43|
|---|---:|---:|
|Initial force RMS error|0.421%|0.530%|
|Maximum force error / reference RMS|1.442%|1.516%|
|Worst interface-bin RMS|0.435%|0.532%|
|Maximum shell power error|0.374%|0.376%|
|Minimum density correlation|0.9999999983|0.9999999986|
|Normalized mean momentum drift|3.64e−8|1.24e−8|
|Layzer–Irvine residual|0.768%|1.066%|
|Serial residual on the same outer sampling grid|0.613%|0.678%|
|Owner migrations|1|9|

The two full-replication controls passed on seed 42. They check split/integrator correctness but duplicate the whole particle set and do not demonstrate locality. For the matched serial energy control run python -m tests.global_local_reference.
