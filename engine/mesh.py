import numpy as np
from .model import OFFSETS

def stencil(x, c):
    u = (x % c.box)*(c.mesh/c.box)
    base = np.floor(u).astype(np.int64)
    f = u-base
    for o in OFFSETS:
        j = (base+o) % c.mesh
        w = np.prod(np.where(o, f, 1-f), axis=1)
        yield (j[:,0]*c.mesh+j[:,1])*c.mesh+j[:,2], w

def density(x, c):
    g = np.zeros(c.mesh**3)
    for idx, w in stencil(x,c):
        g += np.bincount(idx,weights=w,minlength=g.size)
    return g.reshape((c.mesh,)*3)

def wavevectors(c):
    k = 2*np.pi*np.fft.fftfreq(c.mesh, d=c.box/c.mesh)
    kx,ky,kz = k[:,None,None],k[None,:,None],k[None,None,:]
    k2 = kx*kx+ky*ky+kz*kz
    kd = k.copy()
    kd[c.mesh//2] = 0  # even mesh: Nyquist derivative
    return k2, (kd[:,None,None], kd[None,:,None], kd[None,None,:])

def mesh_force_from_delta(delta, c):
    k2,kd = wavevectors(c)
    dk=np.fft.fftn(delta)
    phi=-1.5*c.omega_m*dk/np.where(k2==0,1,k2)
    phi[0,0,0]=0
    # Restrict force to modes resolved by the initial particle load.
    phi[k2 >= (np.pi*c.particles/c.box)**2] = 0
    return np.stack([np.fft.ifftn(-1j*k*phi).real for k in kd],axis=0)

def lattice_force(x, c):
    rho=density(x,c)
    g=mesh_force_from_delta(rho/rho.mean()-1,c).reshape(3,-1)
    return interpolate(x,g,c)

def interpolate(x,g,c):
    out=np.zeros_like(x)
    for idx,w in stencil(x,c):
        out+=w[:,None]*g[:,idx].T
    return out


def force(x, c):
    """Average two periodic CIC solves offset by half a mesh cell."""
    offset = 0.5 * c.box / c.mesh
    return 0.5 * (lattice_force(x, c) + lattice_force(x - offset, c))
