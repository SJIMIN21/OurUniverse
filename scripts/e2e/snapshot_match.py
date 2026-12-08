"""Checks that what Explore plays is the engine's HDF5 data, snapshot by snapshot.

    python scripts/e2e/snapshot_match.py <run dir> [--api http://localhost:8000] [--sim ...] [--lod 1] [--out file.json]

For every saved snapshot: the API's particle positions (the arrays the viewer draws at saved steps) equal the HDF5
`x` / box for the same particle ids (to float32 rounding), the ids are the same set in the same order for every
snapshot, and the API's a / z equal the checkpoint manifest's a.
"""
import json
import sys
import urllib.request
from pathlib import Path

import h5py
import numpy as np


def arg(k, d):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


run = Path(sys.argv[1])
API = arg('--api', 'http://localhost:8000')
SIM = arg('--sim', 'sim_ref_visual-reference-64-run')
LOD = int(arg('--lod', '1'))
get = lambda u: urllib.request.urlopen(API + u).read()
snaps = json.loads(get(f'/v1/simulations/{SIM}/snapshots'))['items']
files = [run / 'initial.h5', *sorted((run / 'snapshots').glob('*.h5')), run / 'state.h5']
rows, first_ids = [], None
for s, f in zip(snaps, files):
    pos = np.frombuffer(get(f"/v1/snapshots/{s['snapshot_id']}/particles?lod={LOD}&field=positions"), dtype='<f4').reshape(-1, 3)
    ids = np.frombuffer(get(f"/v1/snapshots/{s['snapshot_id']}/particles?lod={LOD}&field=ids"), dtype='<u4')
    with h5py.File(f, 'r') as h:
        man = json.loads(h.attrs['manifest'])
        box = man['config']['box'] if 'box' in man.get('config', {}) else 64.0
        x = h['x'][:]
        hid = h['ids'][:]
    order = np.argsort(hid)
    ref = (x[order[ids]] / box) % 1.0  # row of each served id
    d = np.abs(pos - ref)
    d = np.minimum(d, 1 - d)
    first_ids = ids if first_ids is None else first_ids
    rows.append({'snapshot_id': s['snapshot_id'], 'file': f.name, 'step_api': s['step'], 'step_h5': man['step'],
                 'a_api': s['a'], 'a_h5': man['a'], 'z_api': s['z'], 'n': int(len(ids)),
                 'max_abs_pos_diff_box_units': float(d.max()), 'same_ids_as_first': bool(np.array_equal(ids, first_ids))})
ok = all(r['step_api'] == r['step_h5'] and abs(r['a_api'] - r['a_h5']) < 1e-12 and abs(r['z_api'] - (1 / r['a_h5'] - 1)) < 1e-9
         and r['max_abs_pos_diff_box_units'] < 1e-6 and r['same_ids_as_first'] for r in rows)
out = {'sim': SIM, 'lod': LOD, 'snapshots': len(rows), 'all_ok': ok,
       'worst_pos_diff_box_units': max(r['max_abs_pos_diff_box_units'] for r in rows), 'rows': rows}
if '--out' in sys.argv:
    Path(arg('--out', '')).write_text(json.dumps(out, indent=1))
print(json.dumps({k: v for k, v in out.items() if k != 'rows'}, indent=1))
sys.exit(0 if ok else 1)
