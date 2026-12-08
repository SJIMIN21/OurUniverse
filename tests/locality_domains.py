import tracemalloc
from time import perf_counter
import numpy as np
from engine.global_local import membership
from engine.locality import Kernel
from engine.slab_workspace import slab_field
from engine.model import State,coefficient,Config,grid_positions
from tests.kernel_locality import trial,save,rms,measure,reference


def main():
    c,grid,ref=trial(43)
    kernel=Kernel(c,'D',4.,12.)
    x=ref[0].x
    spatial=np.fft.ifftn(kernel.short,axes=(1,2,3)).real
    workspace=[]
    for width in (16,8,4):
        own=x[:,0]<width*2
        for strategy in ('full','slab'):
            tracemalloc.start()
            start=perf_counter()
            for _ in range(3):
                if strategy=='full':
                    f=kernel.force(x,kernel.short)[own]
                    expected=f.copy()
                else:
                    f=sum(slab_field(x-o,x[own]-o,c,spatial,0,width,12.) for o in (0.,1.))*.5
            seconds=(perf_counter()-start)/3
            _,peak=tracemalloc.get_traced_memory()
            tracemalloc.stop()
            workspace.append(dict(width=width,strategy=strategy,seconds=seconds,peak_bytes=peak,
                                  error=rms(f-expected)/rms(expected)))
    save('workspace',workspace)
    rows=[]
    for speed in (0.,.25):
        s=State(x,ref[0].p+np.array([speed,0,0]),grid[0])
        path=reference(s,c,grid)
        for buf in (6,12,16):
            result=measure(path,c,grid,'D',12,buf,2)
            # Directly track ghost errors at the end of the first local interval.
            def rollout(inc):
                xx=s.x[inc].copy()
                v=s.p[inc]+coefficient(grid[0],(grid[0]+grid[2])/2,2,c)*long[inc]
                for a,b in zip(grid[:2],grid[1:3]):
                    mid=(a+b)/2
                    v+=coefficient(a,mid,2,c)*kernel.force(xx,kernel.short)
                    xx=(xx+coefficient(a,b,3,c)*v)%c.box
                    v+=coefficient(mid,b,2,c)*kernel.force(xx,kernel.short)
                return xx
            long=kernel.force(s.x,kernel.long)
            own,inc=membership(x,c.box,0,buf)
            truth=rollout(np.ones(len(x),bool))
            dx=rollout(inc)-truth[inc]
            dx-=c.box*np.rint(dx/c.box)
            rows.append(dict(speed=speed,ghost_dx_rms=rms(dx[~own[inc]]),owner_dx_rms=rms(dx[own[inc]]),**result))
    save('migration',rows)
    convergence=[]
    for n,m,steps in ((16,32,8),(16,32,16),(16,32,32),(16,48,16),(24,48,16),(32,64,16)):
        c=Config(64,m,1.,n)
        q=grid_positions(n,c.box)+.23
        disp=np.zeros_like(q)
        disp[:,0]=.001*np.sin(2*np.pi*q[:,0]/c.box)
        t=np.geomspace(.02,.04,steps+1)
        state=State((q+t[0]*disp)%64,t[0]**1.5*disp,t[0])
        from engine.global_local import outer_step,Counts
        k=Kernel(c,'D',4.,12.)
        field=None
        for i in range(0,steps,2):
            state,field=outer_step(state,t[i:i+3],k,12.,Counts(),field)
        dx=state.x-q
        dx-=64*np.rint(dx/64)
        convergence.append(dict(n=n,m=m,steps=steps,error=rms(dx-t[-1]*disp)/rms(t[-1]*disp)))
    save('matched-mode',convergence)


if __name__=='__main__':
    main()
