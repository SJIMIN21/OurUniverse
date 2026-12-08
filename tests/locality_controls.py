"""One-factor controls and independent continuum tests."""
import numpy as np
from scipy.special import erf
from engine.locality import Kernel
from engine.mesh import density
from engine.global_local import membership
from engine.model import Config,State,grid_positions,coefficient
from tests.kernel_locality import OUT,save,trial,measure,rms,reference


def cic_control():
    # One physical plane-wave harmonic with analytically evolving sheet displacement.
    # Compare exact nonuniform DFT against CIC for each assignment leg.
    c=Config(64,32,1,16)
    q=(np.arange(16)+.37)*4
    k=2*np.pi*3/64
    t=np.geomspace(.02,.04,21)
    rows=[]
    for deposit,gather in [(False,False),(True,False),(False,True),(True,True)]:
        def field(x):
            phase=np.exp(-1j*k*x)
            h=c.box/c.mesh
            u=x/h
            left=np.floor(u)
            fract=u-left
            interp=(1-fract)*np.exp(-1j*k*h*left)+fract*np.exp(-1j*k*h*(left+1))
            delta=(interp if deposit else phase).mean()
            test=(interp if gather else phase).conj()
            return 2*np.real(1.5j*delta*test/k),-1.5*abs(delta)**2/k**2
        s=.01*np.sin(k*q)
        x=q+t[0]*s
        p=t[0]**1.5*s
        g,U=field(x)
        err=np.linalg.norm(g-1.5*t[0]*s)/np.linalg.norm(1.5*t[0]*s)
        vals=[(.5*np.mean(p*p)/t[0]**2,U/t[0])]
        for a,b in zip(t[:-1],t[1:]):
            mid=(a+b)/2
            p+=coefficient(a,mid,2,c)*g
            x+=coefficient(a,b,3,c)*p
            g,U=field(x)
            p+=coefficient(mid,b,2,c)*g
            vals.append((.5*np.mean(p*p)/b**2,U/b))
        T,U=np.array(vals).T
        w=2*T+U
        li=(T[-1]+U[-1]-T[0]-U[0]+np.trapezoid(w,np.log(t)))/np.trapezoid(abs(w),np.log(t))
        rows.append(dict(deposit=deposit,gather=gather,force_error=err,energy=li))
    return rows


def physical():
    c=Config(64,32,1,16)
    q=grid_positions(16,64)+.37*2
    rows=[]
    for mode in (1,2,4,6,7):
        wave=2*np.pi*mode/64
        dx=np.zeros_like(q)
        dx[:,0]=.0001*np.sin(wave*q[:,0])
        for kind in 'ABCD':
            kernel=Kernel(c,kind,4.,12.)
            def solve(x):
                return kernel.force(x,kernel.long)+kernel.force(x,kernel.short)
            # Antisymmetric perturbations cancel the unperturbed lattice field.
            f=(solve(q+dx)-solve(q-dx))/2
            target=1.5*dx
            rows.append(dict(mode=mode,kind=kind,transfer=(f*target).sum()/(target*target).sum(),
                             error=rms(f-target)/rms(target)))
    return rows


def crowded():
    # Independent Fourier sum of a periodic Gaussian-softened point distribution.
    # Include paired +/- modes; increase bandwidth to verify reference convergence.
    c=Config(64,32,.315,16)
    rng=np.random.default_rng(202)
    x=(32+rng.normal(0,2,(128,3)))%64
    def direct(cap):
        freq=np.arange(-cap,cap+1)
        modes=np.stack(np.meshgrid(freq,freq,freq,indexing='ij'),axis=-1).reshape(-1,3)
        modes=modes[np.any(modes!=0,axis=1)]
        answer=np.zeros_like(x[:8])
        for group in np.array_split(modes,max(1,len(modes)//1024)):
            k=group*2*np.pi/c.box
            k2=(k*k).sum(1)
            delta=np.exp(-1j*(x@k.T)).sum(0)/c.particles**3
            amplitude=1.5j*c.omega_m*delta*np.exp(-k2)/k2
            answer+=(np.exp(1j*(x[:8]@k.T))@(amplitude[:,None]*k)).real
        return answer
    ref=direct(38)
    finer=direct(44)
    rows={}
    for kind in 'ABCD':
        obj=Kernel(c,kind,4.,12.)
        f=obj.force(x,obj.long)+obj.force(x,obj.short)
        rows[kind]=rms(f[:8]-finer)/rms(finer)
    return dict(reference_change=rms(ref-finer)/rms(finer),errors=rows)


def main():
    c,grid,ref=trial(43)
    controls=[]
    for label,kind,cut,buf,stride in [
            ('mesh Nyquist only','uncapped-control',56,16,1),('hard uncut','A',56,16,1),('smooth uncut','B',56,16,1),
            ('hard truncated','A',12,16,1),('hard incomplete','A',12,6,1),
            ('hard subcycled','A',12,6,2),('compact full','D',12,16,1),
            ('compact subcycled','D',12,16,2),('compact partial','D',12,12,2),
            ('compact narrow','D',12,6,2),('compact shorter','D',6,12,2)]:
        controls.append(dict(label=label,**measure(ref,c,grid,kind,cut,buf,stride)))
    save('controls',controls)
    save('cic',cic_control())
    save('physical-transfer',physical())
    save('crowded',crowded())


if __name__=='__main__':
    main()
