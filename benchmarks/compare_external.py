"""Measure structure and conservation on the native trajectories."""
import argparse
import json
from pathlib import Path
import h5py
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from engine.mesh import density
from engine.model import Config,growth


def read(path, external):
    with h5py.File(path) as f:
        if external:
            group=f['PartType1']
            order=np.argsort(group['ParticleIDs'][:])
            a=float(f['Header'].attrs['Time'])
            x=group['Coordinates'][:][order].astype(float)
            p=group['Velocities'][:][order].astype(float)*a**1.5/100
            w=float(group['Potential'][:].mean())/(2*a*100**2)
            return a,x,p,w,group['ParticleIDs'][:][order]
        return (f.attrs['a'],f['x'][:],f['p'][:],f.attrs['W'],f['ids'][:])


def measure(root,out,n):
    c=Config(64,2*n,.315,n)
    names=['production','TSC-S','PCS-S']
    files={s:sorted((root/f'{s}-{n}').glob('snap-*.h5')) for s in names}
    gadget=sorted((root/f'native{n}'/'output').glob('snapshot_*.hdf5'))
    files['GADGET-4']=gadget
    if any(len(fs)!=9 for fs in files.values()):
        raise ValueError('expected nine snapshots per solver')
    reference='GADGET-4'
    times={s:[read(f,s=='GADGET-4')[0] for f in fs] for s,fs in files.items()}
    k=np.fft.fftfreq(c.mesh)*c.mesh
    shell=np.rint(np.sqrt(k[:,None,None]**2+k[None,:,None]**2+k[None,None,:]**2)).astype(int)
    def field(x):
        rho=density(x,c)
        delta=rho/rho.mean()-1
        pk=np.abs(np.fft.fftn(delta)/delta.size)**2*c.box**3
        power=np.bincount(shell.ravel(),weights=pk.ravel())/np.bincount(shell.ravel())
        return delta,power[1:n//2+1]
    fig,axes=plt.subplots(2,2,figsize=(10,8))
    proj,panels=plt.subplots(1,len(files),figsize=(4*len(files),4),squeeze=False)
    results={}
    for j,(s,fs) in enumerate(files.items()):
        rows=[]
        for path in fs:
            a,x,p,w,ids=read(path,s=='GADGET-4')
            ref=files[reference][int(np.argmin(abs(np.array(times[reference])-a)))]
            ar,xr,_,_,idr=read(ref,reference=='GADGET-4')
            np.testing.assert_allclose(ar,a,rtol=2e-8,atol=0)
            np.testing.assert_array_equal(ids,idr)
            d,pk=field(x)
            dr,pr=field(xr)
            dx=(x-xr+c.box/2)%c.box-c.box/2
            t=float(np.mean(np.sum(p*p,axis=1))/(2*a*a))
            rows.append(dict(a=float(a),reference_a=float(ar),T=t,W=float(w),
                mean_p_norm=float(np.linalg.norm(p.mean(axis=0))),power=pk.tolist(),
                power_ratio=(pk/pr).tolist(),density_r=float(np.corrcoef(d.ravel(),dr.ravel())[0,1]),
                rms_dx=float(np.sqrt(np.mean(np.sum(dx*dx,axis=1))))))
        a=np.array([r['a'] for r in rows])
        t=np.array([r['T'] for r in rows])
        w=np.array([r['W'] for r in rows])
        # Integrated d[a(T+W)]/da = -T.
        terms=(t[1:]+t[:-1])*np.diff(a)/2
        residual=a*(t+w)-a[0]*(t[0]+w[0])+np.r_[0.,np.cumsum(terms)]
        integrand=2*t+w
        log_a=np.log(a)
        integrated=np.r_[0.,np.cumsum(.5*(integrand[1:]+integrand[:-1])*np.diff(log_a))]
        denom=np.r_[0.,np.cumsum(.5*(abs(integrand[1:])+abs(integrand[:-1]))*np.diff(log_a))]
        p0=read(fs[0],s=='GADGET-4')[2].mean(axis=0)
        for i,(r,v) in enumerate(zip(rows,residual)):
            r['energy_residual']=float(v)
            r['historical_normalized_LI']=float((t[i]+w[i]-t[0]-w[0]+integrated[i])/denom[i]) if i else None
            momenta=read(fs[i],s=='GADGET-4')[2]
            r['normalized_momentum_drift']=float(np.linalg.norm(momenta.mean(axis=0)-p0)
                                                 /np.sqrt(np.mean(np.sum(momenta**2,axis=1))))
        mass_edges=np.array([100,200,400,800,1600,3200,6400,12800,25600,51200])
        edges=cKDTree(x%c.box,boxsize=c.box).query_pairs(.2*c.box/n,output_type='ndarray')
        graph=coo_matrix((np.ones(len(edges),bool),edges.T),shape=(len(x),len(x)))
        _,labels=connected_components(graph,directed=False)
        counts=np.histogram(np.bincount(labels),mass_edges)[0]
        # Use the same GADGET unit constants as the mass conversion in prepare.py.
        unit_mass=.315*3*100**2*c.box**3/(8*np.pi*(6.6738e-8*1.989e43/(3.085678e24*1e10))*len(x))*1e10
        rows[-1]['fof']=dict(linking_length_fraction=.2,mass_edges_msun_h=(mass_edges*unit_mass).tolist(),
                             counts=counts.tolist(),dn_dlnM=(counts/c.box**3/np.diff(np.log(mass_edges))).tolist())
        results[s]=rows
        lin=np.array([growth(v,c)[0] for v in a])
        axes[0,0].plot(a,[r['power'][0]/rows[0]['power'][0]/g**2 for r,g in zip(rows,lin/lin[0])],label=s)
        axes[0,1].plot(np.arange(1,len(pk)+1)*2*np.pi/c.box,rows[-1]['power_ratio'],label=s)
        axes[1,0].plot(a,[r['density_r'] for r in rows],label=s)
        axes[1,1].plot(a,residual,label=s)
        panels[0,j].imshow(np.log10(np.maximum(.1,1+d.mean(axis=2))),vmin=-1,vmax=1,origin='lower')
        panels[0,j].set_title(s)
    for ax,title in zip(axes.flat,['Fundamental shell growth / linear prediction','Final raw CIC power / '+reference,'Density correlation with '+reference,'Integrated Layzer–Irvine residual']):
        ax.set_title(title)
        ax.set_xlabel('k [h/Mpc]' if ax==axes[0,1] else 'scale factor')
        ax.legend(fontsize=8)
    out.mkdir(parents=True,exist_ok=True)
    fig.tight_layout()
    fig.savefig(out/f'diagnostics-{n}.png')
    proj.savefig(out/f'projections-{n}.png')
    (out/f'comparison-{n}.json').write_text(json.dumps(dict(reference=reference,series=results),indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('n',type=int)
    measure(**vars(p.parse_args()))
