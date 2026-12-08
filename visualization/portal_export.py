"""Export engine checkpoints for the portals' 3D viewer.

Reads run.py checkpoints of state schema 1 or 2 (engine/storage.py) without
importing or modifying the engine, and writes:

    visualization/out/<run>/manifest.json
    visualization/out/<run>/<snapshot>/lod<k>.pos.f32   float32 x,y,z in box units [0, 1), little-endian
    visualization/out/<run>/<snapshot>/lod<k>.ids.u32   uint32 global particle id per row, little-endian

Which checkpoints are read, in step order:
    <run>/initial.h5       (initial conditions, if saved, e.g. results/phase-2a/run)
    <run>/snapshots/*.h5   (one file per saved output, if the engine writes them)
    <run>/state.h5         (the latest checkpoint)
Only files that exist are exported. Missing intermediate steps are NOT filled in.

Schema 1: ids are the row index (the engine's v1 convention), no state hash.
Schema 2: ids, mass and a SHA-256 state hash are stored; the hash is verified
          here with the same canonical rules as engine/storage.py before export.

With --engine-check, each checkpoint is also passed through the checked-out
engine's engine.storage.load() so its semantic checks (epoch, ID set, ranges,
config hash) apply too. Use it with an engine version that knows the schema.
Without it the exporter needs only h5py and NumPy.

Output directory name: the run path below results/, joined with "-"
(results/run -> run, results/phase-2a/run -> phase-2a-run).

Every LOD of every snapshot uses the same particle ids in the same order (a
fixed random permutation of the global id set), so the viewer can follow each
particle between snapshots and a smaller LOD is a uniform subsample.

    python -m visualization.portal_export results/run
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import h5py
import numpy as np

FORMAT = "universe-viewer/2"
DEFAULT_LODS = (8_192, 65_536, None)  # None = all particles


def _canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _state_hash(meta: dict, arrays: dict[str, np.ndarray]) -> str:
    """Mirror of engine/storage.py checksum() for schema 2 (read-only verification)."""
    digest = hashlib.sha256(_canonical(meta))
    for name, arr in sorted(arrays.items()):
        data = np.ascontiguousarray(arr, dtype=arr.dtype.newbyteorder("<"))
        digest.update(_canonical([name, data.dtype.str, data.shape]))
        digest.update(data.tobytes())
    return digest.hexdigest()


def read_checkpoint(path: Path) -> dict:
    """Return x, ids, step, a, config, schema and state_hash from a v1 or v2 checkpoint."""
    with h5py.File(path, "r") as f:
        schema = int(f.attrs["schema"])
        if schema == 1:
            config = json.loads(f.attrs["config"])
            x = f["x"][:]
            schedule = f["schedule"][:] if "schedule" in f else None
            ids = np.arange(len(x), dtype=np.uint64)
            out = dict(step=int(f.attrs["step"]), a=float(f.attrs["a"]), engine=None, state_hash=None)
        elif schema == 2:
            meta = json.loads(f.attrs["manifest"])
            arrays = {k: f[k][:] for k in ("x", "p", "ids", "mass", "schedule")}
            stored = f.attrs["state_hash"]
            stored = stored.decode() if isinstance(stored, bytes) else str(stored)
            if _state_hash(meta, arrays) != stored:
                raise ValueError(f"{path}: state hash mismatch")
            config, x, ids, schedule = meta["config"], arrays["x"], arrays["ids"], arrays["schedule"]
            out = dict(step=int(meta["step"]), a=float(meta["a"]), engine=meta.get("engine"), state_hash=stored)
        else:
            raise ValueError(f"{path}: unsupported checkpoint schema {schema}")
    n = len(x)
    if x.shape != (n, 3) or ids.shape != (n,) or not np.all(np.isfinite(x)):
        raise ValueError(f"{path}: malformed positions or ids")
    if np.any(ids[1:] <= ids[:-1]):
        raise ValueError(f"{path}: ids must be unique and ascending")
    if n and int(ids[-1]) >= 2**32:
        raise ValueError(f"{path}: ids exceed uint32; extend the viewer format first")
    return dict(out, schema=schema, config=config, x=x, ids=ids, schedule=schedule)


def checkpoints(run_dir: Path) -> list[Path]:
    files = [run_dir / "initial.h5"] if (run_dir / "initial.h5").exists() else []
    files += sorted((run_dir / "snapshots").glob("*.h5")) if (run_dir / "snapshots").is_dir() else []
    if (run_dir / "state.h5").exists():
        files.append(run_dir / "state.h5")
    return files


def _engine_validate(path: Path, enabled: bool) -> bool:
    """Run the checked-out engine's loader on the file (raises on any violation). Returns whether it ran."""
    if not enabled:
        return False
    from engine.storage import load  # noqa: PLC0415 - optional dependency
    load(path)
    return True


