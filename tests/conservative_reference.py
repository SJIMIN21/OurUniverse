"""Fourier sum at actual particles, without a mesh deposition or gather window."""
import numpy as np
import finufft


class FourierReference:
    def __init__(self,c,smoothing=2.,cutoff=None):
        self.c=c
        limit=np.pi*c.particles/c.box if cutoff is None else cutoff
        n=int(np.ceil(limit*c.box/(2*np.pi)))
        axis=np.arange(-n,n)*2*np.pi/c.box
        k=np.array(np.meshgrid(axis,axis,axis,indexing='ij'))
        k2=(k*k).sum(axis=0)
        use=(k2>0)&(k2<limit**2)
        self.green=np.zeros_like(k2)
        self.green[use]=-1.5*c.omega_m*np.exp(-smoothing**2*k2[use])/k2[use]
        self.k=k

    def evaluate(self,x):
        coords=np.ascontiguousarray(x.T* (2*np.pi/self.c.box))
        rho=finufft.nufft3d1(*coords,np.ones(len(x),complex),self.green.shape,
                            eps=1e-12,isign=-1,nthreads=1)/self.c.particles**3
        phi=rho*self.green
        g=finufft.nufft3d2(*coords,-1j*self.k*phi,eps=1e-12,isign=1,nthreads=1)
        return g.real.T,.5*np.vdot(rho,phi).real
