"""Phase 3H execution only. Run preflight and post-run verification separately.

Uses Phase 3G tile integration and Phase 3F force law unchanged. The 3D brick
partition is new; the slab cases preserve the Phase 3G geometry.
"""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter
import numpy as np
from scipy.spatial import cKDTree
from engine.initial import initial_state, linear_table
from engine.model import Config, State, coefficient, merge
from engine.treepm_research import TreePM
from research.scalable_regional import tile
from benchmarks.audit_energy import measure

A0 = .02
ETA = .01
BUFFER = 13.5
OUTER = 128
SEEDS = (42, 316927)
SHAPES = {'slab2': (2,1,1), 'slab4': (4,1,1), 'slab8': (8,1,1),
          'brick4': (2,2,1), 'brick8': (2,2,2), 'weak16': (4,2,2)}


def config(n):
    return Config(8.*n,4*n,.315,n)


def groups(x,c,shape,buffer=BUFFER):
    shape=np.asarray(shape)
    width=c.box/shape
    owner_index=np.floor(x/width).astype(int)%shape
    for index in np.ndindex(*shape):
        own=np.all(owner_index==index,axis=1)
        delta=(x-(np.asarray(index)+.5)*width+c.box/2)%c.box-c.box/2
        inc=own|np.all(abs(delta)<=width/2+buffer,axis=1)
        yield own,inc


def op_for(c):
    return TreePM(c,3,2.5,12.5,.2)


