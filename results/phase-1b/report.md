# Phase 1B review

**Acceptance remains open.** The energy gate and checkpoint semantics gate failed. Engine source and main are outside this validation change.

## Numerical contract audit

The design names Mpc, Gyr and solar masses. The implementation uses Mpc/h and H₀⁻¹, with equal particle mass implicit in density normalization. At h=.674 these lengths convert to Mpc by dividing by .674. With H normalized by H₀ and p=a²dx/d(H₀t), the Poisson source coefficient 3Ωm/2 and the kick/drift factors a⁻²/E and a⁻³/E are consistent. The starting CAMB transfer shape includes radiation-era effects while the PM background uses matter+Λ. The archived input table has k in h/Mpc and z=0 total-matter P in (Mpc/h)³.

NumPy's forward FFT is unnormalized and the inverse divides by cell count. Multiplying the white-noise Fourier coefficients by sqrt(P/cell volume) yields the requested expectation of V|δₖ/Ncells|². The run's plotted power has CIC window and discreteness effects. The growth test compares the same modes to their own starting power times D², cancelling a static window without interpreting a single Gaussian realization as its ensemble mean. Normalization is separately checked over 1,024 seeds. The archived CAMB shape was used with P scaled by 0.01 for the early weak-field run. Nonlinear final power and a full trusted k band are unqualified.

## Measured effects and failures

The displacement sensitivity test keeps the fundamental mode and its analytic amplitude/phase fixed. At fixed mesh and cutoff, changing the particle side 16→24 makes the measured error larger, consistent with a change in lattice registration. At fixed particle side and cutoff, refining mesh 32→48 improves the measured mode. Changing cutoff alone has a small effect on this specific mode. The three time levels show second-order convergence toward a discretized solution. These comparisons do not establish monotonic spatial convergence or identify the dominant contribution to the earlier energy comparison.

The weak-field 32³/64³ Layzer–Irvine residual exceeds 1%. The energy-gradient probe isolates one source without changing the integrator. At fixed state, finite-differencing the mesh potential energy along the velocity direction disagrees with the signed work predicted by the executed force. CIC differentiation and CIC interpolation of a spectral gradient are distinct discrete operations. The mismatch persists when the finite-difference increment is reduced by 10× and shrinks with mesh refinement at fixed 32³ particle load and cutoff. The integrated residual also contains timestep/quadrature effects and can be sensitive to the absolute-work denominator. Its full decomposition remains open.

The existing 40+60 restart passes bitwise and truncation is rejected. HDF5 Fletcher32 covers dataset chunks, while a structurally valid checkpoint with inconsistent step/time is accepted. The loader also lacks explicit array shape, dtype, finite-value, ordering, physics version and provenance checks. Current row index stands in for ID and carries no identity across split, merge or reorder.

## Phase 2 entry plan

1. After approval, align documented units and encode them in a versioned state manifest. Define canonical float64 arrays, global IDs and canonical ordering, equal-mass semantics, background and cutoff, timestep index, schedule, engine/config hashes and initial-condition provenance. Hash canonical logical input and output arrays plus metadata. Validate step/a agreement, shapes, finite values, ID uniqueness and periodic range before accepting checkpoints.
2. Independently compare time refinement, force work, energy quadrature and mesh refinement on the same weak-field realization. Confirm a defensible energy diagnostic and rerun the original gates without changing their thresholds.
3. After Phase 1B acceptance, partition two local worker processes by immutable ID ranges. Workers output unnormalized CIC partial masses. Reduce in a fixed chunk order, normalize by global mean, solve the global FFT once per required field, and publish a versioned mesh. Workers interpolate and run kick/drift using the same broadcast coefficients. Repeat deposition at new positions before the terminal kick. Commit the frame only when both canonical chunks have passed validation.
4. Replay the same IC and schedule against the serial baseline. Compare per-ID x/p, mesh mass and power with declared numerical tolerances. Deliberately drop one worker, replay its input, check exactly one committed output per chunk, and resume from the latest accepted frame.

## Reproduction

Python 3.12.13 on macOS arm64. An isolated pip environment installed the six pinned direct dependencies in tests/phase1b-requirements.txt and passed pip check. The original requirements.txt lists CAMB and Matplotlib only and omits direct declarations for NumPy, SciPy, h5py and Pillow. Transitive versions are not locked.

Run from repository root:

```sh
python -m pip install -r tests/phase1b-requirements.txt
OMP_NUM_THREADS=1 python -m tests.phase1b
python -m tests.energy_gradient
python -m tests.validate
```

The acceptance command writes measurements.json and comparison.png and exits 1 when a gate fails.
