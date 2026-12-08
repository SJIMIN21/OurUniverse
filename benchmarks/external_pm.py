"""Run matched-phase PM trajectories and write standalone scientific snapshots."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import sys
from time import perf_counter

import h5py
import numpy as np
from engine.conservative import Candidate
from engine.initial import initial_state,linear_table
from engine.mesh import density,force,wavevectors
from engine.model import Config,State,coefficient
from tests.energy import potential


def snapshot(path,s,c,wa,solver):
    rho=density(s.x,c)
    delta=rho/rho.mean()-1
    pk=abs(np.fft.fftn(delta)/delta.size)**2*c.box**3
    k=np.sqrt(wavevectors(c)[0])
    shells=np.rint(k*c.box/(2*np.pi)).astype(int)
    keep=(k>0)&(k<=np.pi*c.particles/c.box)
    count=np.bincount(shells[keep])
    power=np.bincount(shells[keep],weights=pk[keep])[1:]/count[1:]
    centers=np.bincount(shells[keep],weights=k[keep])[1:]/count[1:]
    with h5py.File(path,'w') as f:
        f.attrs.update(schema='OU-reference/1',solver=solver,step=s.step,a=s.a,z=1/s.a-1,
                       box_mpc_h=c.box,mesh=c.mesh,omega_m=c.omega_m,h=.674,seed=42,
                       mass_unit='box mass / N',momentum_unit='(Mpc/h) H0',W=wa/s.a,
                       T=np.mean(np.sum(s.p*s.p,axis=1))/(2*s.a**2))
        for key,value in dict(x=s.x,p=s.p,ids=s.ids,mass=s.mass,projection=rho.mean(axis=2)/rho.mean(),
                              k=centers,power=power,mode_count=count[1:]).items():
            f.create_dataset(key,data=value,fletcher32=True)
    return dict(file=path.name,step=s.step,a=float(s.a),z=float(1/s.a-1),bytes=path.stat().st_size,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def run(out,n,m,name,steps,every):
    if steps%every:
        raise ValueError('cadence must divide steps')
    out.mkdir(parents=True,exist_ok=False)
    c=Config(64,m,.315,n)
    t=np.geomspace(.02,1,steps+1)
    st=initial_state(c,t[0],42,linear_table(c))
    compute=0.
    count=0
    solver=Candidate(c,3 if name=='TSC-S' else 4,False) if name!='production' else None
    def evaluate(x):
        nonlocal compute,count
        tic=perf_counter()
        if solver:
            g,w=solver.evaluate(x)
        else:
            g=force(x,c)
            w=None
        compute+=perf_counter()-tic
        count+=1
        return g,w
    entries=[]
    tic=perf_counter()
    for i,a in enumerate(t):
        if i:
            mid=(st.a+a)/2
            half=st.p+coefficient(st.a,mid,2,c)*g
            x=(st.x+coefficient(st.a,a,3,c)*half)%c.box
            x[x==c.box]=0.
            g,w=evaluate(x)
            st=State(x,half+coefficient(mid,a,2,c)*g,a,st.ids,st.mass,i)
        else:
            g,w=evaluate(st.x)
        if i%every==0:
            if w is None:
                w=.5*(potential(st.x,1,c)+potential(st.x-.5*c.box/c.mesh,1,c))
            entries.append(snapshot(out/f'snap-{i:03}.h5',st,c,w,name))
    result=dict(solver=name,n=n,mesh=m,steps=steps,snapshots=entries,force_calls=count,
                force_seconds=compute,wall_seconds=perf_counter()-tic,
                peak_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(2**20 if sys.platform=='darwin' else 1024))
    (out/'manifest.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('n',type=int)
    p.add_argument('mesh',type=int)
    p.add_argument('solver',choices=['production','TSC-S','PCS-S'])
    p.add_argument('steps',type=int)
    p.add_argument('every',type=int)
    args=p.parse_args()
    run(args.out,args.n,args.mesh,args.solver,args.steps,args.every)
