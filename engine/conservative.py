"""Research-only periodic, equal-mass gravity candidates. Production PM is separate."""
from itertools import product
import numpy as np
from .mesh import wavevectors


def weights(u, order):
    """Cardinal B-spline and its derivative with respect to u=x/h."""
    if order == 2:
        base = np.floor(u).astype(int)
        f = u-base
        return base, (1-f,f), (-np.ones_like(f),np.ones_like(f))
    if order == 3:
        center = np.floor(u+.5).astype(int)
        f = u-center
        return center-1, (.5*(.5-f)**2,.75-f*f,.5*(.5+f)**2), (f-.5,-2*f,f+.5)
    if order == 4:
        base = np.floor(u).astype(int)
        f = u-base
        return base-1, ((1-f)**3/6,(4-6*f*f+3*f**3)/6,
                        (1+3*f+3*f*f-3*f**3)/6,f**3/6), (
                        -.5*(1-f)**2,-2*f+1.5*f*f,.5+f-1.5*f*f,.5*f*f)
    raise ValueError('order must be 2 (CIC), 3 (TSC) or 4 (PCS)')


class Candidate:
    def __init__(self,c,order,variational,smoothing=2.,cutoff=None):
        self.c,self.order,self.variational=c,order,variational
        self.h=c.box/c.mesh
        k2,self.kd=wavevectors(c)
        k=2*np.pi*np.fft.fftfreq(c.mesh,d=self.h)
        axis=np.sinc(k*self.h/(2*np.pi))**order
        window=axis[:,None,None]*axis[None,:,None]*axis[None,None,:]
        limit=np.pi*c.particles/c.box if cutoff is None else cutoff
        active=(k2>0)&(k2<limit**2)
        self.green=np.zeros_like(k2)
        self.green[active]=-1.5*c.omega_m*np.exp(-smoothing**2*k2[active])/(k2[active]*window[active]**2)

    def evaluate(self,x):
        """Return scaled acceleration g and W*a per unit total box mass."""
        c=self.c
        m=c.mesh
        g=np.zeros_like(x)
        energy=0.
        for shift in (0.,.5):
            base,w,dw=weights(x/self.h-shift,self.order)
            axes=[[(base[:,j]+i)%m for i in range(self.order)] for j in range(3)]
            def entries():
                for i,j,k in product(range(self.order),repeat=3):
                    idx=(axes[0][i]*m+axes[1][j])*m+axes[2][k]
                    yield idx,(w[i][:,0],w[j][:,1],w[k][:,2]),(dw[i][:,0],dw[j][:,1],dw[k][:,2])
            rho=np.zeros(m**3)
            for idx,(a,b,d),_ in entries():
                rho+=np.bincount(idx,weights=a*b*d,minlength=rho.size)
            delta=rho.reshape((m,)*3)*(m/c.particles)**3-1
            phi_k=np.fft.fftn(delta)*self.green
            phi=np.fft.ifftn(phi_k).real
            energy+=.25*np.mean(delta*phi)
            if self.variational:
                flat=phi.ravel()
                for idx,(a,b,d),(da,db,dd) in entries():
                    value=-.5*flat[idx]/self.h
                    g[:,0]+=value*da*b*d
                    g[:,1]+=value*a*db*d
                    g[:,2]+=value*a*b*dd
            else:
                field=np.stack([np.fft.ifftn(-1j*k*phi_k).real.ravel() for k in self.kd],axis=1)
                for idx,(a,b,d),_ in entries():
                    g+=field[idx]*(.5*a*b*d)[:,None]
        return g,energy
