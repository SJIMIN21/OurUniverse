"""All comparisons use the original IC amplitude and independent serial trajectories."""
import json
from pathlib import Path
import sys
from time import perf_counter
import numpy as np
from engine.initial import initial_state
from engine.locality import Kernel
from engine.regional import Regional,masks
from engine.model import Config
from engine.mesh import density,force,wavevectors
from tests.kernel_locality import TABLE,budget,reference,shells,rms

OUT=Path('results/phase-3c')


def experiment(seed=43,n=16,m=32,outer=4,inner=2,scale=4,cut=8,buf=12,domains=2,
               end=.04,local=True,reroute=False):
    c=Config(64,m,.315,n)
    s=initial_state(c,.02,seed,TABLE)
    t=np.geomspace(.02,end,outer*inner+1)
    # Matched finest serial trajectory for sweeps, identical to or finer than candidate.
    fine=max(32,outer*inner)
    if fine%outer:
        fine=outer*inner
    ref=reference(s,c,np.geomspace(.02,end,fine+1))[::fine//outer]
    k=Kernel(c,'D',scale,cut)
    k2,_=wavevectors(c)
    high=k2>=(.5*np.pi*n/c.box)**2
    high_field=k.long*high
    if reroute:
        # Noncompact diagnostic only: all sources, full periodic workspace.
        assert buf>=32 and not local
        k.long=k.long-high_field
        k.short=k.short+high_field
    reg=Regional(k,domains,buf,local)
    path=[s]
    f=None
    rows=[]
    kick0=s.p.mean(axis=0)
    tic=perf_counter()
    for i in range(outer+1):
        # Same positions for serial, unrestricted split, regional, and high-k probe.
        x=s.x
        base=force(x,c)
        norm=rms(base)
        long=k.force(x,k.long)
        g=long.copy()
        dist=(x[:,0]%(c.box/domains))
        dist=np.minimum(dist,c.box/domains-dist)
        for j in range(domains):
            own,inc=masks(x,c,j,domains,buf)
            if own.any():
                g[own]+=reg.short(x[inc])[own[inc]]
        diff=g-base
        bins=[rms(diff[mask])/norm for mask in (dist<2,(dist>=2)&(dist<8),dist>=8) if mask.any()]
        grid1=density(s.x,c)
        grid2=density(ref[i].x,c)
        displacement=s.x-ref[i].x
        displacement-=c.box*np.rint(displacement/c.box)
        rows.append(dict(a=s.a,force=rms(diff)/norm,peak=np.linalg.norm(diff,axis=1).max()/norm,
                         bin_max=max(bins),hf=rms(k.force(x,high_field))/norm,short=rms(k.force(x,k.short))/norm,
                         dx=rms(displacement),dp=rms(s.p-ref[i].p)/rms(ref[i].p),
                         power=np.max(abs(shells(s,c)[:n//4]/shells(ref[i],c)[:n//4]-1)),
                         corr=np.corrcoef(grid1.ravel(),grid2.ravel())[0,1],
                         momentum=np.linalg.norm(s.p.mean(axis=0)-kick0)/rms(s.p)))
        assert np.array_equal(s.ids,ref[i].ids) and np.array_equal(s.mass,ref[i].mass)
        if i<outer:
            s,f=reg.step(s,t[i*inner:(i+1)*inner+1],f)
            path.append(s)
    li,sim=budget(path,c)
    passed=(abs(li)<.01 and all(r['force']<.01 and r['peak']<.05 and r['bin_max']<.02 and
          r['power']<.02 and r['momentum']<1e-6 and r['corr']>.999 for r in rows))
    return dict(seed=seed,n=n,m=m,outer=outer,inner=inner,scale=scale,cut=cut,buf=buf,domains=domains,
                end=end,local=local,reroute=reroute,li=li,simpson=sim,serial_li=budget(ref,c)[0],
                rows=rows,passed=bool(passed),seconds=perf_counter()-tic,ghosts=reg.ghosts,
                migrations=reg.migrations,bytes=reg.bytes,max_planes=reg.max_planes)


def suite(name,cases):
    rows=[]
    for label,kw in cases:
        rows.append(dict(label=label,**experiment(**kw)))
        (OUT/(name+'.json')).write_text(json.dumps(rows,indent=2)+'\n')


if __name__=='__main__':
    if sys.argv[1]=='sweep':
        cases=[('base',{}),('sync-fast',dict(outer=8,inner=1)),('sync-slow',dict(outer=2,inner=4)),
               ('local-fine',dict(inner=4)),('local-coarse',dict(inner=1)),('scale',dict(scale=2)),
               ('cut',dict(cut=12)),('buffer',dict(buf=6)),('domains4',dict(domains=4)),('domains8',dict(domains=8))]
        suite('sweep',cases)
    elif sys.argv[1]=='frequency':
        suite('frequency',[(f'{o}-{flag}',dict(outer=o,inner=16//o,buf=32,local=False,reroute=flag))
                           for o in (2,4,8,16) for flag in (False,True)])
    elif sys.argv[1]=='late-frequency':
        suite('late-frequency',[(f'{o}-{flag}',dict(outer=o,inner=64//o,buf=32,local=False,reroute=flag,end=1.))
                                for o in (8,16,32) for flag in (False,True)])
    else:
        suite('holdout',[('early',dict(seed=613921,n=32,m=64,scale=2,outer=10,end=.04)),
                         ('late',dict(seed=613921,n=32,m=64,scale=2,outer=32,end=1.))])
