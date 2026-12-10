# Phase 3H · full-history cosmological validation

**PARTIAL PASS**. 8 of 14 preregistered runs passed all research gates; 14 have acceptance records. Production approval is withheld.

## Physical and performance results

Each 192 Mpc/h run evolved 13,824 particles on a 96³ mesh through 128 global intervals. The small weak-scaling control used 1,728 particles. All runs used full-amplitude CAMB/Zel’dovich initial conditions, compensated TSC, spline epsilon 0.2, split scale 2.5, cutoff 12.5, buffer 13.5 Mpc/h and eta 0.01. Peculiar velocities use 100p/a km/s. Separate IC file hashes and CAMB table bounds are recorded below. The historical synthetic fixtures remain in the same directory.

|L|Seed|Layout|Gate result|z=0 density r|RMS dx Mpc/h|RMS dv km/s|Worst boundary RMS %|Max normalized momentum drift|
|---:|---:|---|---|---:|---:|---:|---:|---:|
|96|316927|slab2|PASS|0.9993874|0.07403|98.46|0.109|2.53e-07|
|96|42|slab2|PASS|0.9999970|0.01019|21.76|0.139|1.06e-07|
|192|316927|slab2|PASS|0.9999757|0.01403|20.31|0.103|7.56e-09|
|192|316927|slab4|PASS|0.9999764|0.01393|20.25|0.104|2.04e-08|
|192|316927|slab8|PASS|0.9999774|0.01435|20.36|0.103|1.72e-07|
|192|316927|brick4|PASS|0.9999557|0.01722|30.23|0.103|1.1e-07|
|192|316927|brick8|PASS|0.9999548|0.01743|30.47|0.104|2.6e-07|
|192|316927|weak16|PASS|0.9999348|0.0196|34.33|0.104|6.8e-07|
|192|42|slab2|density|0.9987219|0.09023|130.8|0.102|1e-07|
|192|42|slab4|density|0.9980398|0.08917|125|0.102|1.05e-07|
|192|42|slab8|density|0.9971998|0.08997|130|0.0996|6.4e-08|
|192|42|brick4|density|0.9979986|0.09053|127.4|0.0998|1.32e-07|
|192|42|brick8|density|0.9986235|0.08536|128.7|0.0995|2.5e-07|
|192|42|weak16|density|0.9986440|0.08514|128.5|0.0996|2.67e-07|

|L|Seed|Layout|Ghost/owner|Peak sampled tile RSS MiB|Mean pairs per worker per interval|Coordinator s|Max imbalance|Payload MB|Measured wall s|Ideal s|Strong efficiency¹|
|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|96|316927|slab2|0.515|76.6|76399|2.3|1.31|41.9|13.3|5.2|1.000|
|96|42|slab2|0.518|77.5|67549|5.2|1.23|41.9|21.0|9.5|1.000|
|192|316927|slab2|0.258|115.4|499906|31.0|1.45|295.0|114.5|53.1|1.000|
|192|316927|slab4|0.519|96.5|297313|25.9|1.74|335.7|113.6|38.3|0.694|
|192|316927|slab8|1.039|86.5|190101|24.9|2.85|416.5|132.1|33.1|0.401|
|192|316927|brick4|0.583|93.7|297253|25.0|1.92|345.6|118.9|38.3|0.693|
|192|316927|brick8|0.996|86.1|177584|25.0|2.58|410.0|147.2|33.9|0.391|
|192|316927|weak16|1.411|81.7|103482|24.8|2.85|474.5|149.1|30.0|0.221|
|192|42|slab2|0.260|131.7|590004|25.0|1.58|295.2|109.9|49.5|unqualified|
|192|42|slab4|0.520|114.4|319284|35.0|2.40|335.8|146.7|53.9|unqualified|
|192|42|slab8|1.037|92.2|204160|32.9|2.68|416.3|166.9|45.8|unqualified|
|192|42|brick4|0.582|110.2|323312|32.0|2.36|345.4|157.9|53.6|unqualified|
|192|42|brick8|0.992|90.7|193306|33.5|2.95|409.3|183.6|46.7|unqualified|
|192|42|weak16|1.405|84.8|108739|33.8|3.93|473.6|190.0|42.5|unqualified|

