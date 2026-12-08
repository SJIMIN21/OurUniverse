"""Experimental kernels only. Lengths in Mpc/h."""
import numpy as np
from scipy.special import erf
from scipy.spatial import cKDTree
from .global_local import Split
from .mesh import wavevectors


def gaussian_mass(u):
    return erf(u)-2*u*np.exp(-u*u)/np.sqrt(np.pi)


class Kernel(Split):
    def __init__(self,c,kind,scale,cut):
        if kind not in ("A","B","C","D","C-window","uncapped-control") or scale<=0 or cut<=0:
            raise ValueError("unsupported kernel or length")
        self.c,self.kind,self.scale,self.cut=c,kind,scale,cut
        h=c.box/c.mesh
        k2,axes=wavevectors(c)
        k=np.sqrt(k2)
        ny=np.pi*c.particles/c.box
        inv=np.divide(1.,k2,out=np.zeros_like(k2),where=k2>0)
        bare=np.stack([1.5j*c.omega_m*v*inv for v in axes])
        self.soft=.5*h
        if kind in ('C','C-window'):
            self.long=bare*np.exp(-k2*scale**2)
            self.short=None
            return
        window=(k<ny).astype(float)
        if kind=='uncapped-control':
            window=np.ones_like(k)
        if kind=='B':
            t=np.clip((k/ny-.5)/.5,0,1)
            window=1-t*t*(3-2*t)
        target=bare*window
        self.long=target*np.exp(-k2*scale**2)
        r=np.fft.fftfreq(c.mesh)*c.box
        radius=np.sqrt(r[:,None,None]**2+r[None,:,None]**2+r[None,None,:]**2)
        short=np.fft.ifftn(target-self.long,axes=(1,2,3)).real
        if kind=='D':
            # Quintic taper then assign the omitted Fourier complement to long.
            u=np.clip(radius/cut,0,1)
            short*=1-u**3*(10-15*u+6*u*u)
        else:
            short[:,radius>cut]=0
        self.short=np.fft.fftn(short,axes=(1,2,3))
        if kind=='D':
            self.long=target-self.short

    def force(self,x,kernel):
        if self.kind not in ('C','C-window') or kernel is not None:
            return super().force(x,kernel)
        c=self.c
        pairs=cKDTree(x%c.box,boxsize=c.box).query_pairs(self.cut,output_type='ndarray')
        out=np.zeros_like(x)
        i,j=pairs.T
        dx=x[j]-x[i]
        dx-=c.box*np.rint(dx/c.box)
        r=np.linalg.norm(dx,axis=1)
        mass=gaussian_mass(r/(2*self.soft))-gaussian_mass(r/(2*self.scale))
        if self.kind=="C-window":
            u=np.clip((r/self.cut-.8)/.2,0,1)
            mass*=1-u**3*(10-15*u+6*u*u)
        factor=np.divide(mass,r**3,out=np.zeros_like(r),where=r>0)
        pair=1.5*c.omega_m*(c.box/c.particles)**3/(4*np.pi)*dx*factor[:,None]
        for axis in range(3):
            out[:,axis]=np.bincount(i,weights=pair[:,axis],minlength=len(x))-np.bincount(j,weights=pair[:,axis],minlength=len(x))
        return out
