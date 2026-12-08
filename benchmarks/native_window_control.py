"""Same principal CIC Fourier response, with higher-order assignment."""
import json
from pathlib import Path
from time import perf_counter
import numpy as np
from engine.conservative import Candidate
from engine.initial import initial_state
from engine.mesh import density, force
from engine.model import Config, State, coefficient


def solver(c, order, smoothing, native):
    op = Candidate(c, order, False, smoothing=smoothing)
    k = 2*np.pi*np.fft.fftfreq(c.mesh, d=c.box/c.mesh)
    w = np.sinc(k*c.box/c.mesh/(2*np.pi))**4
    op.green *= (w[:,None,None]*w[None,:,None]*w[None,None,:])**native
    return op


def integrate(s, c, steps, op):
    grid = np.geomspace(s.a, 1., steps+1)
    g, wa = op.evaluate(s.x)
    T = [.5*np.mean(np.sum(s.p**2,axis=1))/s.a**2]
    W = [wa/s.a]
    tic = perf_counter()
    for a in grid[1:]:
        mid = (s.a+a)/2
        p = s.p+coefficient(s.a,mid,2,c)*g
        x = (s.x+coefficient(s.a,a,3,c)*p)%c.box
        x[x==c.box] = 0.
        g, wa = op.evaluate(x)
        s = State(x,p+coefficient(mid,a,2,c)*g,a,s.ids,s.mass,s.step+1)
        T.append(.5*np.mean(np.sum(s.p**2,axis=1))/a**2)
        W.append(wa/a)
    T,W = np.array(T),np.array(W)
    work = 2*T+W
    li = (T[-1]+W[-1]-T[0]-W[0]+np.trapezoid(work,np.log(grid)))/np.trapezoid(abs(work),np.log(grid))
    kinetic = np.trapezoid(T,grid)
    gauge = (grid[-1]*(T[-1]+W[-1])-grid[0]*(T[0]+W[0])+kinetic)/kinetic
    return s,dict(li=float(li),gauge_residual=float(gauge),wall_seconds=perf_counter()-tic)


def compare(s, ref, c):
    d = density(s.x,c)
    r = density(ref.x,c)
    k = np.fft.fftfreq(c.mesh)*c.mesh
    shell = np.rint(np.sqrt(k[:,None,None]**2+k[None,:,None]**2+k[None,None,:]**2)).astype(int)
    def pk(rho):
        p = abs(np.fft.fftn(rho/rho.mean()-1))**2
        return np.bincount(shell.ravel(),weights=p.ravel())[1:c.particles//2+1]/np.bincount(shell.ravel())[1:c.particles//2+1]
    dx = (s.x-ref.x+c.box/2)%c.box-c.box/2
    return dict(position_rms=float(np.sqrt(np.mean(np.sum(dx**2,axis=1)))),density_r=float(np.corrcoef(d.ravel(),r.ravel())[0,1]),power_ratio=(pk(d)/pk(r)).tolist())


def main():
    c=Config(64,32,.315,16)
    table=np.loadtxt('results/run/linear-z0.txt')
    initial=initial_state(c,.02,42,table)
    baseline=solver(c,2,0.,True)
    g=force(initial.x,c)
    equivalence=float(np.linalg.norm(baseline.evaluate(initial.x)[0]-g)/np.linalg.norm(g))
    assert equivalence<1e-12
    rows=[]
    for steps in (96,192):
        ref,stats=integrate(initial,c,steps,baseline)
        rows.append(dict(name='CIC-native',steps=steps,**stats,**compare(ref,ref,c),momentum=float(np.linalg.norm((ref.p-initial.p).mean(axis=0))/np.sqrt(np.mean(np.sum(ref.p**2,axis=1))))))
        for name,order,smoothing,native in [('TSC-native',3,0.,True),('PCS-native',4,0.,True),('TSC-gaussian',3,2.,False)]:
            s,stats=integrate(initial,c,steps,solver(c,order,smoothing,native))
            rows.append(dict(name=name,steps=steps,**stats,**compare(s,ref,c),momentum=float(np.linalg.norm((s.p-initial.p).mean(axis=0))/np.sqrt(np.mean(np.sum(s.p**2,axis=1))))))
            print(name,steps,stats,flush=True)
    out=dict(scope='archived CAMB spectrum; native principal CIC response control; no GADGET trajectory comparison',n=16,mesh=32,seed=42,initial_force_equivalence=equivalence,rows=rows)
    Path('results/phase-3e/native-window-control.json').write_text(json.dumps(out,indent=2)+'\n')


if __name__=='__main__':
    main()
