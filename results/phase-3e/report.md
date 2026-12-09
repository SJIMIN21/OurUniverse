# Phase 3E · external cosmological gravity benchmark

TSC-S remains the research reference for a Gaussian-smoothed force. PCS-S is a higher-accuracy alternative for that same force. The external benchmark measures the consequences of using those filters through nonlinear evolution. A closer match to native TreePM on small scales is sensitive to force resolution as well as numerical accuracy.

## Experiment

All four solvers evolve an equal-mass periodic 64 Mpc/h box from a=0.02 to 1. The matched groups have 16³ or 32³ particles and twice as many mesh cells per axis. Each group uses the same seed-42 CAMB/Zel'dovich realization, with h=0.674, Ωm=0.315, ΩΛ=0.685, Ωb=0.049, As=2.1×10⁻⁹, ns=0.965 and no massive neutrinos. All matter is collisionless. Across resolutions, CAMB random draws change; the two resolutions measure cost scaling and solver agreement within each group. They do not constitute matched-phase spatial convergence.

In OU units p=a² dx/d(H₀t). With x in Mpc/h, vpec=100p/a km/s. The GADGET-4 snapshot velocity is u=vpec/√a=100p/a^(3/2). We sort GADGET results by particle ID before every comparison. The HDF5 IC converter uses the upstream G and example's cgs units to set the physical mass from Ωm ρcrit L³/N. Native snapshots at the initial epoch independently check the forward and inverse conversion, masses and IDs. See [IC checks](ic-check.json).

The pinned official GADGET-4 TreePM build uses one MPI rank, ASMTH=2 cells, periodic spline-softened gravity, comoving Plummer-equivalent softening L/(40n), adaptive timesteps and a double-precision FFT. Production uses the interlaced CIC spectral gradient with particle-Nyquist cutoff. TSC-S and PCS-S share the same cutoff and exp(−4k²) Gaussian response with assignment-window compensation. GADGET's short-range tree restores short-scale force beyond its PM split. Its ASMTH does not represent the net smoothing in the OU candidates. Native OU runs use 96 geometric KDK steps with endpoint reuse. Output scale factors are logarithmically spaced at eighths of the log interval; the benchmark checks the recorded epochs.

## Matched response versus native structure

For three small axial plane waves at 16³, measure the sine coefficient of the acceleration at identical particle positions in all four engines. The continuum growing-mode coefficient is (3Ωm/2) times the displacement amplitude (0.025 Mpc/h). Apply exp(−4k²) to the measured native GADGET coefficient and exp(−4k²)/sinc⁴(kΔ/2) to the production coefficient. Compare with the same filtered continuum coefficient as TSC-S and PCS-S. This matches the leading response of the measured harmonic in postprocessing. Tree softening, particle-lattice and tree errors remain in GADGET's measured gain. This experiment covers three axial harmonics, not four identical nonlinear Hamiltonians.

At mode 3 (k=0.295 h/Mpc), signed gain errors were +3.15% for GADGET, −0.052% for production, −0.207% for TSC-S and −0.00099% for PCS-S. Full gains are in [matched-mode.json](matched-mode.json). A second experiment evaluates PM force on identical cosmological positions at steps 0, 48 and 96 against independent nonuniform Fourier sums. Production's physical target includes its principal CIC window; the two research solvers have the common Gaussian target. The [paired timing and errors](force-cost.json) include four timed evaluations per operator after warmup, with randomized order.

At 32³ on the z=0 production positions, TSC-S took 0.146 s per force with relative RMS error 4.69×10⁻⁵. PCS-S took 0.253 s with error 1.42×10⁻⁶. Here PCS-S reduced the error about 33-fold at 1.73× the force cost. These errors quantify discretization at fixed response. The native-run structural differences below include the filter itself.

## Scientific diagnostics

