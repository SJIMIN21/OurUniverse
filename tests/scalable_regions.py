"""Run a regional candidate and audit private short forces at shared outer endpoints."""
import json
import sys
import tracemalloc
from time import perf_counter
import numpy as np
from benchmarks.audit_energy import measure
from engine.regional import masks
from research.scalable_regional import advance_regions,tile
from tests.scalable_reference import C,CACHE,OUT,initial,TreePM


def counters():
    return dict(substeps=0,short_calls=0,rejected=0,peak_fraction=0.,ghosts=0,owners=0,bytes=0)


def run(seed,outer,eta,buffer):
    s=initial(C,seed)
    ini=s
    op=TreePM(C,3,2.5,12.5,.2)
    grid=np.geomspace(.02,1,outer+1)
    long,w=op.pm.evaluate(s.x)
    start=perf_counter()
    compute=0.
    stat=counters()
    energies=[]
    snapshots=[]
    worst=np.zeros(3)
    rss=[]
    for i,a in enumerate(grid):
        if i:
            force=np.empty_like(s.x)
            def observer(j,ids):
                def capture(epoch,x,g):
                    if epoch==a:
                        force[ids]=g
                return capture
            tic=perf_counter()
            s,long,w=advance_regions(op,s,a,long,2,buffer,eta,stat,observer)
            compute+=perf_counter()-tic
            # Evaluate each actually applied endpoint short force at merged owner positions.
            short,v=op.pairs(s.x)
            norms=np.linalg.norm(force-short,axis=1)
            scale=np.sqrt(np.mean(np.sum((long+short)**2,axis=1)))
            distance=abs((s.x[:,0]+C.box/4)%(C.box/2)-C.box/4)
            bins=[norms[(distance>=lo)&(distance<hi)] for lo,hi in ((0,2),(2,6),(6,C.box))]
            worst=np.maximum(worst,[np.sqrt(np.mean(norms**2))/scale,norms.max()/scale,
                                    max(np.sqrt(np.mean(d*d))/scale for d in bins if len(d))])
        else:
            v=op.pairs(s.x)[1]
        energies.append(dict(a=a,T=1.5*np.mean(s.p**2)/a**2,W=(w+v)/a))
        if i%(outer//8)==0:
            snapshots.append((s.x,s.p))
    duration=perf_counter()-start
    # Separate end-state replay, measuring live array allocations and tile scratch per worker.
    for j in range(2):
        own,inc=masks(s.x,C,j,2,buffer)
        tracemalloc.start()
        tile(op,s.x[inc],s.p[inc],long[inc],own[inc],1.,1.0001,eta,counters())
        _,peak=tracemalloc.get_traced_memory()
        tracemalloc.stop()
        rss.append(peak)
    key=f'{seed}-{outer}-{eta}-{buffer}'
    CACHE.mkdir(exist_ok=True)
    np.savez(CACHE/f'region-{key}.npz',samples=snapshots)
    metrics=dict(**stat,outer=outer,seed=seed,eta=eta,buffer=buffer,pm_solves=outer+1,
                 ghost_per_owner=stat['ghosts']/stat['owners'],compute_s=compute,
                 wall_with_audit_s=duration,worker_peak_traced_bytes=rss,energy=measure(energies),
                 endpoint_force_errors=worst.tolist(),identities=bool(np.array_equal(s.ids,ini.ids) and np.array_equal(s.mass,ini.mass)),
                 momentum=np.linalg.norm((s.p-ini.p).mean(axis=0))/np.sqrt(np.mean(np.sum(s.p**2,axis=1))))
    (OUT/f'region-{key}.json').write_text(json.dumps(metrics,indent=2)+'\n')


if __name__=='__main__':
    run(int(sys.argv[1]),int(sys.argv[2]),float(sys.argv[3]),float(sys.argv[4]))
