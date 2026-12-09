"""Follow-up temporal convergence with the same physically softened serial force."""
import json
import sys
from time import perf_counter
import numpy as np
from tests.treepm_matched import C,TABLE,OUT,initial_state,TreePM,evolution,PairRegions,measure,compare


def refine(seed):
    s=initial_state(C,.02,seed,TABLE)
    op=TreePM(C,3,2.5,12.5,.2)
    grid=np.geomspace(.02,1,2049)
    ref,li=evolution(s,grid,C,op)
    rows=[]
    for steps in (512,2048):
        t=np.geomspace(.02,1,steps+1)
        runner=PairRegions(op,2,12.5)
        field=None
        y=s
        samples=[]
        history=[]
        elapsed=0.
        for i in range(0,steps+1,2):
            history.append(dict(a=y.a,T=np.mean(y.p**2)*1.5/y.a**2,W=op.evaluate(y.x)[1]/y.a))
            if i%(steps//8)==0:
                samples.append(dict(a=y.a,**compare(y,ref[i*2048//steps],C)))
            if i<steps:
                start=perf_counter()
                y,field=runner.step(y,t[i:i+3],field)
                elapsed+=perf_counter()-start
        rows.append(dict(steps=steps,samples=samples,energy=measure(history),serial_2048_li=li,
            wall_compute_s=elapsed,projected_bytes=runner.bytes,global_solves=runner.solves,
            relative_momentum=np.linalg.norm((y.p-s.p).mean(axis=0))/np.sqrt(np.mean(np.sum(y.p**2,axis=1)))))
    (OUT/f'refined-{seed}.json').write_text(json.dumps(rows,indent=2)+'\n')


if __name__=='__main__':
    refine(int(sys.argv[1]))
