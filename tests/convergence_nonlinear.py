"""Periodic softened force evaluated on an evolved, full-amplitude particle cloud."""
import json
import numpy as np
from engine.locality import Kernel
from engine.regional import Regional
from engine.model import Config
from engine.initial import initial_state
from engine.mesh import density,stencil,force
from tests.kernel_locality import reference,rms
from tests.convergence_d import OUT,TABLE


if __name__=='__main__':
    c=Config(64,32,.315,16)
    s=initial_state(c,.02,43,TABLE)
    t=np.geomspace(.02,1,65)
    serial=reference(s,c,t)[-1]
    k=Kernel(c,'D',4.,8.)
    reg=Regional(k,2,12)
    field=None
    for i in range(0,64,2):
        s,field=reg.step(s,t[i:i+3],field)
    x=serial.x
    grids=[density(st.x,c)*(c.mesh/c.particles)**3 for st in (serial,s)]
    rhop=sum(w*grids[0].ravel()[idx] for idx,w in stencil(x,c))
    ids=np.argsort(rhop)[-8:]
    target=np.zeros((8,3))
    low=np.zeros_like(target)
    # Broader physical softening than the mesh operator: s=2 Mpc/h.
    axis=np.arange(-22,23)
    modes=np.stack(np.meshgrid(axis,axis,axis,indexing='ij'),axis=-1).reshape(-1,3)
    modes=modes[np.any(modes,axis=1)]
    for group in np.array_split(modes,len(modes)//256):
        kv=group*2*np.pi/c.box
        k2=np.sum(kv**2,axis=1)
        delta=np.mean(np.exp(-1j*(x@kv.T)),axis=0)
        vector=(1.5j*c.omega_m*np.exp(-4*k2)*delta/k2)[:,None]*kv
        phase=np.exp(1j*(x[ids]@kv.T))
        target+=(phase@vector).real
        use=np.max(abs(group),axis=1)<=18
        low+=(phase[:,use]@vector[use]).real
    report=dict(peak_density_ratios=[g.max() for g in grids],density_correlation=np.corrcoef(*[g.ravel() for g in grids])[0,1],
                ids=ids.tolist(),reference_change=rms(target-low)/rms(target),
                pm_error=rms(force(x,c)[ids]-target)/rms(target),
                d_full_error=rms((k.force(x,k.long)+k.force(x,k.short))[ids]-target)/rms(target))
    (OUT/'nonlinear.json').write_text(json.dumps(report,indent=2)+'\n')
