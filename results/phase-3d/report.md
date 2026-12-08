# Phase 3D · matched-band PM gravity candidates

**Recommendation.** Use TSC spectral gather (TSC-S) as a research reference for the explicitly specified softened force below. It met the joint trajectory limits in all ten development cases and both reserved holdout runs. PCS-S also passed all development trajectories and has lower force, grid-translation and orientation errors. The preregistered worst-energy tie-break selected TSC-S. The exact discrete-gradient variants improve the mathematical energy contract but none passed every development case. Production and remote code paths were not switched. Historical scientific outputs and the new target have different effective filters.

## Mathematical contract

Let h=L/M, μ=1/N (equal particle mass in box-mass units), x be comoving, p=a²dx/d(H₀t). Use the two lattices offset by (0,0,0) and (h/2,h/2,h/2). S_j(x) is a tensor product centered cardinal B-spline of order b: CIC b=2 (linear, 8 nodes), TSC b=3 (quadratic, 27 nodes), PCS b=4 (cubic, 64 nodes). The 1D spline is the b-fold convolution of the centered unit-width box; its derivative is taken in x, with factor 1/h. Assignment partition sums equal one. The CIC derivative has a jump on mesh planes and the code uses the right-cell derivative there.

For each lattice set δ_j=M³ μ Σᵢ S_j(xᵢ)−1. FFT uses NumPy's backward normalization. For k≠0, |k| strictly below πN^(1/3)/L:

    B_b(k) = ∏ sinc(k_d h / 2)^b,  sinc(u)=sin(u)/u
    G_b(k) = −(3Ωm/2) exp(−s²k²) / [k² B_b(k)²],   s=2 Mpc/h
    ψ = IFFT[G_b FFT(δ)].

Other modes are zero. Division by the analytic scatter/gather window gives all candidates the same principal continuum response; residual aliases and subcell phase dependence are measured, not equated. Nyquist derivatives vanish. The scaled specific mesh energy is aW = mean_lattice[½〈δψ〉_mesh]. Compare:

* S (spectral): gᵢ = mean_lattice[Σⱼ S_j(xᵢ) IFFT(−ik ψ̂)_j]. The common scatter/gather weights and odd symmetric derivative cancel internal pair forces.
* V (variational): gᵢ = −mean_lattice[Σⱼ ψⱼ ∇S_j(xᵢ)] = −μ⁻¹∂(aW)/∂xᵢ. The symmetric Green operator cancels the factor ½. The fixed mesh breaks continuous translation symmetry of the discrete energy; the summed derivative and single-particle self-force need not vanish.

KDK uses the existing ∫da/(a²H) and ∫da/(a³H) factors and recomputes endpoint forces. LI uses each candidate's own W and the historical trapezoidal denominator. A separate native-band control uses zero additional Gaussian smoothing and multiplies the compensated Green function by the production CIC window squared. The order-2 spectral force then reproduces production to 5.5e−16 relative RMS. With this fixed target and seed 97, CIC-S LI was −1.880%, TSC-S −0.0154%, PCS-S +0.0063%. These improvements persist without discarding additional modes.

## Verification and trade-offs

Use original CAMB amplitude, L=64 Mpc/h, interlaced periodic grids, a=.02→.04 and .02→1. Development used 16³/32³, 16 and 64 steps respectively. The reserved seed 804731 used 32³/64³, 20 and 64 steps. Independent type-1 nonuniform Fourier sums evaluate δ_k=μΣ exp(−ik·x); type-2 sums evaluate the physical Gaussian-softened force at particle locations. A separate direct complex-exponential sum checks the numerical reference on a dense 128-particle fixture. Same-wavevector and unbandlimited Gaussian cloud comparisons are separately reported in probes.json. The unchanged production operator has its own hard cutoff and effective CIC window, and its apparent error against the Gaussian target combines filter mismatch and discretization.

Forces are compared on identical reference positions at five epochs per run; x/p and density spectra use freely evolved trajectories. Momentum drift is normalized by the instantaneous RMS momentum. Shell-power and mesh correlation are monitored every step; power gates cover the inner half of particle Nyquist. Finite-difference checks use eight fixed perturbation directions and a centered offset 1e−5 Mpc/h on an off-knot cloud. S and V share the identical potential in each order.

