"""Preflight and acceptance checks, separate from Phase 3H execution.

Acceptance uses the Phase 3G thresholds, never a reduced set. Physical force
audits use a separate Ewald reference at actual common tile substep epochs.
"""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import numpy as np
from engine.model import State, coefficient
from benchmarks.native_window_control import compare
from research.phase3h_runner import (config, groups, op_for, load_initial,
    OUTER, ETA, BUFFER, SHAPES, SEEDS, A0, write_json)
from research.scalable_regional import tile
from tests.scalable_forces import Ewald


def preflight():
    for name in ('numpy','scipy','camb','finufft','h5py'):
        print(name,importlib.metadata.version(name))
    for n in (12,24):
        c=config(n)
        x=np.random.default_rng(331).uniform(0,c.box,(n**3,3))
        for shape in SHAPES.values():
            masks=list(groups(x,c,shape))
            assert np.all(np.sum([own for own,_ in masks],axis=0)==1)
            for own,inc in masks:
                assert np.all(inc[own])
    print('PASS: dependencies and disjoint geometric ownership')


def field_metrics(states,reference,a,c):
    return [dict(a=float(t),peculiar_velocity_rms_km_s=float(100/t*np.sqrt(np.mean(np.sum((s[1]-r[1])**2,axis=1)))),**compare(State(*s,t),State(*r,t),c))
            for s,r,t in zip(states,reference,a,strict=True)]


