"""Controlled worst-interval replay; changes here never feed a trajectory."""
from itertools import product,combinations
from pathlib import Path
import json
import sys
import numpy as np
from engine.model import coefficient
from engine.treepm_research import TreePM
from research.phase3h_runner import config,op_for,write_json
from tests.phase3h_verify import frames
from tests.phase3h_diagnostics import fixed


def run(folder,n):
    c=config(n)
    with np.load(folder/'states.npz') as f:
        states,grid=f['states'],f['a']
    mean=states[:,1].mean(axis=1)
    idx=int(np.argmax(np.linalg.norm(np.diff(mean,axis=0),axis=1)))
    x,p=states[idx]
    a,b=grid[idx:idx+2]
    mid=(a+b)/2
    base=op_for(c)
    long=base.pm.evaluate(x)[0]
    trace=frames(base,x,p,long,a,b,(2,1,1))
    clocks=[np.unique([a,mid,*tr]) for _,_,tr,_,_ in trace]
    union=np.unique(np.concatenate(clocks))
    names=['extended_cutoff','full_sources','union_clocks','twice_global']
    cases=[]
    for flags in product((False,True),repeat=4):
        extended,full,common,twice=flags
        op=TreePM(c,3,2.5,20. if extended else 12.5,.2)
        tiles=[]
        for j,(own,inc,*_) in enumerate(trace):
            use=np.ones(len(x),bool) if full else inc
            tiles.append([own,use,x[use].copy(),p[use].copy(),union if common else clocks[j]])
        field=long
        for l,r in ([(a,mid),(mid,b)] if twice else [(a,b)]):
            center=(l+r)/2
            locations=np.empty_like(x)
            for record in tiles:
                own,use,xx,pp,t=record
                pp=pp+coefficient(l,center,2,c)*field[use]
                xx,pp=fixed(op,xx,pp,t[(t>=l)&(t<=r)])
                locations[own]=xx[own[use]]
                record[2:4]=xx,pp
            field=op.pm.evaluate(locations)[0]
            for record in tiles:
                record[3]+=coefficient(center,r,2,c)*field[record[1]]
        v=np.empty_like(p)
        for own,use,xx,pp,t in tiles:
            v[own]=pp[own[use]]
        net=(v-p).mean(axis=0)
        if not any(flags):
            control=v.copy()
        cases.append(dict(flags=flags,increment=net.tolist(),relative_net=np.linalg.norm(net)/np.sqrt(np.mean(np.sum(v*v,axis=1))),
            rms_difference_from_control=np.sqrt(np.mean(np.sum((v-control)**2,axis=1)))))
    contrasts={}
    for order in range(1,5):
        for axes in combinations(range(4),order):
            contrast=sum(np.prod([1 if row['flags'][i] else -1 for i in axes])*np.array(row['increment'])
                         for row in cases)/2**(4-order)
            contrasts['+'.join(names[i] for i in axes)]=contrast.tolist()
    write_json(folder/'factorial.json',dict(interval=idx,a=a,b=b,flag_order=names,cases=cases,vector_contrasts=contrasts,
        scope='fixed start membership, common midpoint inserted in all schedules, adaptive clocks from nominal replay; conditional interval experiment'))


if __name__=='__main__':
    run(Path(sys.argv[1]),int(sys.argv[2]))
