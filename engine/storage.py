from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import tempfile

import h5py
import numpy as np
from .model import Config, State

ENGINE = 'pm-interlaced-cic-1'
UNITS = 'Mpc/h,H0^-1,equal-particle-mass'


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def metadata(state, config):
    cfg = asdict(config)
    return dict(schema=2, state_schema=2, config_schema=1, engine=ENGINE, units=UNITS,
                config=cfg, config_hash=hashlib.sha256(canonical(cfg)).hexdigest(),
                step=state.step, a=float(state.a))


def checksum(meta, arrays):
    digest = hashlib.sha256(canonical(meta))
    for name, arr in sorted(arrays.items()):
        data = np.ascontiguousarray(arr, dtype=arr.dtype.newbyteorder('<'))
        digest.update(canonical([name, data.dtype.str, data.shape]))
        digest.update(data.tobytes())
    return digest.hexdigest()


def validate(state, config, step, schedule):
    state.validate()
    if (schedule.ndim != 1 or schedule.dtype != np.float64 or not np.isfinite(schedule).all()
            or np.any(schedule <= 0) or np.any(np.diff(schedule) <= 0)
            or step != state.step or not 0 <= step < len(schedule) or schedule[step] != state.a):
        raise ValueError("checkpoint epoch and schedule disagree")
    if np.any(state.x < 0) or np.any(state.x >= config.box):
        raise ValueError("position outside periodic box")
    if not np.array_equal(state.ids, np.arange(config.particles**3,dtype=np.uint64)):
        raise ValueError("incomplete global particle set")


def save(path, state, config, step, schedule):
    validate(state, config, step, schedule)
    meta = metadata(state, config)
    arrays = dict(x=state.x, p=state.p, ids=state.ids, mass=state.mass, schedule=schedule)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        name = Path(tmp.name)
    try:
        with h5py.File(name,'w') as f:
            f.attrs.update(schema=2, manifest=canonical(meta).decode(), state_hash=checksum(meta,arrays))
            for key,value in arrays.items():
                f.create_dataset(key,data=value,fletcher32=True)
        os.replace(name,path)
    finally:
        name.unlink(missing_ok=True)


def load(path):
    with h5py.File(path) as f:
        schema = f.attrs['schema']
        if schema == 1:
            config = Config(**json.loads(f.attrs['config']))
            step = int(f.attrs['step'])
            state = State(f['x'][:],f['p'][:],f.attrs['a'],step=step)
            schedule = f['schedule'][:]
        elif schema == 2:
            meta = json.loads(f.attrs['manifest'])
            arrays = {key:f[key][:] for key in ('x','p','ids','mass','schedule')}
            if checksum(meta,arrays) != f.attrs['state_hash']:
                raise ValueError("checkpoint hash mismatch")
            config = Config(**meta['config'])
            step = meta['step']
            state = State(arrays['x'],arrays['p'],meta['a'],arrays['ids'],arrays['mass'],step)
            if canonical(meta) != canonical(metadata(state,config)):
                raise ValueError("incompatible checkpoint manifest")
            schedule = arrays['schedule']
        else:
            raise ValueError("unsupported checkpoint schema")
    validate(state,config,step,schedule)
    return state,config,step,schedule
