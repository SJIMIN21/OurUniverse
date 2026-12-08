"""Compare cached and uncached coordinators, including cache invalidation."""
from pathlib import Path
import numpy as np
from distributed.local import Coordinator
from distributed.reuse import EndpointFields
from engine.storage import load


def main():
    state,c,_,grid=load(Path('results/phase-2a/run/initial.h5'))
    runs=[]
    for cached in (False,True):
        s=state
        pm=Coordinator(c)
        if cached:
            pm.fields=EndpointFields(pm.fields)
        try:
            path=[]
            for a in grid[1:4]:
                s=pm.advance(s,a)
                path.append(s)
            runs.append(path)
            if cached:
                assert pm.fields.hits==2
                changed=s.subset(np.arange(len(s.ids)))
                changed.x[0,0]=(changed.x[0,0]+.25)%c.box
                pm.advance(changed,grid[4])
                assert pm.fields.hits==2
        finally:
            pm.close()
    for a,b in zip(*runs):
        assert np.array_equal(a.x,b.x) and np.array_equal(a.p,b.p)
    print('Three cached/uncached endpoint states bitwise equal; changed positions invalidate cache.')


if __name__=='__main__':
    main()
