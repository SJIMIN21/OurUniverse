"""Check semantic rejection even when a malformed file has a valid digest."""
import json
import tempfile
from pathlib import Path

import h5py
import numpy as np

from engine.mesh import force, lattice_force, density
from engine.model import Config, State, grid_positions, merge
from engine.storage import save,load,checksum,canonical


def main():
    rng = np.random.default_rng(73)
    c = Config(1,16,.315,8)
    x = (grid_positions(8,1)+rng.normal(0,.01,(512,3)))%1
    st = State(x,rng.normal(size=x.shape),.1)
    for solver in (lattice_force,force):
        total = abs(solver(x,c).mean(axis=0)).max()
        self_force = abs(solver(x[:1],c)).max()
        mass = abs(density(x,c).sum()/len(x)-1)
        print(solver.__name__, "net mean acceleration, self-force, mass error",total,self_force,mass)
        assert max(total,self_force,mass)<1e-12
    a,b = st.subset(slice(None,None,2)),st.subset(slice(1,None,2))
    joined = merge([b,a],st.ids)
    for field in ('x','p','ids','mass'):
        np.testing.assert_array_equal(getattr(joined,field),getattr(st,field))
    for parts in ([a],[a,a]):
        try:
            merge(parts,st.ids)
        except ValueError:
            pass
        else:
            raise AssertionError('accepted invalid partition')
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/'test.h5'
        for case in ('digest','epoch','finite','ids','order','shape','dtype','range','mass','engine','config_hash'):
            save(path,st,c,0,np.array([.1,.2]))
            with h5py.File(path,'r+') as f:
                meta=json.loads(f.attrs['manifest'])
                if case in ('digest','finite','range'):
                    f['x'][0,0]={'digest':.4,'finite':np.nan,'range':1.}[case]
                elif case=='epoch':
                    meta['step']=1
                elif case=='ids':
                    f['ids'][0]=1
                elif case=='order':
                    f['ids'][:2]=[1,0]
                elif case=='mass':
                    f['mass'][0]=0
                elif case in ('shape','dtype'):
                    del f['p']
                    f['p']=np.zeros((512,2) if case=='shape' else (512,3),
                                    dtype=float if case=='shape' else 'f4')
                else:
                    meta[case]='unknown'
                if case!='digest':
                    f.attrs['manifest']=canonical(meta).decode()
                    f.attrs['state_hash']=checksum(meta,{key:f[key][:] for key in f})
            try:
                load(path)
            except ValueError:
                continue
            raise AssertionError(f'accepted {case}')
    print('identity split/merge, missing and duplicate rejection, 11 malformed checkpoints PASS')


if __name__=='__main__':
    main()
