"""Paired force timing and matched-target error on identical cosmological states."""
import argparse
import json
from pathlib import Path
from time import perf_counter,process_time
import numpy as np
from benchmarks.compare_external import read
from engine.conservative import Candidate
from engine.model import Config
from engine.mesh import force
from tests.conservative_reference import FourierReference


def measure(root,out):
    rows=[]
    for n in (16,32):
        c=Config(64,2*n,.315,n)
        gaussian=FourierReference(c)
        native=FourierReference(c,smoothing=0.)
        native.green*=np.prod(np.sinc(native.k*(c.box/c.mesh)/(2*np.pi))**4,axis=0)
        operators=dict(production=lambda x:force(x,c))
        for name,order in [('PCS-S',4),('TSC-S',3)]:
            operators[name]=Candidate(c,order,False).evaluate
        for step in (0,48,96):
            _,x,_,_,_=read(root/f'production-{n}'/f'snap-{step:03}.h5',False)
            target=gaussian.evaluate(x)[0]
            cic_target=native.evaluate(x)[0]
            trials={name:[] for name in operators}
            for repeat in range(5):
                for name in np.random.default_rng(42+repeat).permutation(list(operators)):
                    start,wall=process_time(),perf_counter()
                    result=operators[name](x)
                    trials[name].append((process_time()-start,perf_counter()-wall))
                    g=result if name=='production' else result[0]
                    ref=cic_target if name=='production' else target
                    if repeat==4:
                        cpu,elapsed=np.median(trials[name][1:],axis=0)
                        rows.append(dict(n=n,step=step,solver=name,force_cpu_s=cpu,force_wall_s=elapsed,
                            relative_rms=float(np.linalg.norm(g-ref)/np.linalg.norm(ref))))
    out.write_text(json.dumps(rows,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    measure(**vars(p.parse_args()))