¹ E(P)=2Tideal(2)/(P Tideal(P)). Tideal is the sum of the slowest worker per interval plus coordinator. Measured wall includes sequential execution, instrumentation, energy diagnostics and writing raw states. Pair counts include rejected trials. The model deducts diagnostic neighbor-count time from tile times. No workers crossed a network. Payload is modeled at 88 bytes per included input and 56 per returned owner. RSS measures fresh processes at three epochs, including interpreter overhead. Migration counts are changes of the canonical owner between adjacent global endpoints; intervening crossings that return to the original domain are unobservable.

## Physical range, independent ICs and reference convergence

- n12-seed316927 first refinement (convergence-2048): gates {'density': False, 'power': True, 'energy': True}, minimum density correlation 0.998887337.
- n12-seed316927: k range 0.032725–0.7854 h/Mpc, IC SHA-256 `c42640aa89fac8e4e2f739ecbae26436a822929a8ad2c4fd82d9032e3d0d12af`. convergence-4096, gates {'density': True, 'power': True, 'energy': True}; z=0 correlation 0.99968014, LI -0.0255% and -0.0216%.
- n12-seed42: k range 0.032725–0.7854 h/Mpc, IC SHA-256 `9f95126d838d28b2422d42337315e6a5dc080bc07e37aa0568b2c9baa45c9f10`. convergence-2048, gates {'density': True, 'power': True, 'energy': True}; z=0 correlation 0.99993868, LI -0.0454% and -0.0275%.
- n24-seed316927: k range 0.016362–0.7854 h/Mpc, IC SHA-256 `c7ac8eb9fd8dd5229097f05a534a7ec256ebedf40bd7aebd353698a071cacef4`. convergence-2048, gates {'density': True, 'power': True, 'energy': True}; z=0 correlation 0.99998815, LI -0.0412% and -0.0273%.
- n24-seed42 first refinement (convergence-2048): gates {'density': False, 'power': True, 'energy': True}, minimum density correlation 0.998988290.
- n24-seed42: k range 0.016362–0.7854 h/Mpc, IC SHA-256 `84ad4880dea08eeec57ed0ccf67fbf64b94782ef8c9257e1ee68ec1a7f204df8`. convergence-4096, gates {'density': True, 'power': True, 'energy': True}; z=0 correlation 0.99945131, LI -0.0265% and -0.0211%.

## Work reduction and weak scaling

- Seed 42: full-source short-force worker replay peaked at 145.8 MiB versus 131.7 MiB for the largest sampled 2-slab worker. These are upper observed samples of short-only tasks. The full-source worker allocated no global FFT.
- No accuracy-qualified reduction versus two slabs can be established for this seed from the observed runs.
- Weak scaling, seed 42: ideal E=Tsmall/Tlarge=0.223. Accuracy-qualified: False. Both layouts average 864 owners per worker; transverse faces become ghost boundaries in the larger run.
- Smallest modeled critical path for seed 42: weak16, coordinator fraction 79.7%. Qualification depends on the gate table above.
- Seed 316927: full-source short-force worker replay peaked at 130.5 MiB versus 115.4 MiB for the largest sampled 2-slab worker. These are upper observed samples of short-only tasks. The full-source worker allocated no global FFT.
- Among passed layouts, weak16 achieved the lowest busiest-worker compute time, 4.90 s versus 21.00 s with two slabs. Sampled RSS was 81.7 vs 115.4 MiB, and total payload was 474.5 vs 295.0 MB. Maximum worker history pair counts were 18,183,860 vs 65,809,480.
- Weak scaling, seed 316927: ideal E=Tsmall/Tlarge=0.173. Accuracy-qualified: True. Both layouts average 864 owners per worker; transverse faces become ghost boundaries in the larger run.
- Smallest modeled critical path for seed 316927: weak16, coordinator fraction 82.7%. Qualification depends on the gate table above.

