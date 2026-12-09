"""Full-amplitude, equal-force-law single-machine and regional experiments."""
import json
from pathlib import Path
from time import perf_counter
import numpy as np
from scipy.special import erfc
from engine.treepm_research import TreePM,PairRegions
from engine.initial import initial_state
from engine.model import Config
from engine.conservative import Candidate
from engine.locality import Kernel
from engine.regional import masks
from tests.conservative_reference import FourierReference
from tests.conservative_suite import evolution
from benchmarks.native_window_control import compare
from benchmarks.audit_energy import measure

OUT=Path('results/phase-3f')
C=Config(64,32,.315,8)
TABLE=np.loadtxt('results/run/linear-z0.txt')


class PeriodicReference:
    """All pairs inside half the box plus unassigned nonuniform Fourier sum."""
    def __init__(self,scale=3.5):
        self.scale=scale
        self.fourier=FourierReference(C,scale,cutoff=1.55)
        self.i,self.j=np.triu_indices(C.particles**3,1)

    def evaluate(self,x):
        g,w=self.fourier.evaluate(x)
        dx=x[self.j]-x[self.i]
        dx-=C.box*np.rint(dx/C.box)
        r=np.linalg.norm(dx,axis=1)
        keep=r<C.box/2
        i,j=self.i[keep],self.j[keep]
        dx,r=dx[keep],r[keep]
        u=r/(2*self.scale)
        gm=1.5*C.omega_m*(C.box/C.particles)**3/(4*np.pi)
        charge=erfc(u)+2*u*np.exp(-u*u)/np.sqrt(np.pi)
        depth=erfc(u)/r
        h=2.8*.2
        core=r<h
        if np.any(core):
            # Integrate the normalized cubic spline density, independently of
            # the pair operator's closed-form force and potential polynomials.
            from scipy.special import roots_legendre,erf
            nodes,weights=roots_legendre(5)
            def integ(lo,hi,power):
                v=lo[:,None]+(hi-lo)[:,None]*(nodes+1)/2
                rho=np.where(v<.5,1-6*v*v+6*v**3,2*(1-v)**3)
                return 16*(hi-lo)*((rho*v**power)@weights)
            v=r[core]/h
            mid=np.minimum(v,.5)
            m=integ(v*0,mid,2)+integ(mid,v,2)
            mid=np.maximum(v,.5)
            shell=integ(v,mid,1)+integ(mid,v*0+1,1)
            charge[core]+=m-1
            depth[core]=(m-erf(u[core]))/r[core]+shell/h
        v=gm*dx*(charge/r**3)[:,None]
        g+=np.stack([np.bincount(i,weights=t,minlength=len(x))-np.bincount(j,weights=t,minlength=len(x)) for t in v.T],axis=1)
        return g,w-gm*depth.sum()/len(x)


def errors(g,ref):
    norm=np.sqrt(np.mean(np.sum(ref**2,axis=1)))
    diff=np.linalg.norm(g-ref,axis=1)/norm
    return dict(rms=float(np.sqrt(np.mean(diff**2))),maximum=float(diff.max()))


def ablations(x):
    rows=[]
    for order in (3,4):
        for label,s,comp,cut in [('baseline',2.5,True,16),('zero smoothing',0.,True,16),
                                  ('uncompensated',2.5,False,16),('particle cutoff',2.5,True,4)]:
            op=Candidate(C,order,False,smoothing=s,cutoff=cut*2*np.pi/64)
            k=np.fft.fftfreq(C.mesh)
            window=np.sinc(k)**(2*order)
            if not comp:
                op.green*=window[:,None,None]*window[None,:,None]*window[None,None,:]
            g=op.evaluate(x)[0]
            if label=='baseline':
                base=g
            rows.append(dict(order=order,case=label,change=errors(g,base)))
    return rows