def run_name(run_dir: Path) -> str:
    parts = run_dir.resolve().parts
    if "results" in parts:
        rel = parts[len(parts) - 1 - parts[::-1].index("results") + 1:]
        if rel:
            return "-".join(rel)
    return run_dir.name


def export(run_dir: Path, out_root: Path, lods=DEFAULT_LODS, permutation_seed: int = 0, engine_check: bool = False) -> Path:
    files = checkpoints(run_dir)
    if not files:
        raise FileNotFoundError(f"no checkpoints in {run_dir}")
    states = sorted((read_checkpoint(p) | {"file": p, "engine_checked": _engine_validate(p, engine_check)} for p in files), key=lambda s: s["step"])
    unique = {}
    for s in states:  # the same step may appear in snapshots/ and state.h5: keep one
        unique.setdefault(s["step"], s)
    states = list(unique.values())

    first = states[0]
    config = first["config"]
    for s in states[1:]:
        if s["config"] != config or not np.array_equal(s["ids"], first["ids"]):
            raise ValueError(f"{s['file']}: config or particle id set differs from {first['file']}")
    ids = first["ids"]
    n = len(ids)
    box = float(config["box"])
    order = np.random.default_rng(permutation_seed).permutation(n)  # row order, shared by every snapshot
    counts = sorted({n if c is None else min(int(c), n) for c in lods})

    name_ = run_name(run_dir)
    out = out_root / name_
    out.mkdir(parents=True, exist_ok=True)
    snapshots = []
    for s in states:
        name = f"step-{s['step']:04d}"
        (out / name).mkdir(exist_ok=True)
        unit = np.mod(s["x"] / box, 1.0).astype("<f4")
        unit[unit >= 1.0] = 0.0  # float32 rounding just below 1
        entries = []
        for level, count in enumerate(counts):
            rows = order[:count]
            pos, idf = f"{name}/lod{level}.pos.f32", f"{name}/lod{level}.ids.u32"
            unit[rows].tofile(out / pos)
            ids[rows].astype("<u4").tofile(out / idf)
            entries.append({"level": level, "particle_count": int(count), "positions": pos, "ids": idf})
        snapshots.append({
            "id": name, "step": s["step"], "a": s["a"], "schema": s["schema"], "engine": s["engine"],
            "state_hash": s["state_hash"], "engine_checked": s["engine_checked"], "source": s["file"].name,
            "lods": entries,
        })

    manifest = {
        "format": FORMAT,
        "run": name_,
        "box_mpc_h": box,
        "particles_per_side": int(config["particles"]),
        "mesh": int(config["mesh"]),
        "omega_m": float(config["omega_m"]),
        "particle_count": n,
        # the integration grid the engine stored (scale factors, one per step boundary); null if absent
        "schedule": None if first["schedule"] is None else {
            "total_steps": len(first["schedule"]) - 1,
            "a_start": float(first["schedule"][0]),
            "a_end": float(first["schedule"][-1]),
        },
        "snapshots": snapshots,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path, help="run directory, e.g. results/run")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "out")
    parser.add_argument("--engine-check", action="store_true", help="also validate with engine.storage.load()")
    args = parser.parse_args()
    out = export(args.run.resolve(), args.out, engine_check=args.engine_check)
    m = json.loads((out / "manifest.json").read_text())
    steps = ", ".join(f"{s['step']} (v{s['schema']})" for s in m["snapshots"])
    print(f"exported {args.run} -> {out}: steps {steps}")


if __name__ == "__main__":
    main()