def pair_count(x,c,cut):
    t=cKDTree(x%c.box,boxsize=c.box)
    return int((t.count_neighbors(t,cut)-len(x))//2)


class ProfilePairs:
    """Count actual pair evaluations, including rejected trials; time the
    diagnostic count separately from the existing pair operator."""
    def __init__(self,op):
        self.op=op
        self.c,self.h=op.c,op.h
        self.calls=self.pair_evaluations=0
        self.force_seconds=self.count_seconds=0.
    def pairs(self,x):
        start=perf_counter()
        result=self.op.pairs(x)
        self.force_seconds+=perf_counter()-start
        start=perf_counter()
        self.pair_evaluations+=pair_count(x,self.c,self.op.cut)
        self.count_seconds+=perf_counter()-start
        self.calls+=1
        return result


def energy(s,w):
    return dict(a=float(s.a), T=float(.5*np.mean(np.sum(s.p*s.p,axis=1))/s.a**2), W=float(w/s.a))


def write_json(path,obj):
    with path.open('x') as f:
        json.dump(obj,f,indent=2,allow_nan=False)
        f.write('\n')


def prepare(root,n,seed):
    c=config(n)
    root.mkdir(parents=True,exist_ok=True)
    dest=root/f'n{n}-seed{seed}'
    dest.mkdir()
    table=linear_table(c)
    s=initial_state(c,A0,seed,table)
    np.savetxt(dest/'linear-z0.txt',table)
    np.savez(dest/'initial.npz',x=s.x,p=s.p,ids=s.ids,mass=s.mass)
    write_json(dest/'ic.json',dict(n=n,L=c.box,mesh=c.mesh,seed=seed,a=A0,
        cosmology=dict(h=.674,omega_m=.315,omega_b=.049,As=2.1e-9,ns=.965,mnu=0),
        table_sha256=hashlib.sha256((dest/'linear-z0.txt').read_bytes()).hexdigest(),
        ic_sha256=hashlib.sha256((dest/'initial.npz').read_bytes()).hexdigest()))


def load_initial(root,n,seed):
    data=np.load(root/f'n{n}-seed{seed}'/'initial.npz')
    return State(data['x'],data['p'],A0,data['ids'],data['mass'])


def reference(root,n,seed,steps):
    c=config(n)
    path=root/f'n{n}-seed{seed}'/f'reference-{steps}'
    path.mkdir()
    s=load_initial(root,n,seed)
    op=op_for(c)
    ticks=np.geomspace(A0,1.,steps+1)
    start=perf_counter()
    g,w=op.evaluate(s.x)
    energies=[energy(s,w)]
    samples=[(s.x,s.p)]
    for group in np.array_split(ticks[1:],8):
        for a in group:
            mid=(s.a+a)/2
            p=s.p+coefficient(s.a,mid,2,c)*g
            x=(s.x+coefficient(s.a,a,3,c)*p)%c.box
            x[x==c.box]=0.
            g,w=op.evaluate(x)
            s=State(x,p+coefficient(mid,a,2,c)*g,a,s.ids,s.mass,s.step+1)
            energies.append(energy(s,w))
        samples.append((s.x,s.p))
    elapsed=perf_counter()-start
    np.savez(path/'samples.npz',samples=samples,a=ticks[::steps//8],ids=s.ids,mass=s.mass)
    write_json(path/'metrics.json',dict(n=n,seed=seed,steps=steps,wall_seconds=elapsed,
        energy=measure(energies),energies=energies))


def regional(root,n,seed,name):
    c=config(n)
    shape=SHAPES[name]
    path=root/f'n{n}-seed{seed}'/name
    path.mkdir()
    s=load_initial(root,n,seed)
    ini=s
    op=op_for(c)
    ticks=np.geomspace(A0,1.,OUTER+1)
    start=perf_counter()
    long,w=op.pm.evaluate(s.x)
    initial_pm_seconds=perf_counter()-start
    energies=[energy(s,w+op.pairs(s.x)[1])]
    states=[(s.x,s.p)]
    short_endpoints=[]
    rows=[]
    for b in ticks[1:]:
        coordinator_start=perf_counter()
        mid=(s.a+b)/2
        half=s.p+coefficient(s.a,mid,2,c)*long
        masks=list(groups(s.x,c,shape))
        coordinator_seconds=perf_counter()-coordinator_start
        parts=[]
        workers=[]
        applied_short=np.empty_like(s.x)
        for j,(own,inc) in filter(lambda jm: jm[1][0].any(),enumerate(masks)):
            local=ProfilePairs(op)
            stats=dict(substeps=0,short_calls=0,rejected=0)
            last={}
            def capture(a,x,g):
                last.update(a=a,g=g)
            tic=perf_counter()
            x,p=tile(local,s.x[inc],half[inc],long[inc],own[inc],s.a,b,ETA,stats,capture)
            elapsed=perf_counter()-tic
            parts.append(State(x,p,b,s.ids[own],s.mass[own],s.step+1))
            applied_short[own]=last['g']
            workers.append(dict(domain=j,owners=int(own.sum()),included=int(inc.sum()),
                substeps=stats['substeps'],rejected=stats['rejected'],calls=local.calls,
                pairs=local.pair_evaluations,force_seconds=local.force_seconds,
                count_seconds=local.count_seconds,observed_tile_seconds=elapsed,
                tile_seconds=elapsed-local.count_seconds,
                endpoint_a=float(last['a'])))
        tic=perf_counter()
        merged=merge(parts,s.ids)
        long,w=op.pm.evaluate(merged.x)
        s=State(merged.x,merged.p+coefficient(mid,b,2,c)*long,b,merged.ids,merged.mass,merged.step)
        coordinator_seconds+=perf_counter()-tic
        durations=[r['tile_seconds'] for r in workers]
        rows.append(dict(a=float(b),workers=workers,coordinator_seconds=coordinator_seconds,
            estimated_payload_bytes=sum(88*r['included']+56*r['owners'] for r in workers),
            sequential_compute_estimate_s=coordinator_seconds+sum(durations),
            ideal_parallel_compute_estimate_s=coordinator_seconds+max(durations),
            imbalance=max(durations)/np.mean(durations),
            momentum=float(np.linalg.norm((s.p-ini.p).mean(axis=0))/np.sqrt(np.mean(np.sum(s.p*s.p,axis=1))))))
        energies.append(energy(s,w+op.pairs(s.x)[1]))
        states.append((s.x,s.p))
        short_endpoints.append(applied_short)
    np.savez(path/'states.npz',states=states,a=ticks,ids=s.ids,mass=s.mass,
             short_endpoints=short_endpoints)
    write_json(path/'metrics.json',dict(n=n,seed=seed,shape=shape,outer=OUTER,eta=ETA,buffer=BUFFER,
        initial_pm_seconds=initial_pm_seconds,rows=rows,energy=measure(energies),energies=energies,
        scope='sequential on one host; pair counting excluded from compute estimates; no network'))


def main():
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['prepare','reference','regional'])
    p.add_argument('root',type=Path)
    p.add_argument('n',type=int,choices=[12,24])
    p.add_argument('seed',type=int,choices=SEEDS)
    p.add_argument('--steps',type=int,choices=[1024,2048,4096],default=2048)
    p.add_argument('--shape',choices=SHAPES,default='slab2')
    a=p.parse_args()
    args=(a.root,a.n,a.seed)
    {'prepare':lambda:prepare(*args),'reference':lambda:reference(*args,a.steps),
     'regional':lambda:regional(*args,a.shape)}[a.mode]()
