"""Measure short forces actually used inside isolated slab integrations."""
import json
import numpy as np
from time import perf_counter
from engine.regional import Regional
from tests.conservative_suite import Production
from tests.treepm_matched import C,TABLE,OUT,TreePM,PairRegions,Kernel,compare,initial_state,measure


def profile(seed):
    initial=initial_state(C,.02,seed,TABLE)
    rows=[]
    for name,width in [('TSC',6),('TSC',12.5),('TSC',16),('PCS',16),('D',16)]:
        if name=='D':
            k=Kernel(C,'D',2.5,12.5)
            runner=Regional(k,2,width)
            short=lambda x:k.force(x,k.short)
            force=lambda x:k.force(x,k.long)+short(x)
            potential=Production(C)
        else:
            k=TreePM(C,3 if name=='TSC' else 4,2.5,12.5,.2)
            runner=PairRegions(k,2,width)
            short=lambda x:k.pairs(x)[0]
            force=lambda x:k.evaluate(x)[0]
            potential=k
        s=initial
        grid=np.geomspace(.02,1,129)
        field=None
        max_rms=max_peak=max_boundary=compute=0.
        energies=[]
        def record(s):
            energies.append(dict(a=s.a,T=np.mean(s.p**2)*1.5/s.a**2,W=potential.evaluate(s.x)[1]/s.a))
        record(s)
        for i in range(0,128,2):
            frames={}
            def observe(a,ids,x,g):
                frames.setdefault(a,[]).append((ids,x.copy(),g.copy()))
            start=perf_counter()
            s,field=runner.step(s,grid[i:i+3],field,observe)
            compute+=perf_counter()-start
            record(s)
            for chunks in frames.values():
                ids,x,g=map(np.concatenate,zip(*chunks))
                ix=np.argsort(ids)
                np.testing.assert_array_equal(ids[ix],initial.ids)
                x=x[ix]
                diff=np.linalg.norm(g[ix]-short(x),axis=1)
                scale=np.linalg.norm(force(x))/np.sqrt(len(x))
                max_rms=max(max_rms,np.sqrt(np.mean(diff**2))/scale)
                max_peak=max(max_peak,diff.max()/scale)
                dist=abs((x[:,0]+16)%32-16)
                for lo,hi in [(0,2),(2,6),(6,17)]:
                    inside=(dist>=lo)&(dist<hi)
                    if inside.any():
                        max_boundary=max(max_boundary,np.sqrt(np.mean(diff[inside]**2))/scale)
        if name=='TSC' and width==16:
            default=s
        rows.append(dict(candidate=name,buffer=width,short_error_over_full_rms=max_rms,
            peak_over_full_rms=max_peak,boundary_over_full_rms=max_boundary,compute_seconds=compute,
            ghosts=runner.ghosts,bytes=runner.bytes,energy=measure(energies),
            vs_default=compare(s,default,C) if name in ('PCS','D') else None))
    (OUT/f'subcycles-{seed}.json').write_text(json.dumps(rows,indent=2)+'\n')


if __name__=='__main__':
    import sys
    profile(int(sys.argv[1]))
