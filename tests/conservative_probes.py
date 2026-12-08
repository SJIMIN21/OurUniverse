import json
import numpy as np
from engine.model import Config,grid_positions
from tests.conservative_suite import OUT,NAMES,candidate,rms,Production
from tests.conservative_reference import FourierReference


def direct(c,x,targets,soft=2.,cap=None):
    """Independent explicit periodic complex sum, with or without particle cutoff."""
    size=c.particles if cap is None else cap
    modes=np.arange(-size,size+1)
    modes=np.stack(np.meshgrid(modes,modes,modes,indexing='ij'),axis=-1).reshape(-1,3)
    k=modes*(2*np.pi/c.box)
    k2=np.sum(k*k,axis=1)
    use=k2>0
    if cap is None:
        use&=k2<(np.pi*c.particles/c.box)**2
    arr=np.zeros_like(targets)
    for ids in np.array_split(np.flatnonzero(use),1+sum(use)//512):
        group=k[ids]
        delta=np.exp(-1j*x@group.T).sum(0)/c.particles**3
        amp=(1.5j*c.omega_m*delta*np.exp(-soft**2*k2[ids])/k2[ids])[:,None]
        arr+=(np.exp(1j*targets@group.T)@(amp*group)).real
    return arr


def main():
    c=Config(64,32,.315,16)
    rng=np.random.default_rng(202)
    x=(32+rng.normal(0,2,(128,3)))%64
    ref=direct(c,x,x)
    target=FourierReference(c).evaluate(x)[0]
    assert rms(ref-target)/rms(ref)<1e-10
    soft=direct(c,x,x[:8],cap=26)
    q=grid_positions(16,64)+.37
    rows=[]
    directions=rng.normal(size=(8,*x.shape))
    sites=rng.uniform(1.,5.,(64,3))
    for name in NAMES+['production']:
        solver=Production(c) if name=='production' else candidate(c,name)
        # Production density assumes a complete box and normalizes partial input by its sample mean.
        # Use complete particle arrays for consistency and symmetry comparisons.
        full_x=(q+rng_static(q.shape))%64
        g,_=solver.evaluate(full_x)
        errors=[]
        for direction in directions:
            v=np.zeros_like(q)
            v[:128]=direction
            eps=1e-5
            u1=solver.evaluate((full_x+eps*v)%64)[1]
            u0=solver.evaluate((full_x-eps*v)%64)[1]
            fd=(u1-u0)/(2*eps)
            applied=-np.sum(g*v)/len(q)
            errors.append([fd,applied])
        fd,applied=np.array(errors).T
        shifted=[rms(solver.evaluate((full_x+offset)%64)[0]-g)/rms(g) for offset in ((.13,.42,.67),(.51,.05,.13),(1.,1.,1.))]
        self_forces=[]
        for site in sites:
            if name=='production':
                # Correct single-source strength to one particle's mass.
                single=solver.evaluate(site[None,:])[0][0]/c.particles**3
            else:
                single=solver.evaluate(site[None,:])[0][0]
            self_forces.append(np.linalg.norm(single))
        gains=[]
        for mode in ((3,0,0),(2,2,1),(0,3,0)):
            kv=np.array(mode)*2*np.pi/64
            disp=.001*np.sin(q@kv)[:,None]*kv/np.linalg.norm(kv)
            gp=solver.evaluate(q+disp)[0]
            gm=solver.evaluate(q-disp)[0]
            expected=1.5*c.omega_m*np.exp(-4*(kv@kv))*disp
            gains.append(np.sum(.5*(gp-gm)*expected)/np.sum(expected**2))
        cloud=solver.evaluate(x)[0]
        if name=='production':
            cloud*=len(x)/c.particles**3
        rows.append(dict(name=name,gradient_relative=np.linalg.norm(fd-applied)/np.linalg.norm(fd),
             mean_force=np.linalg.norm(g.mean(axis=0))/rms(g),self_absolute_max=max(self_forces),
             translation_relative=shifted,orientation_gains=gains,cloud_matched=rms(cloud-ref)/rms(ref),
             cloud_soft_no_cut=rms(cloud[:8]-soft)/rms(soft)))
    (OUT/'probes.json').write_text(json.dumps(dict(nufft_check=rms(target-ref)/rms(ref),
        cloud_bandwidth_effect=rms(ref[:8]-soft)/rms(soft),candidates=rows),indent=2)+'\n')


def rng_static(shape):
    return np.random.default_rng(123).normal(0,.2,shape)


if __name__=='__main__':
    main()
