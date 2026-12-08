import json
import sys
from pathlib import Path
import numpy as np
from engine.conservative import Candidate
from engine.model import Config,State,coefficient
from engine.initial import initial_state
from engine.mesh import force,density
from tests.energy import potential
from tests.kernel_locality import rms,shells,TABLE
from tests.conservative_reference import FourierReference

OUT=Path('results/phase-3d')
NAMES=['CIC-S','CIC-V','TSC-S','TSC-V','PCS-S','PCS-V']


def candidate(c,name):
    order={'CIC':2,'TSC':3,'PCS':4}[name[:3]]
    return Candidate(c,order,name[-1]=='V')


class Production:
    def __init__(self,c):
        self.c=c

    def evaluate(self,x):
        c=self.c
        return force(x,c),.5*(potential(x,1.,c)+potential(x-.5*c.box/c.mesh,1.,c))


def evolution(s,grid,c,solver):
    path=[s]
    g,wa=solver.evaluate(s.x)
    energies=[(.5*np.mean(np.sum(s.p*s.p,axis=1))/s.a**2,wa/s.a)]
    for end in grid[1:]:
        mid=(s.a+end)/2
        p=s.p+coefficient(s.a,mid,2,c)*g
        x=(s.x+coefficient(s.a,end,3,c)*p)%c.box
        x[x==c.box]=0
        g,wa=solver.evaluate(x)
        s=State(x,p+coefficient(mid,end,2,c)*g,end,s.ids,s.mass,s.step+1)
        path.append(s)
        energies.append((.5*np.mean(np.sum(s.p*s.p,axis=1))/s.a**2,wa/s.a))
    T,U=np.array(energies).T
    w=2*T+U
    t=np.log(grid)
    den=np.trapezoid(abs(w),t)
    return path,(T[-1]-T[0]+U[-1]-U[0]+np.trapezoid(w,t))/den


def measure(seed,n,m,end,steps,names):
    c=Config(64,m,.315,n)
    s=initial_state(c,.02,seed,TABLE)
    grid=np.geomspace(.02,end,steps+1)
    exact=FourierReference(c)
    truth,exact_li=evolution(s,grid,c,exact)
    samples=sorted(set((0,steps//4,steps//2,3*steps//4,steps)))
    fields={i:exact.evaluate(truth[i].x)[0] for i in samples}
    pk=[shells(y,c)[:n//4] for y in truth]
    rows=[]
    for name in names:
        solver=Production(c) if name=='production' else candidate(c,name)
        path,li=evolution(s,grid,c,solver)
        samples_force=[]
        for i in samples:
            ref=fields[i]
            diff=solver.evaluate(truth[i].x)[0]-ref
            samples_force.append([grid[i],rms(diff)/rms(ref),np.linalg.norm(diff,axis=1).max()/rms(ref)])
        mom=max(np.linalg.norm(np.mean(y.p-s.p,axis=0))/rms(y.p) for y in path)
        power=max(np.max(abs(shells(y,c)[:n//4]/pk[i]-1)) for i,y in enumerate(path))
        corr=min(np.corrcoef(density(path[i].x,c).ravel(),density(truth[i].x,c).ravel())[0,1] for i in range(len(path)))
        dx=path[-1].x-truth[-1].x
        dx-=c.box*np.rint(dx/c.box)
        checks=dict(energy=abs(li)<.01,momentum=mom<1e-6,force=max(f[1] for f in samples_force)<.01,
                    peak=max(f[2] for f in samples_force)<.05,power=power<.02,correlation=corr>.999)
        rows.append(dict(seed=seed,n=n,m=m,end=end,steps=steps,name=name,li=li,reference_li=exact_li,momentum=mom,
                    power=power,corr=corr,position_rms=rms(dx),forces=samples_force,
                    checks={k:bool(v) for k,v in checks.items()},passed=all(checks.values())))
    return rows


if __name__=='__main__':
    if sys.argv[1]=='development':
        rows=[]
        for seed in (42,43,44,97,613921):
            for end,steps in ((.04,16),(1.,64)):
                rows.extend(measure(seed,16,32,end,steps,NAMES+['production']))
                (OUT/'development.json').write_text(json.dumps(rows,indent=2)+'\n')
        def score(name):
            r=[v for v in rows if v['name']==name]
            return (-sum(v['passed'] for v in r),max(abs(v['li']) for v in r))
        winner=min(NAMES,key=score)
        (OUT/'selection.json').write_text(json.dumps(dict(winner=winner,scores={k:score(k) for k in NAMES}),indent=2)+'\n')
    else:
        winner=json.loads((OUT/'selection.json').read_text())['winner']
        rows=[]
        for end,steps in ((.04,20),(1.,64)):
            rows.extend(measure(804731,32,64,end,steps,[winner,'production']))
            (OUT/'holdout.json').write_text(json.dumps(rows,indent=2)+'\n')
