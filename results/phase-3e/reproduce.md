# Phase 3E reproduction and data access

Run from the repository root using the Phase 3D Python environment (NumPy, SciPy, Matplotlib, h5py, CAMB and FINUFFT). All output directories passed to the run commands must be new. The source tree and data directory are external to Git.

    export DATA="$HOME/OU-data/phase-3e"
    export PATH="$PWD/.venv/bin:$PATH"
    export OMP_NUM_THREADS=1
    mkdir -p "$DATA"
    for n in 16 32; do
      for s in production TSC-S PCS-S; do
        python -m benchmarks.external_pm "$DATA/$s-$n" "$n" "$((2*n))" "$s" 96 12
      done
    done
    python -m benchmarks.external_pm "$DATA/visual64" 64 128 TSC-S 96 3

## External engine

Obtain upstream GADGET-4 and check out commit c64a4a2dd3c95fc97f3c1efb4b7287599ea9ea4b. The upstream source is unmodified. The examples below use Apple Silicon Homebrew MPI, FFTW, GSL and HDF5. Keep the configuration and directory distinct for each mesh.

    git clone https://gitlab.mpcdf.mpg.de/vrs/gadget4.git /tmp/ou-phase3e-gadget4
    export SRC=/tmp/ou-phase3e-gadget4
    git -C "$SRC" checkout c64a4a2dd3c95fc97f3c1efb4b7287599ea9ea4b
    export SYSTYPE=Darwin
    for n in 16 32; do
      sed "s/PMGRID=32/PMGRID=$((2*n))/" benchmarks/gadget4/Config.sh > "$SRC/Native$n.sh"
      make -C "$SRC" -j8 CONFIG="Native$n.sh" EXEC="Native$n" BUILD_DIR="build-native$n" GSL_INCL=-I/opt/homebrew/include HDF5_INCL=-I/opt/homebrew/include FFTW_INCL=-I/opt/homebrew/include HWLOC_INCL=-I/opt/homebrew/include HDF5_LIBS='-L/opt/homebrew/lib -lhdf5 -lz'
      python benchmarks/gadget4/prepare.py "$DATA/production-$n/snap-000.h5" "$SRC" "$DATA/native$n"
      (cd "$DATA/native$n" && "$SRC/Native$n" param.txt >run.log 2>&1)
      python benchmarks/gadget4/time_run.py "$DATA/native$n" "$SRC/Native$n" "$DATA/timed$n"
      python -m benchmarks.compare_external "$DATA" results/phase-3e "$n"
    done
    python -m benchmarks.matched_mode "$DATA" "$SRC/Native16" results/phase-3e/matched-mode.json
    python -m benchmarks.force_cost "$DATA" results/phase-3e/force-cost.json
    python -m benchmarks.visual_check "$DATA/visual64" results/phase-3e/visual.png

The cached Ewald table is resolution independent for these builds. The timing runs copy it from the completed run. Upstream documents the TreePM settings and HDF5 units in the [GADGET-4 manual](https://wwwmpa.mpa-garching.mpg.de/gadget4/) and [snapshot conventions](https://wwwmpa.mpa-garching.mpg.de/gadget4/06_snapshotformat/).

## Visualization archive

Host path is /Users/jimin/OU-data/phase-3e/visual64.tar. An authorized user with SSH access can download it using the command below, substituting the host's actual reachable SSH name. No public hosting account or public URL has been provisioned.

    scp jimin@HOST:OU-data/phase-3e/visual64.tar .
    shasum -a 256 visual64.tar
    tar -xf visual64.tar
    python -m benchmarks.visual_check visual64 visual.png

Compare the archive checksum with visual64.tar.sha256. Compare the extracted manifest with visual-manifest.json. The manifest records scale factor, redshift, step, file size and SHA-256 for each snapshot. Each HDF5 file contains float64 x and p, persistent uint64 ids, equal particle mass in box-mass/N units, raw CIC shell-averaged P(k), bin counts and a mean-one line-of-sight density projection. Positions use Mpc/h, wavenumbers h/Mpc, and powers (Mpc/h)³. Files use the OU-reference/1 analysis schema.
