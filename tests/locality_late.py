"""Late-time physical-field diagnostics on common serial particle positions."""
import numpy as np
from engine.locality import Kernel
from engine.mesh import density,force,stencil
from tests.kernel_locality import trial,measure,rms,save


if __name__=='__main__':
    c,t,ref=trial(44,amp=1.,steps=64,end=1.)
    x=ref[-1].x
    rho=density(x,c).ravel()
    sampled=sum(w*rho[idx] for idx,w in stencil(x,c))/rho.mean()
    high=sampled>=np.quantile(sampled,.95)
    baseline=force(x,c)
    rows=[]
    for kind in 'ABCD':
        k=Kernel(c,kind,4.,12.)
        full=k.force(x,k.long)+k.force(x,k.short)
        r=measure(ref,c,t,kind,12,12,2)
        rows.append(dict(seed=44,dense_min_ratio=sampled[high].min(),dense_n=int(high.sum()),
                         late_dense_force_delta=rms((full-baseline)[high])/rms(baseline[high]),**r))
        save('late-all-kernels',rows)