|Candidate|Joint development passes / 10|Worst absolute LI|Worst normalized momentum drift|Directional force–gradient discrepancy|
|---|---:|---:|---:|---:|
|CIC-S|0|0.797%|9.37e−16|12.0%|
|CIC-V|0|0.243%|1.02e−3|3.54e−10 relative|
|TSC-S|10|0.218%|7.67e−16|0.744%|
|TSC-V|0|0.238%|4.84e−5|2.18e−10 relative|
|PCS-S|10|0.238%|8.92e−16|0.0736%|
|PCS-V|8|0.238%|1.68e−6|1.64e−10 relative|

Across 64 single-particle phases the largest scaled self-accelerations for CIC/TSC/PCS spectral gather were below 6e−17; variational values were 1.89e−2, 1.63e−4 and 5.31e−5 in native units. A subcell translation (0.13,0.42,0.67) Mpc/h changed TSC-S forces by 0.608% RMS vs TSC-V 1.19%, PCS-S 0.0548% vs PCS-V 0.0815%. Equal-|k| axial and oblique mode projections, additional translations, and all cloud results are in probes.json. At mode length 3, the TSC-S axial/oblique gains were 0.99711/0.99883, PCS-S 1.000013/0.999999. Variational forces have exactly zero spatial work defect against their own gradient by construction; the independent finite differences test this identity. At seed 43 the spectral spatial contributions to normalized LI were −0.499%, −0.0982% and +0.00155% for CIC/TSC/PCS; time and quadrature terms are listed separately in work-budget.json.

## Convergence and limits

For the smoothed EdS analytic test, T(k)=exp(−s²k²) changes the linear growing exponent to γ=(√(1+24T)−1)/4. Use the associated pure-mode initial momentum. At fixed physical cutoff, compare the same fundamental wavelength across particle/mesh resolutions. For TSC-S, at 16 fine steps and 16³ particles the final displacement RMS errors are approximately 0.010% (mesh 32³), 0.007% (48³), 0.004% (64³). In the full-amplitude native-window self-convergence control, TSC-S order is 1.9983. CIC-V gives order 1.21; discontinuous CIC gradients can degrade convergence across cell boundaries.

Separately, the selected candidate was run through the **unchanged historical acceptance thresholds**, including the original unfiltered EdS/ΛCDM growth and D² power targets. For the box-normalized fixture use the same s/L as the 64 Mpc/h run. TSC-S passed 9/9: EdS displacement growth 1.98384, maximum fundamental power-growth error 1.647%, LI 0.0995% and time order 1.99975. The original low-amplitude fixture is used only for legacy regression. Checkpoint and IC checks exercise the existing common components; the standalone candidate outputs a research snapshot, not a production restart file.

The independent holdout passed on the matched force law. Early/late absolute LI: 0.0579% / 0.2218%; max shell-power errors 0.0105% / 0.0297%. Peak-over-time RMS force error was 0.0298% in both windows, with maximum individual error 0.0796% of reference RMS; late momentum drift 7.48e−16. The same-step Fourier comparison isolates force discretization; time-refined-reference.json separately checks time resolution. This covers one high-resolution holdout and a finite softened band, not general halo or arbitrarily fine-scale accuracy.

## Run and inspect

Install tests/phase3d-requirements.txt for validation (FINUFFT 2.6.0 is validation-only). Run modules tests.conservative_suite development then tests.conservative_suite holdout; tests.conservative_probes, tests.conservative_controls, tests.conservative_budget, tests.conservative_convergence, tests.conservative_legacy, tests.conservative_refinement, tests.conservative_plots and tests.validate reproduce the separate diagnostics. All failed gates are retained in the JSON files. Figures: tradeoffs.png and convergence.png.

Example isolated entry point: python -m engine.conservative_run INPUT_CHECKPOINT NEW_DIRECTORY --order 3 --force spectral. Select variational to run the exact discrete gradient. The input must have remaining timesteps. The run records the force scheme, units and physical bandwidth beside the output snapshot.

Halving the independent reference timestep gives TSC-S maximum shell errors of 0.0102% (early) and 0.0377% (through z=0). Direct summation and FINUFFT matched the dense-cloud band-limited force to 2.73e−14 relative RMS. The unbandlimited Gaussian reference changes that physical target by 2.87% for the eight sampled cloud tracers.
