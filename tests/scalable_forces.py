"""Independent periodic reference at actual tile substeps in five outer intervals."""
from pathlib import Path
import sys
import json
import numpy as np
from scipy.spatial import cKDTree
from scipy.special import erfc,roots_legendre
from tests.conservative_reference import FourierReference
from tests.scalable_regions import counters,advance_regions,C,OUT,initial,TreePM


class Ewald:
    def __init__(self,c):
        self.c=c
        self.long=FourierReference(c,4.,cutoff=1.55)
        self.nodes,self.weights=roots_legendre(5)

    def integral(self,lo,hi,power):
        u=lo[:,None]+(hi-lo)[:,None]*(self.nodes+1)/2
        rho=np.where(u<.5,1-6*u*u+6*u**3,2*(1-u)**3)
        return 16*(hi-lo)*((rho*u**power)@self.weights)

    def force(self,x):
        c=self.c
        g=self.long.evaluate(x)[0]
        i,j=cKDTree(x%c.box,boxsize=c.box).query_pairs(34.,output_type='ndarray').T
        dx=x[j]-x[i]
        dx-=c.box*np.rint(dx/c.box)
        r=np.linalg.norm(dx,axis=1)
        u=r/8.
        mass=erfc(u)+2*u*np.exp(-u*u)/np.sqrt(np.pi)
        core=r<.56
        v=r[core]/.56
        mid=np.minimum(v,.5)
        mass[core]+=self.integral(0*v,mid,2)+self.integral(mid,v,2)-1.
        f=1.5*c.omega_m*(c.box/c.particles)**3/(4*np.pi)*dx*(mass/r**3)[:,None]
        return g+np.stack([np.bincount(i,weights=z,minlength=len(x))-np.bincount(j,weights=z,minlength=len(x)) for z in f.T],axis=1)


def audit(path):
    d=json.loads(path.read_text())
    seed,outer,eta,buffer=[d[k] for k in ('seed','outer','eta','buffer')]
    ref=Ewald(C)
    s=initial(C,seed)
    pmean=s.p.mean(axis=0)
    op=TreePM(C,3,2.5,12.5,.2)
    long=op.pm.evaluate(s.x)[0]
    stat=counters()
    rows=[]
    max_momentum=0.
    for i,b in enumerate(np.geomspace(.02,1,outer+1)[1:]):
        old=s
        frames={}
        def observe(j,ids):
            frames[j]=(ids,[(old.a,old.x[ids],None)])
            def store(a,x,g):
                frames[j][1].append((a,x,g))
            return store
        sample=i in (0,outer//4,outer//2,3*outer//4,outer-1)
        s,long,_=advance_regions(op,s,b,long,2,buffer,eta,stat,observe if sample else None)
        max_momentum=max(max_momentum,np.linalg.norm(s.p.mean(axis=0)-pmean)/np.sqrt(np.mean(np.sum(s.p**2,axis=1))))
        if not sample:
            continue
        # Use common substep endpoints only: all owners then have actual positions.
        epochs=set.intersection(*[{f[0] for f in fs[1:]} for _,fs in frames.values()])
        for a in sorted(epochs):
            x=np.empty_like(s.x)
            short=np.empty_like(x)
            for ids,fs in frames.values():
                _,x[ids],short[ids]=next(frame for frame in fs if frame[0]==a)
            target=ref.force(x)
            combined=op.pm.evaluate(x)[0]+short
            delta=np.linalg.norm(combined-target,axis=1)
            scale=np.sqrt(np.mean(np.sum(target**2,axis=1)))
            dist=abs((x[:,0]+C.box/4)%(C.box/2)-C.box/4)
            bins=[delta[(dist>=lo)&(dist<hi)] for lo,hi in ((0,2),(2,6),(6,C.box))]
            rows.append(dict(a=a,rms=np.sqrt(np.mean(delta**2))/scale,peak=delta.max()/scale,
                             boundary=max(np.sqrt(np.mean(z*z))/scale for z in bins if len(z))))
    (OUT/path.name.replace('region-','physical-')).write_text(json.dumps(dict(rows=rows,max_momentum=max_momentum),indent=2)+'\n')


if __name__=='__main__':
    audit(Path(sys.argv[1]))
