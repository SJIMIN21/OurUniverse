"""Regional KDK with independent dyadic local clocks and a cached global field."""
import numpy as np
from engine.model import State,coefficient,merge
from engine.regional import masks


def tile(op,x,p,long,owner,a,b,eta,stats,observe=None):
    """Advance owner and ghost copies. Long acceleration is frozen for step selection."""
    if not 0 < a < b or not np.isfinite(eta) or eta <= 0:
        raise ValueError("invalid integration interval or timestep accuracy")
    eps=op.h/2.8
    def limit(epoch,g,v):
        acc=np.linalg.norm(g+long,axis=1).max()/epoch**2
        # Physical time in H0^-1. Also limit free flight through a softened core.
        speed=np.linalg.norm(v-v.mean(axis=0),axis=1).max()/epoch
        gravity=np.sqrt(2*eta*epoch*eps/max(acc,1e-100))
        crossing=epoch*eps/max(speed,1e-100)
        return min(gravity,crossing)
    def advance(x,p,g,left,right,depth):
        if depth>24:
            raise RuntimeError('regional dyadic timestep exhausted')
        mid=(left+right)/2
        dt=coefficient(left,right,1,op.c)
        if dt<=limit(left,g,p):
            half=p+coefficient(left,mid,2,op.c)*g
            trial=(x+coefficient(left,right,3,op.c)*half)%op.c.box
            next_g=op.pairs(trial)[0]
            stats['short_calls']+=1
            v=half+coefficient(mid,right,2,op.c)*next_g
            if dt<=limit(right,next_g,v):
                stats['substeps']+=1
                if observe is not None:
                    observe(right,trial[owner],next_g[owner])
                return trial,v,next_g
            stats['rejected']+=1
        x,p,g=advance(x,p,g,left,mid,depth+1)
        return advance(x,p,g,mid,right,depth+1)
    g=op.pairs(x)[0]
    stats['short_calls']+=1
    x,p,_=advance(x,p,g,a,b,0)
    return x[owner],p[owner]


def advance_regions(op,s,b,long,domains,buffer,eta,stats,audit=None):
    c=op.c
    mid=(s.a+b)/2
    half=s.p+coefficient(s.a,mid,2,c)*long
    parts=[]
    for j in range(domains):
        own,inc=masks(s.x,c,j,domains,buffer)
        if not own.any():
            continue
        included=int(inc.sum())
        owners=int(own.sum())
        stats['peak_fraction']=max(stats['peak_fraction'],included/len(s.x))
        stats['ghosts']+=included-owners
        stats['owners']+=owners
        # x,p,epoch-start long vector, uint64 ID, mass; return x,p,ID.
        stats['bytes']+=88*included+56*owners
        callback=None if audit is None else audit(j,s.ids[own])
        x,p=tile(op,s.x[inc],half[inc],long[inc],own[inc],s.a,b,eta,stats,callback)
        parts.append(State(x,p,b,s.ids[own],s.mass[own],s.step+1))
    merged=merge(parts,s.ids)
    long,w=op.pm.evaluate(merged.x)
    p=merged.p+coefficient(mid,b,2,c)*long
    return State(merged.x,p,b,merged.ids,merged.mass,merged.step),long,w
