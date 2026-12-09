"""Box-size, mass sampling, force resolution, pair workload and slab overlap controls."""
import json
from itertools import product
from time import perf_counter
import numpy as np
from scipy.signal import resample
from scipy.spatial import cKDTree
from engine.model import Config,grid_positions
from engine.regional import masks
from tests.scalable_reference import C,CACHE,OUT,initial,TreePM


def geometry(c,x,domains,buffer,cut):
    op=TreePM(c,3,2.5,cut,.2)
    g=op.pairs(x)[0]
    scale=np.sqrt(np.mean(np.sum((g+op.pm.evaluate(x)[0])**2,axis=1)))
    tree=cKDTree(x,boxsize=c.box)
    pairs=(tree.count_neighbors(tree,cut)-len(x))//2
    regions=[]
    for j in range(domains):
        own,inc=masks(x,c,j,domains,buffer)
        tic=perf_counter()
        f=op.pairs(x[inc])[0]
        elapsed=perf_counter()-tic
        error=np.linalg.norm(f[own[inc]]-g[own],axis=1)
        regions.append(dict(owner=int(own.sum()),included=int(inc.sum()),pair_s=elapsed,
                            rms=float(np.sqrt(np.mean(error**2))/scale),maximum=float(error.max()/scale)))
    return dict(L=c.box,n=c.particles,mesh=c.mesh,cut=cut,buffer=buffer,domains=domains,
                full_pairs=int(pairs),all_possible=len(x)*(len(x)-1)//2,regions=regions)


def main():
    x=np.load(CACHE/'42-1024.npz')['samples'][-1,0]
    rows=[]
    for copies in (1,2):
        c=Config(C.box*copies,C.mesh*copies,.315,C.particles*copies)
        pos=np.concatenate([x+C.box*np.array(o) for o in product(range(copies),repeat=3)])
        for domains in (2,4):
            for cut,buffer in ((12.5,13.5),(12.5,6.),(10.,13.5)):
                rows.append(geometry(c,pos,domains,buffer,cut))
    # Fixed box, same band-limited ZA displacements on two particle lattices.
    s=initial(C,42)
    q=grid_positions(C.particles,C.box)
    disp=((s.x-q+C.box/2)%C.box-C.box/2).reshape((C.particles,)*3+(3,))
    mass=[]
    for n in (12,24):
        d=disp
        for axis in range(3):
            d=resample(d,n,axis=axis)
        pos=(grid_positions(n,C.box)+d.reshape(-1,3))%C.box
        c=Config(C.box,48,.315,n)
        op=TreePM(c,3,2.5,12.5,.2)
        tic=perf_counter()
        g=op.evaluate(pos)[0].reshape(n,n,n,3)[::n//12,::n//12,::n//12]
        elapsed=perf_counter()-tic
        if n==12:
            coarse=g
        mass.append(dict(n=n,seconds=elapsed,force_change=np.linalg.norm(g-coarse)/np.linalg.norm(coarse)))
    controls=[]
    for mesh,epsilon in [(48,.2),(96,.2),(48,.1)]:
        op=TreePM(Config(96,mesh,.315,12),3,2.5,12.5,epsilon)
        tic=perf_counter()
        g=op.evaluate(x)[0]
        if not controls:
            baseline=g
        controls.append(dict(mesh=mesh,epsilon=epsilon,seconds=perf_counter()-tic,
                             force_change=np.linalg.norm(g-baseline)/np.linalg.norm(baseline)))
    (OUT/'geometry.json').write_text(json.dumps(dict(box=rows,mass=mass,force_resolution=controls),indent=2)+'\n')


if __name__=='__main__':
    main()
