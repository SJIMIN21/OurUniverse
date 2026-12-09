"""Post-run controls: separate clock/ghost effects, and replay worker RSS.

All measurements are local CPU experiments. No corrected momentum is fed back
into the simulation. Worker RSS is sampled, not a full-history maximum.
"""
import argparse
import json
import resource
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from engine.model import Config, coefficient
from engine.treepm_research import TreePM
from research.scalable_regional import tile
from research.phase3h_runner import config, groups, op_for, ETA, OUTER, SHAPES, SEEDS, write_json
from tests.phase3h_verify import frames


def fixed(op,x,p,times):
    g=op.pairs(x)[0]
    for a,b in zip(times[:-1],times[1:]):
        mid=(a+b)/2
        half=p+coefficient(a,mid,2,op.c)*g
        x=(x+coefficient(a,b,3,op.c)*half)%op.c.box
        g=op.pairs(x)[0]
        p=half+coefficient(mid,b,2,op.c)*g
    return x,p


def drift(p,start):
    v=(p-start).mean(axis=0)
    return dict(vector=v.tolist(),normalized=float(np.linalg.norm(v)/np.sqrt(np.mean(np.sum(p*p,axis=1)))))


def clock_control(c,shape,states,a):
    op=op_for(c)
    increments=np.linalg.norm(np.diff(states[:,1].mean(axis=1),axis=0),axis=1)
    i=int(np.argmax(increments))
    x,p=states[i]
    left,right=a[i:i+2]
    long=op.pm.evaluate(x)[0]
    half=p+coefficient(left,(left+right)/2,2,c)*long
    trace=frames(op,x,p,long,left,right,shape)
    schedules=[tuple([left]+sorted(t)) for _,_,t,_,_ in trace]
    union=np.unique(np.concatenate(schedules))
    outputs={name:np.empty_like(p) for name in ('private_independent','private_union','full_independent')}
    _,common=fixed(op,x,half,union)
    cache={schedule:fixed(op,x,half,schedule)[1] for schedule in set(schedules)}
    for (own,inc,t,xx,pp),schedule in zip(trace,schedules,strict=True):
        outputs['private_independent'][own]=pp
        outputs['private_union'][own]=fixed(op,x[inc],half[inc],union)[1][own[inc]]
        outputs['full_independent'][own]=cache[schedule][own]
    outputs['full_union']=common
    # Vector contrasts conditional on the alternative factor, not a claim of
    # additive independent errors. The residual interaction is explicit.
    v={name:(p1-half).mean(axis=0) for name,p1 in outputs.items()}
    result=dict(interval=i,a_start=float(left),a_end=float(right),
        substeps=[len(s)-1 for s in schedules],union_substeps=len(union)-1,
        drifts={name:drift(p1,half) for name,p1 in outputs.items()},
        clock_effect_private=(v['private_independent']-v['private_union']).tolist(),
        clock_effect_full=(v['full_independent']-v['full_union']).tolist(),
        ghost_effect_union=(v['private_union']-v['full_union']).tolist(),
        ghost_effect_independent=(v['private_independent']-v['full_independent']).tolist(),
        interaction=(v['private_independent']-v['private_union']-v['full_independent']+v['full_union']).tolist(),
        scope='short-kick momentum increments on one saved interval, start long half-kick identical')
    return result


def rss_samples(c,shape,states,a):
    op=op_for(c)
    rows=[]
    with TemporaryDirectory() as tmp:
        batch=Path(tmp)/'batch.npz'
        for i in (0,OUTER//2,OUTER-1):
            x,p=states[i]
            left,right=a[i:i+2]
            long=op.pm.evaluate(x)[0]
            half=p+coefficient(left,(left+right)/2,2,c)*long
            for j,(own,inc) in enumerate(groups(x,c,shape)):
                if not own.any():
                    continue
                np.savez(batch,n=c.particles,box=c.box,mesh=c.mesh,x=x[inc],p=half[inc],
                         long=long[inc],own=own[inc],a=left,b=right)
                raw=subprocess.check_output([sys.executable,'-c',
                    'from tests.phase3h_memory_worker import main; main()',str(batch)])
                rows.append(dict(interval=i,domain=j,owners=int(own.sum()),
                                 included=int(inc.sum()),**json.loads(raw)))
    return dict(samples=rows,max_sampled_worker_rss_mib=max(r['peak_mib'] for r in rows),
                scope='fresh worker subprocess, three sampled outer intervals; no global FFT allocated in worker')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('n',type=int,choices=[12,24])
    p.add_argument('seed',type=int,choices=SEEDS)
    p.add_argument('shape',choices=SHAPES)
    p.add_argument('mode',choices=['momentum','memory'])
    a=p.parse_args()
    path=a.root/f'n{a.n}-seed{a.seed}'/a.shape
    z=np.load(path/'states.npz')
    fn={'momentum':clock_control,'memory':rss_samples}[a.mode]
    result=fn(config(a.n),SHAPES[a.shape],z['states'],z['a'])
    write_json(path/f'{a.mode}-control.json',result)