## Momentum diagnostics

Every layout has a worst-interval four-condition short-force replay. A supplemental 16-condition replay of each large two-slab run varies cutoff (12.5/20 Mpc/h), sources (private/full), clock (private/union) and global updates (one/two). The initial membership and clocks are held fixed, and the midpoint belongs to all schedules. Signed conditional vector contrasts include every interaction order. These local controls cannot uniquely apportion integrated full-history drift. Pair truncation is symmetric for a full source and shared clock; it can still interact with missing ghosts or different trajectories.

Seed 42, interval 127 (0.9699–1). Norms of signed contrasts in mean canonical momentum:
- extended_cutoff: 5.04e-10
- full_sources: 3.2e-10
- union_clocks: 2.24e-07
- twice_global: 7.2e-11
- extended_cutoff+full_sources: 7.14e-10
- extended_cutoff+union_clocks: 3.21e-10
- extended_cutoff+twice_global: 7.16e-11
- full_sources+union_clocks: 4.49e-14
- full_sources+twice_global: 1.16e-13
- union_clocks+twice_global: 1.44e-10
- extended_cutoff+full_sources+union_clocks: 9.16e-15
- extended_cutoff+full_sources+twice_global: 2.43e-13
- extended_cutoff+union_clocks+twice_global: 1.43e-10
- full_sources+union_clocks+twice_global: 5.4e-15
- extended_cutoff+full_sources+union_clocks+twice_global: 9.03e-15

Seed 316927, interval 55 (0.10741–0.11075). Norms of signed contrasts in mean canonical momentum:
- extended_cutoff: 9.23e-10
- full_sources: 8.46e-10
- union_clocks: 4.04e-28
- twice_global: 4.88e-14
- extended_cutoff+full_sources: 1.85e-09
- extended_cutoff+union_clocks: 8.08e-28
- extended_cutoff+twice_global: 9.82e-14
- full_sources+union_clocks: 8.08e-28
- full_sources+twice_global: 9.76e-14
- union_clocks+twice_global: 0
- extended_cutoff+full_sources+union_clocks: 1.62e-27
- extended_cutoff+full_sources+twice_global: 1.96e-13
- extended_cutoff+union_clocks+twice_global: 0
- full_sources+union_clocks+twice_global: 0
- extended_cutoff+full_sources+union_clocks+twice_global: 0

## Comparison with Phase 3G

Phase 3G used 96 Mpc/h and 1,728 particles. Two slabs at 128 intervals passed both seeds with ghost/owner ≈0.52 and projected exchange ≈41.95 MB. The 13,824-particle geometry test in 3G used a tiled snapshot. Here, the large-box table reports actual full histories with independent long-wavelength modes. The realizations and timing conditions differ, so changes in error or speed cannot be attributed solely to box size. [Phase 3G report](../phase-3g/report.md)

## Reproduce

From the repository root with the versions in [environment.json](cosmological/environment.json). Start in a fresh external data directory; complete files can be reused by the campaign driver.
```bash
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
DATA="$HOME/OU-data/phase-3h"
.venv/bin/python -m tests.phase3h_campaign "$DATA"
.venv/bin/python -m tests.phase3h_report "$DATA" results/phase-3h/cosmological
```

[Raw metrics](cosmological/raw/) · [Scaling data](cosmological/scaling.json) · [Development density, P(k), momentum and boundary errors](cosmological/physics-42.png) · [Holdout figures](cosmological/physics-316927.png) · [Performance figures](cosmological/scaling.png) · [Distance-binned force errors](cosmological/boundary.png)

The historical synthetic report is preserved at commit 0a4b3ae. No large simulation arrays are stored in Git.
