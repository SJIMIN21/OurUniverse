"""Paired trajectories and independent Fourier/particle force probes."""
import json
import sys
from pathlib import Path
from time import perf_counter
import numpy as np
from scipy.integrate import simpson
from engine.global_local import Counts,outer_step,membership
from engine.locality import Kernel
from engine.model import Config,State,grid_positions
from engine.mesh import force,density
from engine.initial import initial_state
from engine.step import advance
from tests.energy import energies
from tests.distributed_pm import shells
from tests.global_local import rms

OUT=Path('results/phase-3b')
TABLE=np.loadtxt('results/run/linear-z0.txt')


def reference(s,c,grid):
    states=[s]
    for end in grid[1:]:
        states.append(advance(states[-1],end,c))
    return states


def budget(states,c):
    t=np.log([s.a for s in states])
    T,U=np.array([energies(s,c) for s in states]).T
    w=2*T+U
    den=np.trapezoid(abs(w),t)
    change=T[-1]+U[-1]-T[0]-U[0]
    return [(change+f)/den for f in (np.trapezoid(w,t),simpson(w,x=t))]


def measure(ref,c,grid,kind,cut,buf,stride):
    s=ref[0]
    k=Kernel(c,kind,2*c.box/c.mesh,cut)
    g=force(s.x,c)
    long=k.force(s.x,k.long)
    short=k.force(s.x,k.short)
    tiled=long.copy()
    times=[]
    ghost_errors=[]
    for tile in (0,1):
        own,inc=membership(s.x,c.box,tile,buf)
        tic=perf_counter()
        f=k.force(s.x[inc],k.short)
        times.append(perf_counter()-tic)
        tiled[own]+=f[own[inc]]
        ghosts=~own[inc]
        if ghosts.any():
            ghost_errors.append(rms((f-short[inc])[ghosts])/rms(g))
    err=tiled-g
    d=s.x[:,0]%(c.box/2)
    d=np.minimum(d,c.box/2-d)
    bands=[(0,2),(2,8),(8,c.box/4+.01)]
    bins=[rms(err[(d>=a)&(d<b)])/rms(g) for a,b in bands if np.any((d>=a)&(d<b))]
    counts=Counts()
    path=[s]
    field=None
    power=momentum=0.
    corr=1.
    tic=perf_counter()
    for i in range(0,len(grid)-1,stride):
        end=min(i+stride,len(grid)-1)
        s,field=outer_step(s,grid[i:end+1],k,buf,counts,field)
        assert np.array_equal(s.ids,ref[end].ids) and np.array_equal(s.mass,ref[end].mass)
        path.append(s)
        modes=c.particles//4
        power=max(power,np.max(abs(shells(s,c)[:modes]/shells(ref[end],c)[:modes]-1)))
        corr=min(corr,np.corrcoef(density(s.x,c).ravel(),density(ref[end].x,c).ravel())[0,1])
        momentum=max(momentum,np.linalg.norm((s.p-ref[0].p).mean(axis=0))/rms(s.p))
    elapsed=perf_counter()-tic
    dx=s.x-ref[-1].x
    dx-=c.box*np.rint(dx/c.box)
    rr=rms(err)/rms(g)
    mx=np.linalg.norm(err,axis=1).max()/rms(g)
    li,si=budget(path,c)
    return dict(kind=kind,cut=cut,buffer=buf,stride=stride,rms=rr,peak=mx,bins=bins,
                full_force_error=rms(long+short-g)/rms(g),ghost_force_error=max(ghost_errors,default=0.),
                short_fraction=rms(short)/rms(g),long_fraction=rms(long)/rms(g),energy=li,simpson=si,
                serial_energy=budget(ref[::stride],c)[0],power=power,corr=corr,momentum=momentum,
                position_rms=rms(dx),ghosts=counts.ghost_copies,migrations=counts.migrations,
                seconds=elapsed,short_call_seconds=sum(times),bytes=counts.particle_bytes,
                passed=bool(rr<.01 and mx<.05 and max(bins)<.02 and abs(li)<.01 and
                            power<.02 and corr>.999 and momentum<1e-6))


def trial(seed,amp=0.01,n=16,m=32,steps=8,end=.04):
    c=Config(64,m,.315,n)
    grid=np.geomspace(.02,end,steps+1)
    s=initial_state(c,grid[0],seed,TABLE*[1.,amp])
    return c,grid,reference(s,c,grid)


def save(name,data):
    (OUT/(name+'.json')).write_text(json.dumps(data,indent=2)+'\n')


def main():
    rows=[]
    for seed in (42,43,44):
        for amp in (.01,1.):
            c,grid,ref=trial(seed,amp)
            for kind in 'ABCD':
                row=measure(ref,c,grid,kind,12,16,2)
                rows.append(dict(seed=seed,amp=amp,**row))
            save('development',rows)
    score=lambda kind:(-sum(r['passed'] for r in rows if r['kind']==kind),
                       max(abs(r['energy']) for r in rows if r['kind']==kind))
    winner=min('ABCD',key=score)
    save('selection',dict(winner=winner,scores={k:score(k) for k in 'ABCD'}))
    extra=[]
    for label,kwargs in [('holdout-weak',{}),('holdout-original',dict(amp=1.)),
                         ('late',dict(amp=1.,steps=64,end=1.)),
                         ('fine-time',dict(steps=16)),('fine-mesh',dict(m=48)),
                         ('fine-particles',dict(n=24))]:
        c,grid,ref=trial(97,**kwargs)
        row=measure(ref,c,grid,winner,12,16,2)
        extra.append(dict(label=label,max_density_ratio=float(density(ref[-1].x,c).max()/((c.particles/c.mesh)**3)),**row))
        save('holdout',extra)


if __name__=='__main__':
    main()
