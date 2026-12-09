"""Time refinement of the serial matched solver, with sparse state retention."""
from pathlib import Path
from time import perf_counter
import sys
import numpy as np
from engine.initial import initial_state
from engine.model import Config,State,coefficient
from engine.treepm_research import TreePM
from benchmarks.audit_energy import measure

C=Config(96,48,.315,12)
OUT=Path('results/phase-3g')
CACHE=Path('/tmp/ou-phase3g-states')


def initial(c,seed):
    return initial_state(c,.02,seed,np.loadtxt('results/run/linear-z0.txt'))


def reference(seed,steps):
    CACHE.mkdir(exist_ok=True)
    s=initial(C,seed)
    op=TreePM(C,3,2.5,12.5,.2)
    samples=[]
    energies=[]
    start=perf_counter()
    g,w=op.evaluate(s.x)
    for i,b in enumerate(np.geomspace(.02,1,steps+1)):
        if i:
            mid=(s.a+b)/2
            half=s.p+coefficient(s.a,mid,2,C)*g
            x=(s.x+coefficient(s.a,b,3,C)*half)%C.box
            g,w=op.evaluate(x)
            s=State(x,half+coefficient(mid,b,2,C)*g,b,s.ids,s.mass,i)
        energies.append(dict(a=b,T=np.mean(s.p*s.p)*1.5/b**2,W=w/b))
        if i%(steps//8)==0:
            samples.append((s.x,s.p))
    np.savez(CACHE/f'{seed}-{steps}.npz',samples=samples,li=measure(energies)['legacy'],wall=perf_counter()-start)


if __name__=='__main__':
    reference(int(sys.argv[1]),int(sys.argv[2]))
