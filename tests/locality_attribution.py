"""Control diagnostic sampling independently of dynamics."""
import numpy as np
from engine.global_local import Counts,outer_step
from engine.locality import Kernel
from tests.kernel_locality import trial,budget,save,measure,rms


def main():
    c,t,ref=trial(43)
    rows=[]
    for kind in ('uncapped-control','A','B'):
        k=Kernel(c,kind,4,56)
        h=np.fft.ifftn(k.short,axes=(1,2,3)).real
        axis=np.fft.fftfreq(c.mesh)*c.box
        r=np.sqrt(axis[:,None,None]**2+axis[None,:,None]**2+axis[None,None,:]**2)
        rows.append(dict(kind=kind,outside={d:np.linalg.norm(h[:,r>d])/np.linalg.norm(h) for d in (4,8,12,16)}))
    save('tail-norm',rows)
    rows=[]
    k=Kernel(c,'D',4,12)
    for stride in (1,2):
        s=ref[0]
        path=[s]
        field=None
        for i in range(0,len(t)-1,stride):
            s,field=outer_step(s,t[i:i+stride+1],k,16,Counts(),field)
            path.append(s)
        rows.append(dict(stride=stride,all_endpoints=budget(path,c),common_endpoints=budget(path[::2//stride],c),
                         final_momentum_error=rms(s.p-ref[-1].p)/rms(ref[-1].p)))
    save('common-time',rows)
    rows=[]
    for amp,end,steps in ((1.,.04,20),(1.,1.,64)):
        c,t,ref=trial(97,amp=amp,n=16,m=32,steps=steps,end=end)
        rows.append(dict(end=end,**measure(ref,c,t,'D',8,12,2)))
    save('partial-holdout',rows)


if __name__=='__main__':
    main()