def field_gates(rows,c):
    return dict(density=min(r['density_r'] for r in rows)>.999,
                power=max(abs(v-1) for r in rows for v in r['power_ratio'][:c.particles//4])<.02)


def norm_errors(delta,ref,x,c,shape,profiles=None):
    d=np.linalg.norm(delta,axis=1)
    scale=np.sqrt(np.mean(np.sum(ref**2,axis=1)))
    assert np.isfinite(scale) and scale>0
    width=c.box/np.asarray(shape)
    axes=[j for j,s in enumerate(shape) if s>1]
    distance=np.min(np.abs((x[:,axes]+width[axes]/2)%width[axes]-width[axes]/2),axis=1)
    bins=[d[(distance>=lo)&(distance<hi)] for lo,hi in ((0,2),(2,6),(6,c.box))]
    if profiles is not None:
        profiles.extend(dict(low=lo,high=hi,count=len(z),rms=float(np.sqrt(np.mean(z*z))/scale))
                        for lo,hi,z in zip((0,2,6),(2,6,c.box),bins) if len(z))
    return [float(np.sqrt(np.mean(d*d))/scale),float(d.max()/scale),
            float(max(np.sqrt(np.mean(z*z))/scale for z in bins if len(z)))]


def check_ic(root,n,seed):
    path=root/f'n{n}-seed{seed}'
    meta=json.loads((path/'ic.json').read_text())
    for filename,key in [('linear-z0.txt','table_sha256'),('initial.npz','ic_sha256')]:
        assert hashlib.sha256((path/filename).read_bytes()).hexdigest()==meta[key]
    c=config(n)
    s=load_initial(root,n,seed)
    table=np.loadtxt(path/'linear-z0.txt')
    assert table[0,0]<=2*np.pi/c.box
    assert table[-1,0]>=np.pi*c.particles/c.box
    assert len(s.x)==n**3 and np.all((s.x>=0)&(s.x<c.box))
    np.testing.assert_array_equal(s.ids,np.arange(n**3,dtype=np.uint64))
    return s


def refs(root,n,seed,steps):
    path=root/f'n{n}-seed{seed}'
    c=config(n)
    ini=check_ic(root,n,seed)
    coarse=np.load(path/f'reference-{steps//2}'/'samples.npz')
    fine=np.load(path/f'reference-{steps}'/'samples.npz')
    for z in (coarse,fine):
        np.testing.assert_array_equal(z['ids'],ini.ids)
        np.testing.assert_array_equal(z['mass'],ini.mass)
        np.testing.assert_array_equal(z['samples'][0],np.stack([ini.x,ini.p]))
        np.testing.assert_allclose(z['a'],np.geomspace(A0,1,9),rtol=1e-14)
    rows=field_metrics(coarse['samples'],fine['samples'],fine['a'],c)
    metrics=[json.loads((path/f'reference-{s}'/'metrics.json').read_text()) for s in (steps//2,steps)]
    gates=field_gates(rows,c)
    gates['energy']=max(abs(m['energy']['legacy']) for m in metrics)<.01
    return fine,dict(rows=rows,gates={k:bool(v) for k,v in gates.items()},passed=all(gates.values()),
                     li=[m['energy']['legacy'] for m in metrics])


def frames(op,x,p,long,a,b,shape):
    """Reproduce actual owner substep states without changing original data."""
    result=[]
    half=p+coefficient(a,(a+b)/2,2,op.c)*long
    for own,inc in groups(x,op.c,shape):
        if not own.any():
            continue
        trace={}
        def observe(t,xx,g):
            trace[float(t)]=(xx.copy(),g.copy())
        end_x,end_p=tile(op,x[inc],half[inc],long[inc],own[inc],a,b,ETA,
                         dict(substeps=0,short_calls=0,rejected=0),observe)
        result.append((own,inc,trace,end_x,end_p))
    return result


def physical_checks(c,data,shape):
    op=op_for(c)
    oracle=Ewald(c)
    states=data['states']
    a=data['a']
    applied=data['short_endpoints']
    worst=np.zeros(3)
    for i,(x,p) in enumerate(states[1:]):
        short=op.pairs(x)[0]
        total=short+op.pm.evaluate(x)[0]
        worst=np.maximum(worst,norm_errors(applied[i]-short,total,x,c,shape))
    sampled=[]
    x=states[0,0]
    full=op.evaluate(x)[0]
    target=oracle.force(x)
    sampled.append(dict(a=float(a[0]),errors=norm_errors(full-target,target,x,c,shape)))
    for i in (0,OUTER//4,OUTER//2,3*OUTER//4,OUTER-1):
        x,p=states[i]
        long=op.pm.evaluate(x)[0]
        traces=frames(op,x,p,long,a[i],a[i+1],shape)
        common=set.intersection(*[set(r[2]) for r in traces])
        assert float(a[i+1]) in common
        end_x=np.empty_like(x)
        end_p=np.empty_like(p)
        for own,inc,trace,xx,pp in traces:
            end_x[own]=xx
            end_p[own]=pp
        end_p+=coefficient((a[i]+a[i+1])/2,a[i+1],2,c)*op.pm.evaluate(end_x)[0]
        np.testing.assert_allclose(end_x,states[i+1,0],rtol=0,atol=1e-11)
        np.testing.assert_allclose(end_p,states[i+1,1],rtol=0,atol=1e-11)
        for t in sorted(common):
            xx=np.empty_like(x)
            g=np.empty_like(x)
            for own,inc,trace,_,_ in traces:
                xx[own],g[own]=trace[t]
            target=oracle.force(xx)
            actual=op.pm.evaluate(xx)[0]+g
            bins=[]
            sampled.append(dict(a=t,errors=norm_errors(actual-target,target,xx,c,shape,bins),bins=bins))
    return worst.tolist(),sampled


def validate(root,n,seed,name,steps):
    c=config(n)
    shape=SHAPES[name]
    ini=check_ic(root,n,seed)
    reference,ref=refs(root,n,seed,steps)
    path=root/f'n{n}-seed{seed}'/name
    data=np.load(path/'states.npz')
    m=json.loads((path/'metrics.json').read_text())
    assert m['shape']==list(shape) and m['outer']==OUTER and m['eta']==ETA and m['buffer']==BUFFER
    np.testing.assert_array_equal(data['ids'],ini.ids)
    np.testing.assert_array_equal(data['mass'],ini.mass)
    np.testing.assert_array_equal(data['states'][0],np.stack([ini.x,ini.p]))
    np.testing.assert_allclose(data['a'],np.geomspace(A0,1,OUTER+1),rtol=1e-14)
    assert data['states'].shape==(OUTER+1,2,n**3,3)
    assert data['short_endpoints'].shape==(OUTER,n**3,3)
    assert np.isfinite(data['states']).all() and np.isfinite(data['short_endpoints']).all()
    assert np.all((data['states'][:,0]>=0)&(data['states'][:,0]<=c.box))
    assert len(m['rows'])==OUTER
    for row,b in zip(m['rows'],data['a'][1:],strict=True):
        assert row['a']==b
        assert sum(w['owners'] for w in row['workers'])==n**3
        assert len({w['domain'] for w in row['workers']})==len(row['workers'])
        assert all(w['owners']<=w['included']<=n**3 and w['endpoint_a']==b for w in row['workers'])
        assert row['estimated_payload_bytes']==sum(88*w['included']+56*w['owners'] for w in row['workers'])
    series=field_metrics(data['states'][::OUTER//8],reference['samples'],reference['a'],c)
    gates=field_gates(series,c)
    endpoint,physical=physical_checks(c,data,shape)
    error=np.maximum(endpoint,np.max([r['errors'] for r in physical],axis=0))
    momentum=max(np.linalg.norm((p-ini.p).mean(axis=0))/np.sqrt(np.mean(np.sum(p*p,axis=1))) for p in data['states'][:,1])
    peak=max(w['included'] for row in m['rows'] for w in row['workers'])
    gates.update(reference=ref['passed'],force=error[0]<.01 and error[1]<.05,
        boundary=error[2]<.02,momentum=momentum<1e-6,identity=True,
        energy=abs(m['energy']['legacy'])<.01,locality=peak<n**3)
    included=sum(w['included'] for row in m['rows'] for w in row['workers'])
    owners=OUTER*n**3
    costs=dict(ghost_per_owner=(included-owners)/owners,peak_included=peak,
        total_pair_evaluations=sum(w['pairs'] for row in m['rows'] for w in row['workers']),
        total_payload_bytes=sum(r['estimated_payload_bytes'] for r in m['rows']),
        coordinator_seconds=m['initial_pm_seconds']+sum(r['coordinator_seconds'] for r in m['rows']),
        sequential_compute_estimate_s=m['initial_pm_seconds']+sum(r['sequential_compute_estimate_s'] for r in m['rows']),
        ideal_parallel_compute_estimate_s=m['initial_pm_seconds']+sum(r['ideal_parallel_compute_estimate_s'] for r in m['rows']),
        max_imbalance=max(r['imbalance'] for r in m['rows']))
    write_json(path/f'acceptance-{steps}.json',dict(scope='research only; not actual network',
        reference=ref,series=series,force_errors=error.tolist(),endpoint_errors=endpoint,
        physical_samples=physical,max_momentum=float(momentum),energy=m['energy'],
        gates={k:bool(v) for k,v in gates.items()},passed=all(gates.values()),costs=costs))


def main():
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['preflight','ic','references','acceptance'])
    p.add_argument('--root',type=Path)
    p.add_argument('--n',type=int,choices=[12,24],default=24)
    p.add_argument('--seed',type=int,choices=SEEDS,default=42)
    p.add_argument('--shape',choices=SHAPES,default='slab2')
    p.add_argument('--steps',type=int,choices=[2048,4096],default=2048)
    a=p.parse_args()
    if a.mode!='preflight':
        assert a.root is not None
    actions=dict(preflight=preflight,ic=lambda:check_ic(a.root,a.n,a.seed),
        references=lambda:print(json.dumps(refs(a.root,a.n,a.seed,a.steps)[1],default=bool)),
        acceptance=lambda:validate(a.root,a.n,a.seed,a.shape,a.steps))
    actions[a.mode]()
