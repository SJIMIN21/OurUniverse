"""Reconstruct the actual owned positions and actually applied short forces at inner steps."""
import json
import numpy as np
from engine.initial import initial_state
from engine.locality import Kernel
from engine.model import Config
from engine.regional import Regional
from engine.mesh import force
from tests.convergence_d import OUT,TABLE,rms


def run(end,steps):
    c=Config()
    s=initial_state(c,.02,613921,TABLE)
    t=np.geomspace(.02,end,steps+1)
    k=Kernel(c,'D',2.,8.)
    solver=Regional(k,2,12.)
    field=None
    rows=[]
    for i in range(0,steps,2):
        detailed=i in (0,steps//2,steps-2)
        records={}
        def record(a,ids,x,g):
            records.setdefault(float(a),[]).append((ids,x,g))
        s,field=solver.step(s,t[i:i+3],field,record if detailed else None)
        for a,pieces in records.items():
            ids=np.concatenate([p[0] for p in pieces])
            order=np.argsort(ids)
            assert np.array_equal(ids[order],s.ids)
            x=np.concatenate([p[1] for p in pieces])[order]
            short=np.concatenate([p[2] for p in pieces])[order]
            baseline=force(x,c)
            err=short+k.force(x,k.long)-baseline
            norm=rms(baseline)
            distance=np.minimum(x[:,0]%32,32-x[:,0]%32)
            rows.append(dict(a=a,rms=rms(err)/norm,peak=np.max(np.linalg.norm(err,axis=1))/norm,
                             bins=[rms(err[mask])/norm for mask in (distance<2,(distance>=2)&(distance<8),distance>=8)]))
    return rows


if __name__=='__main__':
    (OUT/'inner-forces.json').write_text(json.dumps(dict(early=run(.04,20),late=run(1.,64)),indent=2)+'\n')
