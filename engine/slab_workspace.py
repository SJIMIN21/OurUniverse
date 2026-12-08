"""Compact finite-grid convolution on a padded x slab for a single lattice."""
import numpy as np
from .mesh import stencil


def slab_field(source,target,c,kernel,start,width,radius):
    m=c.mesh
    halo=int(np.ceil(radius*m/c.box))+2
    length=min(m,width+2*halo)
    origin=start-halo
    rho=np.zeros((length,m,m))
    for idx,w in stencil(source,c):
        local=(idx//(m*m)-origin)%m
        good=local<length
        np.add.at(rho.ravel(),local[good]*m*m+idx[good]%(m*m),w[good])
    rho*= (m/c.particles)**3
    # x impulse displacements are signed; only the compact support enters.
    offsets=np.rint(np.fft.fftfreq(length)*length).astype(int)
    h=kernel[:,offsets%m,:,:]
    fields=np.fft.ifftn(np.fft.fftn(h,axes=(1,2,3))*np.fft.fftn(rho),axes=(1,2,3)).real.reshape(3,-1)
    result=np.zeros_like(target)
    for idx,w in stencil(target,c):
        local=(idx//(m*m)-origin)%m
        if np.any(local>=length):
            raise ValueError('target outside padded workspace')
        result+=w[:,None]*fields[:,local*m*m+idx%(m*m)].T
    return result
