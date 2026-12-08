"""Periodic slab prototype. Each slab uses a private full-size FFT workspace."""
from dataclasses import dataclass
import numpy as np
from .mesh import density,interpolate,mesh_force_from_delta,wavevectors
from .model import State,coefficient,merge


class Split:
    def __init__(self,c,scale,cutoff):
        self.c=c
        impulse=np.zeros((c.mesh,)*3)
        impulse[0,0,0]=1
        base=mesh_force_from_delta(impulse,c)
        axes=(1,2,3)
        fourier=np.fft.fftn(base,axes=axes)
        k2,_=wavevectors(c)
        self.long=fourier*np.exp(-k2*scale**2)
        residual=np.fft.ifftn(fourier-self.long,axes=axes).real
        r=np.fft.fftfreq(c.mesh)*c.box
        radius=np.sqrt(r[:,None,None]**2+r[None,:,None]**2+r[None,None,:]**2)
        residual[:,radius>cutoff]=0
        self.short=np.fft.fftn(residual,axes=axes)

    def force(self,x,kernel):
        c=self.c
        total=np.zeros_like(x)
        for offset in (0.,.5*c.box/c.mesh):
            points=x-offset
            # Each tile uses the global mean even if only a subset is deposited.
            rho=density(points,c)*(c.mesh/c.particles)**3
            field=np.fft.ifftn(kernel*np.fft.fftn(rho),axes=(1,2,3)).real
            total+=interpolate(points,field.reshape(3,-1),c)
        return total*.5


def membership(x,box,index,buffer):
    # Two half-open slabs on x. Minimum-image distance to the slab center.
    owner=(x[:,0]>=box/2)==bool(index)
    center=(index+.5)*box/2
    distance=abs((x[:,0]-center+box/2)%box-box/2)
    return owner,owner|(distance<=box/4+buffer)


@dataclass
class Counts:
    long_solves:int=0
    ghost_copies:int=0
    migrations:int=0
    particle_bytes:int=0


def outer_step(state,times,split,buffer,counts,start_field=None):
    c=split.c
    if times[0]!=state.a or np.any(np.diff(times)<=0):
        raise ValueError('expected consecutive increasing epochs')
    mid=(times[0]+times[-1])/2
    long=start_field
    if long is None:
        long=split.force(state.x,split.long)
        counts.long_solves+=1
    p=state.p+coefficient(times[0],mid,2,c)*long
    chunks=[]
    for tile in (0,1):
        owner,include=membership(state.x,c.box,tile,buffer)
        keep=owner[include]
        x=state.x[include].copy()
        v=p[include].copy()
        counts.ghost_copies+=int(np.sum(include & ~owner))
        # Coordinator sends x,p,id,mass, receives the same fields for owners.
        counts.particle_bytes+=64*(int(include.sum())+int(owner.sum()))
        if not owner.any():
            continue
        short=split.force(x,split.short)
        for a,b in zip(times[:-1],times[1:]):
            middle=(a+b)/2
            v+=coefficient(a,middle,2,c)*short
            x=(x+coefficient(a,b,3,c)*v)%c.box
            x[x==c.box]=0
            short=split.force(x,split.short)
            v+=coefficient(middle,b,2,c)*short
        counts.migrations+=int(np.sum(~membership(x[keep],c.box,tile,0)[0]))
        chunks.append(State(x[keep],v[keep],times[-1],state.ids[owner],state.mass[owner],
                            state.step+len(times)-1))
    joined=merge(chunks,state.ids)
    long=split.force(joined.x,split.long)
    counts.long_solves+=1
    return State(joined.x,joined.p+coefficient(mid,times[-1],2,c)*long,joined.a,
                 joined.ids,joined.mass,joined.step),long
