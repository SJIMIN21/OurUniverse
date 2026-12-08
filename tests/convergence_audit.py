"""Signed LI budget using the analytic derivative of the discrete CIC energy."""
import json
import numpy as np
from scipy.integrate import simpson
from scipy.signal import resample
from engine.model import Config,State,grid_positions,OFFSETS,coefficient,H
from engine.mesh import density,stencil,wavevectors,interpolate
from engine.initial import initial_state
from tests.convergence_d import OUT,TABLE


def diagnostic(s,c,cut,shifts):
    k2,kd=wavevectors(c)
    accepted=(k2>0)&(k2<cut**2)
    g=np.zeros_like(s.x)
    derivative=np.zeros_like(s.x)
    potential=0.
    for shift in shifts:
        x=s.x-shift*c.box/c.mesh
        rho=density(x,c)
        delta=rho/rho.mean()-1
        phi=np.zeros(k2.shape,complex)
        phi[accepted]=-1.5*c.omega_m*np.fft.fftn(delta)[accepted]/k2[accepted]
        field=np.fft.ifftn(phi).real
        potential+=.5*np.mean(delta*field)/s.a
        force=np.stack([np.fft.ifftn(-1j*kv*phi).real.ravel() for kv in kd])
        g+=interpolate(x,force,c)
        u=(x%c.box)*c.mesh/c.box
        frac=u-np.floor(u)
        for off,(idx,_) in zip(OFFSETS,stencil(x,c)):
            w=np.where(off,frac,1-frac)
            phi_at=field.ravel()[idx]*c.mesh/c.box
            for axis in range(3):
                derivative[:,axis]+=(2*off[axis]-1)*w[:,(axis+1)%3]*w[:,(axis+2)%3]*phi_at
    g/=len(shifts)
    derivative/=len(shifts)
    v=s.p/(s.a**2*H(s.a,c))
    defect=np.mean(np.sum((derivative+g)*v,axis=1))/s.a
    return g,.5*np.mean(np.sum(s.p**2,axis=1))/s.a**2,potential/len(shifts),defect


def experiment(n=16,m=32,steps=16,cut=16,interlace=2,seed=43,ic_side=16):
    c=Config(64,m,.315,n)
    source=initial_state(Config(64,2*ic_side,.315,ic_side),.02,seed,TABLE)
    q=grid_positions(ic_side,64)
    def refine(values):
        v=values.reshape(ic_side,ic_side,ic_side,3)
        for ax in range(3):
            v=resample(v,n,axis=ax)
        return v.reshape(-1,3)
    s=State((grid_positions(n,64)+refine((source.x-q+32)%64-32))%64,refine(source.p),.02)
    shifts=[np.zeros(3),np.ones(3)*.5][:interlace] if interlace<=2 else OFFSETS*.5
    grid=np.geomspace(.02,.04,steps+1)
    rows=[]
    last=None
    for a in grid:
        if last is not None:
            mid=(last+a)/2
            p=s.p+coefficient(last,mid,2,c)*g
            x=(s.x+coefficient(last,a,3,c)*p)%64
            pre=State(x,p,a)
            g=diagnostic(pre,c,np.pi*cut/64,shifts)[0]
            s=State(x,p+coefficient(mid,a,2,c)*g,a)
        g,T,U,defect=diagnostic(s,c,np.pi*cut/64,shifts)
        rows.append((T,U,defect))
        last=a
    T,U,defect=np.array(rows).T
    t=np.log(grid)
    work=2*T+U
    denom=np.trapezoid(abs(work),t)
    change=T[-1]+U[-1]-T[0]-U[0]
    trap=np.trapezoid(work,t)
    simp=simpson(work,x=t)
    spatial=simpson(defect,x=t)/denom
    residual=(change+trap)/denom
    quad=(trap-simp)/denom
    return dict(n=n,m=m,steps=steps,cut=cut,shifts=interlace,seed=seed,denominator=denom,
                residual=residual,spatial=spatial,quadrature=quad,remainder=residual-spatial-quad)


if __name__=='__main__':
    rows=[]
    for label,args in [('native',{}),('coarse-time',dict(steps=8)),('fine-time',dict(steps=32)),
            ('mesh48',dict(m=48)),('mesh64',dict(m=64)),('particles24',dict(n=24)),('particles32',dict(n=32)),
            ('single-grid',dict(interlace=1)),('eight-shifts',dict(interlace=8)),
            ('lower-cut',dict(cut=12)),('higher-cut',dict(cut=24)),('native97',dict(seed=97))]:
        rows.append(dict(label=label,**experiment(**args)))
        (OUT/'audit.json').write_text(json.dumps(rows,indent=2)+'\n')

    extra=[]
    for steps in (20,40):
        extra.append(experiment(n=32,m=64,cut=32,steps=steps,seed=97,ic_side=32))
    (OUT/'audit-production-grid.json').write_text(json.dumps(extra,indent=2)+'\n')
