"""Format tests for visualization/export_snapshot.py (no physics, no engine import).

    python -m visualization.test_export_snapshot
"""
import json
import tempfile
from pathlib import Path

import h5py
import numpy as np

from visualization.export_snapshot import _canonical, _state_hash, export, read_checkpoint


def write_v1(path, x, step, a, side, box=64.0):
    with h5py.File(path, "w") as f:
        f.attrs.update(schema=1, config=json.dumps(dict(box=box, mesh=2 * side, omega_m=.315, particles=side)), step=step, a=a)
        f.create_dataset("x", data=x)
        f.create_dataset("p", data=np.zeros_like(x))
        f.create_dataset("schedule", data=np.geomspace(.02, 1, 11))


def write_v2(path, x, step, a, side, box=64.0, tamper=False):
    n = len(x)
    cfg = dict(box=box, mesh=2 * side, omega_m=.315, particles=side)
    meta = dict(schema=2, state_schema=2, config_schema=1, engine="pm-interlaced-cic-1", units="Mpc/h,H0^-1,equal-particle-mass",
                config=cfg, config_hash="unused-by-viewer", step=step, a=a)
    arrays = dict(x=x, p=np.zeros_like(x), ids=np.arange(n, dtype=np.uint64), mass=np.ones(n), schedule=np.geomspace(.02, 1, 11))
    digest = _state_hash(meta, arrays)
    if tamper:
        arrays["x"] = x + 1e-9
    with h5py.File(path, "w") as f:
        f.attrs.update(schema=2, manifest=_canonical(meta).decode(), state_hash=digest)
        for k, v in arrays.items():
            f.create_dataset(k, data=v)


def main():
    side, box = 8, 64.0
    n = side**3
    rng = np.random.default_rng(3)
    x0 = rng.uniform(0, box, (n, 3))
    x1 = (x0 + 5.0) % box
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        run = root / "results" / "r"
        (run / "snapshots").mkdir(parents=True)
        write_v2(run / "snapshots" / "state-005.h5", x0, 5, 0.1, side)
        write_v2(run / "state.h5", x1, 10, 1.0, side)
        out = export(run, root / "out", lods=(100, None))
        m = json.loads((out / "manifest.json").read_text())
        assert [s["step"] for s in m["snapshots"]] == [5, 10] and m["format"] == "universe-viewer/2"
        assert all(s["schema"] == 2 and len(s["state_hash"]) == 64 for s in m["snapshots"])
        a_ids = np.fromfile(out / m["snapshots"][0]["lods"][1]["ids"], "<u4")
        b_ids = np.fromfile(out / m["snapshots"][1]["lods"][1]["ids"], "<u4")
        assert np.array_equal(a_ids, b_ids) and sorted(a_ids) == list(range(n)), "same ids, same order across snapshots"
        a_pos = np.fromfile(out / m["snapshots"][0]["lods"][1]["positions"], "<f4").reshape(-1, 3)
        b_pos = np.fromfile(out / m["snapshots"][1]["lods"][1]["positions"], "<f4").reshape(-1, 3)
        np.testing.assert_allclose(a_pos, (x0[a_ids] / box), atol=1e-6)
        np.testing.assert_allclose(np.mod(b_pos - a_pos, 1), 5 / box, atol=1e-5)
        small = np.fromfile(out / m["snapshots"][0]["lods"][0]["ids"], "<u4")
        assert np.array_equal(small, a_ids[:100]), "smaller LOD is a prefix of the larger"

        write_v1(run / "state.h5", x1, 10, 1.0, side)
        (run / "snapshots" / "state-005.h5").unlink()
        s = read_checkpoint(run / "state.h5")
        assert s["schema"] == 1 and s["state_hash"] is None and np.array_equal(s["ids"], np.arange(n))

        write_v2(run / "state.h5", x1, 10, 1.0, side, tamper=True)
        try:
            read_checkpoint(run / "state.h5")
        except ValueError as e:
            assert "hash" in str(e)
        else:
            raise AssertionError("tampered checkpoint accepted")
    print("export_snapshot format tests: PASS (v1 ids, v2 hash verify + tamper reject, multi-snapshot id order, LOD prefix)")


if __name__ == "__main__":
    main()