def test_seed(seed):
    s=initial_state(C,.02,seed,TABLE)
    ticks=np.geomspace(.02,1,129)
    reference=PeriodicReference()
    truth,ref_li=evolution(s,ticks,C,reference)
    op=TreePM(C,3,2.5,12.5,.2)
    full,full_li=evolution(s,ticks,C,op)
    rows=[]
    D=Kernel(C,'D',2.5,12.5)
    for idx in [0,32,64,96,128]:
        x=truth[idx].x
        gf=reference.evaluate(x)[0]
        fields={'D':D.force(x,D.long)+D.force(x,D.short),'TSC':op.evaluate(x)[0],
                'PCS':TreePM(C,4,2.5,12.5,.2).evaluate(x)[0],
                'independent split check':PeriodicReference(4.).evaluate(x)[0]}
        rows.append(dict(a=truth[idx].a,**{k:errors(g,gf) for k,g in fields.items()}))
    out=dict(seed=seed,reference_li=ref_li,serial_li=full_li,
             serial_vs_reference=compare(full[-1],truth[-1],C),forces=rows,
             ablations=ablations(truth[-1].x),regions=[])
    cases=[(128,2,16,3),(128,1,16,3),(128,4,16,3),(256,4,16,3),
           (128,2,6,3),(128,2,24,3),(128,2,16,4)]
    for steps,stride,buffer,order in cases if seed==42 else cases[:1]:
        op=TreePM(C,order,2.5,12.5,.2)
        runner=PairRegions(op,2,buffer)
        t=np.geomspace(.02,1,steps+1)
        y=s
        field=None
        energies=[]
        forces=[]
        start=perf_counter()
        for i in range(0,steps+1,stride):
            g,w=op.evaluate(y.x)
            energies.append(dict(a=y.a,T=np.mean(y.p**2)*1.5/y.a**2,W=w/y.a))
            if i%max(stride,steps//4)==0:
                local=np.empty_like(g)
                for j in range(2):
                    own,inc=masks(y.x,C,j,2,buffer)
                    local[own]=op.pairs(y.x[inc])[0][own[inc]]
                local+=op.pm.evaluate(y.x)[0]
                ref=reference.evaluate(y.x)[0]
                d=abs((y.x[:,0]+16)%32-16)
                bins=[]
                for lo,hi in [(0,2),(2,6),(6,17)]:
                    mask=(d>=lo)&(d<hi)
                    if mask.any():
                        bins.append(errors(local[mask],ref[mask])['rms'])
                forces.append(dict(a=y.a,boundary_rms=bins,**errors(local,ref)))
            if i<steps:
                y,field=runner.step(y,t[i:i+stride+1],field)
        obs=compare(y,truth[-1],C)
        li=measure(energies)
        mom=np.linalg.norm((y.p-s.p).mean(axis=0))/np.sqrt(np.mean(np.sum(y.p**2,axis=1)))
        checks=dict(force=all(f['rms']<.01 and f['maximum']<.05 for f in forces),
                    boundary=all(max(f['boundary_rms'])<.02 for f in forces),
                    power=max(abs(np.array(obs['power_ratio'][:2])-1))<.02,
                    density=obs['density_r']>.999,momentum=mom<1e-6,energy=abs(li['legacy'])<.01,
                    identity=np.array_equal(y.ids,s.ids) and np.array_equal(y.mass,s.mass))
        out['regions'].append(dict(steps=steps,stride=stride,buffer=buffer,order=order,forces=forces,
            energy=li,momentum=mom,vs_reference=obs,vs_serial_TSC=compare(y,full[-1],C),
            elapsed_including_diagnostics=perf_counter()-start,global_solves=runner.solves,
            estimated_bytes=runner.bytes,ghost_copies=runner.ghosts,migrations=runner.migrations,
            gates={k:bool(v) for k,v in checks.items()}))
    (OUT/f'seed-{seed}.json').write_text(json.dumps(out,indent=2)+'\n')


if __name__=='__main__':
    import sys
    test_seed(int(sys.argv[1]))
