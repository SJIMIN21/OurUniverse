import json
from dataclasses import asdict
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from distributed.local import Coordinator
from distributed.reuse import EndpointFields
from engine.global_local import Counts,Split,membership,outer_step
from engine.mesh import density,force
from engine.model import Config,State
from engine.step import advance
from engine.storage import load
from tests.distributed_pm import shells
from tests.energy import energies

OUT=Path('results/phase-3a')


def rms(v):
    return np.sqrt(np.mean(np.sum(v*v,axis=1)))


def direction(s,c,kernel,buf):
    g=kernel.force(s.x,kernel.long)
    for tile in (0,1):
        owner,include=membership(s.x,c.box,tile,buf)
        g[owner]+=kernel.force(s.x[include],kernel.short)[owner[include]]
    return g


def evaluate(s,c,grid,refs,cut,buf,stride,scale=2.):
    kernel=Split(c,scale,cut)
    g=force(s.x,c)
    delta=direction(s,c,kernel,buf)-g
    norm=rms(g)
    distance=np.minimum(s.x[:,0]%32,32-s.x[:,0]%32)
    bins=[rms(delta[(distance>=lo)&(distance<hi)])/norm for lo,hi in [(0,2),(2,8),(8,17)]]
    result=dict(scale=scale,cut=cut,buffer=buf,stride=stride,rms=rms(delta)/norm,
                peak=np.max(np.linalg.norm(delta,axis=1))/norm,bins=bins)
    start=s
    counts=Counts()
    field=None
    values=[energies(s,c)]
    max_power=0.
    min_corr=1.
    momentum=0.
    for i in range(0,len(grid)-1,stride):
        end=min(i+stride,len(grid)-1)
        s,field=outer_step(s,grid[i:end+1],kernel,buf,counts,field)
        ref=refs[end]
        assert np.array_equal(s.ids,ref.ids) and np.array_equal(s.mass,ref.mass)
        max_power=max(max_power,np.max(abs(shells(s,c)[:8]/shells(ref,c)[:8]-1)))
        min_corr=min(min_corr,np.corrcoef(density(s.x,c).ravel(),density(ref.x,c).ravel())[0,1])
        momentum=max(momentum,np.linalg.norm(np.mean(s.p-start.p,axis=0))/rms(s.p))
        values.append(energies(s,c))
    T,U=np.array(values).T
    t=np.log(grid[::stride])
    w=2*T+U
    residual=abs(T[-1]+U[-1]-T[0]-U[0]+np.trapezoid(w,t))/np.trapezoid(abs(w),t)
    result.update(power=max_power,corr=min_corr,momentum=momentum,energy=residual,**asdict(counts))
    result['passed']=bool(result['rms']<.01 and result['peak']<.05 and max(bins)<.02 and
                          max_power<.02 and min_corr>.999 and momentum<1e-6 and residual<.01)
    return result


def main():
    s,c,_,grid=load(Path('results/phase-2a/run/initial.h5'))
    full=Split(c,2.,np.inf)
    g=force(s.x,c)
    error=full.force(s.x,full.long)+full.force(s.x,full.short)-g
    split_errors=[rms(error)/rms(g),np.max(np.linalg.norm(error,axis=1))/rms(g)]
    assert max(split_errors)<1e-12
    cached=Coordinator(c)
    cached.fields=EndpointFields(cached.fields)
    try:
        current=s
        refs=[s]
        for a in grid[1:]:
            current=cached.advance(current,a)
            refs.append(advance(refs[-1],a,c))
            assert np.array_equal(current.x,refs[-1].x) and np.array_equal(current.p,refs[-1].p)
        assert cached.fields.hits==len(grid)-2
    finally:
        cached.close()
    # Cross both the internal plane and the wrapped box boundary.
    x=np.array([[31.99999,1.,1.],[63.99999,1.,1.]])
    crossing=State(x,np.ones_like(x),.02)
    counts=Counts()
    moved,_=outer_step(crossing,grid[:2],full,16.,counts)
    assert np.array_equal(moved.ids,crossing.ids) and counts.migrations==2
    cases=[(8,12,2),(4,12,2),(16,12,2),(8,4,2),(8,16,2),(8,12,1),(8,12,4),
           (56,16,1),(56,16,2)]
    rows=[]
    for case in cases:
        rows.append(evaluate(s,c,grid,refs,*case))
        print(case,rows[-1]['rms'],rows[-1]['energy'],rows[-1]['passed'],flush=True)
        (OUT/'measurements.json').write_text(json.dumps(dict(split_errors=split_errors,
            endpoint_hits=cached.fields.hits,crossing_count=counts.migrations,cases=rows),indent=2)+'\n')
    labels=[f"{r['cut']}/{r['buffer']}/{r['stride']}" for r in rows]
    fig,axes=plt.subplots(1,2,figsize=(11,5),layout='constrained')
    for ax,key,title,limit in zip(axes,['rms','energy'],['Initial force RMS','Layzer–Irvine residual'],[1,1]):
        ax.barh(labels,[100*r[key] for r in rows])
        ax.axvline(limit,color='red',linestyle='--')
        ax.set(xscale='log',xlabel=title+' (%)',ylabel='cut / buffer [Mpc/h] / inner steps')
    fig.savefig(OUT/'comparison.png',dpi=150)


if __name__=='__main__':
    main()