All four native trajectories use a common raw CIC density estimator, with no deconvolution or shot-noise subtraction. Shells use nearest integer |k|L/(2π); the fundamental shell includes face diagonals. Its measured growing power divided by D(a)² tests large-scale growth and includes nonlinear mode coupling at late epochs. Density correlation uses all 3D cells, displacement uses minimum-image ID-paired distances, and the projections integrate along axis 3. The final FoF counts use periodic linking length 0.2 mean separations and a 100-particle minimum. These small boxes and different softenings limit abundance inference.

Kinetic energy per unit mass uses mean(|p|²)/(2a²). OU potential energy uses the solver's own discrete grid energy. GADGET potential uses mean(snapshot Potential)/(2a×100²) following its native energy diagnostic. The native potential includes periodic background and self conventions; its absolute value can be positive. An additive constant in aW cancels from the integrated a(T+W) balance. The historical normalized residual uses trapezoidal quadrature of (2T+W) over ln(a) and the integral of its absolute value as denominator. Its normalization is sensitive to the potential convention. The nine-output quadrature is coarse. These diagnostics do not repeat the earlier Phase 1B gate or establish a new production acceptance threshold.

## Performance and limitations

Same Apple A18 Pro, 8 GB, CPU execution. Process peak RSS includes library initialization. OU trajectory wall time includes force calls, KDK, diagnostics and file output after CAMB initialization. GADGET process wall includes startup, cached Ewald-table loading, adaptive integration, output and shutdown. The CPU log separates tree and PM time; a tree call can act on a subset of particles. Multiple runs overlapped on the host. Total wall times are observations of these workloads; the paired force timings provide a more controlled TSC/PCS comparison.

The initial external build wrote a zero potential because OUTPUT_POTENTIAL alone only selected the output field. Both pilot runs were stopped and their energy samples excluded from the scientific tables. Final configurations additionally enable EVALPOTENTIAL, double precision output and FFT, and acceleration output. An initial plane-wave parameter file failed upstream's output-spacing check. The corrected short test limits the maximum timestep to 0.0004. The native benchmarks and plane-wave probe use different integration intervals.

The separate 64³/128³ TSC-S visualization used the original CAMB amplitude and 96 KDK steps. All 33 HDF5 files were reopened, hashed and checked for the same 262,144 distinct IDs from z=49 through 0. The complete archive is about 534 MiB. See the [manifest](visual-manifest.json), [density and power figure](visual.png) and [download and reproduction instructions](reproduce.md).

## Native z=0 results

|Particles|Solver|3D density correlation with GADGET|RMS displacement (Mpc/h)|Fundamental shell P / GADGET|
|---|---|---:|---:|---:|
|16³|Production CIC|0.8993|1.092|0.989|
|16³|TSC-S|0.5221|2.185|0.883|
|16³|PCS-S|0.5214|2.186|0.883|
|32³|Production CIC|0.8660|0.968|1.001|
|32³|TSC-S|0.4665|2.631|0.872|
|32³|PCS-S|0.4665|2.631|0.872|

At 32³ the final FoF counts above 100 particles were 12 for GADGET, 12 for production CIC and 4 each for TSC-S and PCS-S. The small counts and one realization give limited statistical power. TSC-S and PCS-S show almost the same native structural difference from TreePM despite their different matched-force errors. Retain TSC-S for research with the specified Gaussian kernel and PCS-S when discretization error takes priority. The production kernel remains the closest of the three to the measured native TreePM density fields.

Full evolution, momentum and energy series, final mass bins, timings and memory are recorded in [16³ diagnostics](comparison-16.json), [32³ diagnostics](comparison-32.json) and [performance.json](performance.json). Companion figures show [16³ evolution](diagnostics-16.png), [32³ evolution](diagnostics-32.png) and [32³ projections](projections-32.png).

An independent branch additionally measured the effect of changing the potential gauge and output cadence on the archived 16³ energies. Its late-time native-window control isolates the assignment change from the choice of Gaussian smoothing. Those checks complement the external comparison. See the [independent review](https://github.com/SJIMIN21/OurUniverse/tree/064a46c/results/phase-3e).
