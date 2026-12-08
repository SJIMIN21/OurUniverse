"""Experimental D integration with private, periodically padded FFT workspaces."""
import numpy as np
from .model import State,merge,coefficient
from .slab_workspace import slab_field


def masks(x,c,index,n,buffer):
    width=c.box/n
    owner=np.floor(x[:,0]/width).astype(int)%n==index
    center=(index+.5)*width
    distance=(x[:,0]-center+c.box/2)%c.box-c.box/2
    return owner,owner|(abs(distance)<=width/2+buffer)


def span(x,c):
    # Shortest cyclic cover of occupied CIC base planes. Recompute after each drift.
    base=np.unique(np.floor((x[:,0]%c.box)*c.mesh/c.box).astype(int)%c.mesh)
    gaps=np.diff(np.r_[base,base[0]+c.mesh])
    i=np.argmax(gaps)
    return int(base[(i+1)%len(base)]),int(c.mesh-gaps[i]+1)


class Regional:
    def __init__(self,kernel,domains,buffer,local=True):
        if kernel.kind!='D' or domains<1 or buffer<0:
            raise ValueError('invalid compact slab configuration')
        self.k=kernel
        self.domains=domains
        self.buffer=buffer
        self.local=local
        self.impulse=np.fft.ifftn(kernel.short,axes=(1,2,3)).real if local else None
        self.ghosts=self.migrations=self.bytes=self.solves=0
        self.max_planes=0

    def short(self,x):
        k=self.k
        if not self.local:
            return k.force(x,k.short)
        answer=np.zeros_like(x)
        for offset in (0.,.5*k.c.box/k.c.mesh):
            points=x-offset
            start,width=span(points,k.c)
            self.max_planes=max(self.max_planes,min(k.c.mesh,width+2*(int(np.ceil(k.cut*k.c.mesh/k.c.box))+2)))
            answer+=slab_field(points,points,k.c,self.impulse,start,width,k.cut)
        return .5*answer

    def step(self,s,t,field=None,observe=None):
        k=self.k
        c=k.c
        if t[0]!=s.a or len(t)<2 or np.any(np.diff(t)<=0):
            raise ValueError('inconsistent schedule')
        middle=(t[0]+t[-1])/2
        if field is None:
            field=k.force(s.x,k.long)
            self.solves+=1
        p=s.p+coefficient(t[0],middle,2,c)*field
        chunks=[]
        for j in range(self.domains):
            own,inc=masks(s.x,c,j,self.domains,self.buffer)
            if not own.any():
                continue
            keep=own[inc]
            self.ghosts+=int(inc.sum()-own.sum())
            self.bytes+=int(inc.sum()+own.sum())*64
            x=s.x[inc]
            v=p[inc]
            g=self.short(x)
            for a,b in zip(t[:-1],t[1:]):
                mid=(a+b)/2
                v+=coefficient(a,mid,2,c)*g
                x=(x+coefficient(a,b,3,c)*v)%c.box
                x[x==c.box]=0
                g=self.short(x)
                if observe is not None:
                    observe(b,s.ids[own],x[keep],g[keep])
                v+=coefficient(mid,b,2,c)*g
            self.migrations+=int(sum(~masks(x[keep],c,j,self.domains,0)[0]))
            chunks.append(State(x[keep],v[keep],t[-1],s.ids[own],s.mass[own],s.step+len(t)-1))
        out=merge(chunks,s.ids)
        field=k.force(out.x,k.long)
        self.solves+=1
        return State(out.x,out.p+coefficient(middle,t[-1],2,c)*field,out.a,out.ids,out.mass,out.step),field
