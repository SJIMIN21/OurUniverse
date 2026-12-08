from dataclasses import asdict
import json
import os
import tempfile
import h5py
from .model import Config, State


def save(path, state, config, step, schedule):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = tmp.name
    with h5py.File(name,'w') as f:
        f.attrs.update(schema=1, config=json.dumps(asdict(config)), step=step,
                       units='Mpc/h,H0^-1', ids='row-major immutable lattice index',
                       mass='equal, total mean density normalized', a=state.a)
        for key, value in [('x',state.x),('p',state.p),('schedule',schedule)]:
            f.create_dataset(key,data=value,fletcher32=True)
    os.replace(name,path)


def load(path):
    with h5py.File(path) as f:
        if f.attrs['schema'] != 1:
            raise ValueError('unsupported state version')
        return (State(f['x'][:],f['p'][:],f.attrs['a']), Config(**json.loads(f.attrs['config'])),
                int(f.attrs['step']), f['schedule'][:])
