"""Export an engine checkpoint for the portals' 3D viewer.

Reads a run.py checkpoint (state.h5, schema 1 or 2) and writes, without touching
the engine or the run directory:

    visualization/out/<run>/manifest.json
    visualization/out/<run>/lod<k>.pos.f32   float32 x,y,z in box units [0, 1), little-endian
    visualization/out/<run>/lod<k>.ids.u32   uint32 particle id of each row, little-endian

Each LOD is the first n rows of one fixed random permutation of particle ids,
so a smaller LOD is a uniform subsample and ids stay stable across exports.
Particle ids are the engine's immutable row-major lattice indices.

    python -m visualization.export_snapshot results/run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import h5py
from pathlib import Path

from engine.storage import load
from dataclasses import asdict
import numpy as np

FORMAT = "universe-viewer/1"
DEFAULT_LODS = (8_192, None)  # None = all particles


def export(run_dir: Path, out_root: Path, lods=DEFAULT_LODS, permutation_seed: int = 0) -> Path:
    path = run_dir / "state.h5"
    state, cfg, step, _ = load(path)
    config = asdict(cfg)
    a, x = state.a, state.x
    if int(state.ids.max()) > np.iinfo(np.uint32).max:
        raise ValueError("viewer v1 requires IDs representable as uint32")
    n = x.shape[0]
    side = round(n ** (1 / 3))
    if x.shape != (n, 3) or side ** 3 != n or side != config["particles"]:
        raise ValueError(f"unexpected positions shape {x.shape} for config {config}")
    if not np.all(np.isfinite(x)):
        raise ValueError("positions contain non-finite values")

    box = float(config["box"])
    unit = np.mod(x / box, 1.0).astype("<f4")
    unit[unit >= 1.0] = 0.0  # float32 rounding just below 1
    order = np.random.default_rng(permutation_seed).permutation(n).astype("<u4")

    out = out_root / run_dir.name
    out.mkdir(parents=True, exist_ok=True)
    counts = sorted({n if c is None else min(int(c), n) for c in lods})
    entries = []
    for level, count in enumerate(counts):
        rows = order[:count]
        pos, ids = f"lod{level}.pos.f32", f"lod{level}.ids.u32"
        unit[rows].tofile(out / pos)
        state.ids[rows].astype("<u4").tofile(out / ids)
        entries.append({"level": level, "particle_count": int(count), "positions": pos, "ids": ids})

    with h5py.File(path) as checkpoint:
        engine_version = (json.loads(checkpoint.attrs["manifest"])["engine"]
                          if checkpoint.attrs["schema"] == 2 else None)
    manifest = {
        "format": FORMAT,
        "source": "simulation_checkpoint",
        "run": run_dir.name,
        "step": step,
        "a": a,
        "box_mpc_h": box,
        "particles_per_side": side,
        "mesh": int(config["mesh"]),
        "engine_build": None,
        "engine_version": engine_version,
        "positions_sha256": hashlib.sha256(np.ascontiguousarray(x, dtype="<f8").tobytes()).hexdigest(),
        "lods": entries,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path, help="run directory containing state.h5, e.g. results/run")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "out")
    args = parser.parse_args()
    out = export(args.run, args.out)
    print(f"exported {args.run} -> {out}")


if __name__ == "__main__":
    main()
