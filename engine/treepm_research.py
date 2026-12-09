"""Local equal-mass pair correction to a periodic Gaussian PM long force."""
import numpy as np
from scipy.special import erf
from scipy.spatial import cKDTree
from .conservative import Candidate
from .locality import gaussian_mass
from .regional import Regional


def spline(r,h):
    """Enclosed mass and positive potential depth of GADGET's unit spline."""
    u=r/h
    v=np.maximum(u,1e-30)
    inner=u<.5
    middle=u<1.
    m=np.where(inner,u**3*(32/3+u*u*(-192/5+32*u)),
               np.where(middle,u**3*(64/3+u*(-48+u*(192/5-32*u/3)))-1/15,1.))
    phi=np.where(inner,2.8+u*u*(-16/3+u*u*(9.6-6.4*u)),
                 np.where(middle,3.2-1/(15*v)+u*u*(-32/3+u*(16+u*(-9.6+32*u/15))),1/v))
    return m,phi/h


class TreePM:
    def __init__(self,c,order,scale,cut,epsilon):
        if not 0<2.8*epsilon<cut<c.box/2:
            raise ValueError('expected spline support < pair cutoff < half box')
        self.c,self.scale,self.cut,self.h=c,scale,cut,2.8*epsilon
        self.pm=Candidate(c,order,False,smoothing=scale,cutoff=np.pi*c.mesh/c.box)
        self.long=self.pm.green

    def force(self,x,kernel):
        return self.pm.evaluate(x)[0]

    def pairs(self,x):
        c=self.c
        i,j=cKDTree(x%c.box,boxsize=c.box).query_pairs(self.cut,output_type='ndarray').T
        dx=x[j]-x[i]
        dx-=c.box*np.rint(dx/c.box)
        r=np.linalg.norm(dx,axis=1)
        m,phi=spline(r,self.h)
        u=r/(2*self.scale)
        factor=np.divide(m-gaussian_mass(u),r**3,out=np.zeros_like(r),where=r>0)
        gm=1.5*c.omega_m*(c.box/c.particles)**3/(4*np.pi)
        v=gm*factor[:,None]*dx
        g=np.stack([np.bincount(i,weights=w,minlength=len(x))-np.bincount(j,weights=w,minlength=len(x)) for w in v.T],axis=1)
        longphi=np.divide(erf(u),r,out=np.full_like(r,1/(np.sqrt(np.pi)*self.scale)),where=r>0)
        shift=(1-erf(self.cut/(2*self.scale)))/self.cut
        return g,-gm*np.sum(phi-longphi-shift)/c.particles**3

    def evaluate(self,x):
        g,w=self.pm.evaluate(x)
        short,v=self.pairs(x)
        return g+short,w+v


class PairRegions(Regional):
    """Reuse the slab ownership, endpoint kicks and merge contract of Regional."""
    def __init__(self,kernel,domains,buffer):
        if type(domains) is not int or domains<1 or not np.isfinite(buffer) or buffer<0:
            raise ValueError("invalid slab count or buffer width")
        self.k,self.domains,self.buffer=kernel,domains,buffer
        self.ghosts=self.migrations=self.bytes=self.solves=0

    def short(self,x):
        return self.k.pairs(x)[0]
