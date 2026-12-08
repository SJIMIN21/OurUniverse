import json
from pathlib import Path
import numpy as np
from engine.locality import Kernel
from engine.regional import Regional
from engine.model import Config,State,grid_positions
from tests.kernel_locality import measure,trial,rms
from tests.convergence_d import OUT


def reproduce():
    old=Path('results/phase-3b')
    rows=[]
    for seed in (42,43,44,97):
        for amp in (.01,1.):
            c,t,ref=trial(seed,amp=amp)
            row=measure(ref,c,t,'D',12,16,2)
            if seed==97:
                label='holdout-weak' if amp==.01 else 'holdout-original'
                prev=next(r for r in json.loads((old/'holdout.json').read_text()) if r['label']==label)
            else:
                prev=next(r for r in json.loads((old/'development.json').read_text())
                          if r['seed']==seed and r['amp']==amp and r['kind']=='D')
            difference=max(abs(prev[key]-row[key]) for key in ('power','energy','momentum','rms','peak','corr'))
            assert difference<1e-10 and prev['passed']==row['passed']
            rows.append(dict(seed=seed,amp=amp,passed=row['passed'],energy=row['energy'],difference=difference))
    return rows


def physical():
    c=Config(64,32,1.,16)
    q=grid_positions(16,64)+.74
    s=np.zeros_like(q)
    s[:,0]=.001*np.sin(q[:,0]*2*np.pi/64)
    t=np.geomspace(.02,.04,17)
    init=State(q+.02*s,.02**1.5*s,.02)
    reg=Regional(Kernel(c,'D',4,8),2,12)
    state=init
    f=None
    for i in range(0,16,2):
        state,f=reg.step(state,t[i:i+3],f)
    mode_error=rms(state.x-q-.04*s)/rms(.04*s)
    rows=[]
    for name in ('C','C-window','D'):
        kernel=Kernel(c,name,4.,12.)
        def force(x):return kernel.force(x,kernel.long)+kernel.force(x,kernel.short)
        dx=.1*s
        response=(force(q+dx)-force(q-dx))/2
        rows.append(dict(kernel=name,linear_force_error=rms(response-1.5*dx)/rms(1.5*dx)))
    # Independent periodic softened Fourier sum, fixed physical softening = 1 Mpc/h.
    c=Config(64,32,.315,16)
    x=(32+np.random.default_rng(202).normal(0,2,(128,3)))%64
    cap=44
    axis=np.arange(-cap,cap+1)
    modes=np.stack(np.meshgrid(axis,axis,axis,indexing='ij'),axis=-1).reshape(-1,3)
    modes=modes[np.any(modes,axis=1)]
    target=np.zeros((8,3))
    for group in np.array_split(modes,len(modes)//1024):
        k=group*2*np.pi/64
        k2=(k*k).sum(1)
        delta=np.exp(-1j*(x@k.T)).sum(0)/16**3
        vec=(1.5j*c.omega_m*np.exp(-k2)*delta/k2)[:,None]*k
        target+=(np.exp(1j*(x[:8]@k.T))@vec).real
    for row in rows:
        kernel=Kernel(c,row['kernel'],4,12)
        g=kernel.force(x,kernel.long)+kernel.force(x,kernel.short)
        row['cloud_error']=rms(g[:8]-target)/rms(target)
    return dict(growing_displacement_error=mode_error,kernels=rows)


if __name__=='__main__':
    (OUT/'reproduction.json').write_text(json.dumps(reproduce(),indent=2)+'\n')
    (OUT/'physical.json').write_text(json.dumps(physical(),indent=2)+'\n')
