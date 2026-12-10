"""Export compact measurements and plots from completed cosmological runs."""
import argparse
import gzip
import json
from pathlib import Path
import shutil
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from engine.mesh import density,wavevectors
from research.phase3h_runner import config,SHAPES,OUTER


def read(path):
    return json.loads(path.read_text())


def spectrum(x,c):
    delta=density(x,c)
    delta=delta/delta.mean()-1
    k=np.sqrt(wavevectors(c)[0])
    shell=np.rint(k*c.box/(2*np.pi)).astype(int)
    pk=abs(np.fft.fftn(delta)/delta.size)**2*c.box**3
    power=np.bincount(shell.ravel(),weights=pk.ravel())/np.bincount(shell.ravel())
    return delta.mean(axis=2),power[1:c.particles//2+1]


def compact(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    with dst.open('wb') as f,gzip.GzipFile(fileobj=f,mode='wb',mtime=0) as z:
        z.write(json.dumps(read(src),separators=(',',':'),allow_nan=False).encode())


def export(root,out):
    out.mkdir(exist_ok=True,parents=True)
    tables=[]
    for path in sorted(root.glob('n*-seed*')):
        n=int(path.name.split('-')[0][1:])
        seed=int(path.name.split('seed')[1])
        c=config(n)
        for src in path.rglob('*.json'):
            compact(src,out/'raw'/src.relative_to(root).with_suffix('.json.gz'))
        for name,shape in SHAPES.items():
            case=path/name
            checks=sorted(case.glob('acceptance-*.json'))
            if not checks:
                continue
            ac=read(checks[-1])
            m=read(case/'metrics.json')
            cost=ac['costs']
            k=int(np.prod(shape))
            with np.load(case/'states.npz') as f:
                states=f['states']
                a=f['a']
            width=c.box/np.array(shape)
            def owners(x):
                return np.floor(x/width).astype(int)%shape
            moved=[int(np.any(owners(x)!=owners(y),axis=1).sum()) for x,y in zip(states[:-1,0],states[1:,0])]
            workers=[w for row in m['rows'] for w in row['workers']]
            rss=read(case/'memory-control.json')['max_sampled_worker_rss_mib']
            tables.append(dict(seed=seed,n=n,layout=name,workers=k,passed=ac['passed'],gates=ac['gates'],
                **cost,actual_wall_s=read(case/'wall.json')['wall_seconds'],max_worker_rss_mib=rss,
                mean_pairs_per_worker_interval=cost['total_pair_evaluations']/(k*OUTER),
                peak_pairs_per_worker_interval=max(w['pairs'] for w in workers),
                maximum_worker_history_pairs=max(sum(w['pairs'] for w in workers if w['domain']==j) for j in range(k)),
                maximum_worker_history_compute_s=max(sum(w['tile_seconds'] for w in workers if w['domain']==j) for j in range(k)),
                mean_worker_history_compute_s=sum(w['tile_seconds'] for w in workers)/k,
                migration_events=sum(moved),migrations_per_interval=moved,final=ac['series'][-1],
                max_momentum=ac['max_momentum'],force_errors=ac['force_errors']))
            if n==24 and name=='slab2':
                steps=checks[-1].stem.split('-')[-1]
                with np.load(path/f'reference-{steps}'/'samples.npz') as f:
                    ref=f['samples']
                fig,ax=plt.subplots(2,3,figsize=(13,7))
                im=[]
                for i in (0,8):
                    for j,data in enumerate((ref[i,0],states[i*16,0])):
                        proj,power=spectrum(data,c)
                        if i==8:
                            im.append(ax[0,j].imshow(np.log10(np.maximum(1+proj,1e-12)),origin='lower',vmin=-.8,vmax=.8,
                                                      extent=[0,c.box,0,c.box]))
                            ax[0,j].set_title(['Serial reference, z=0','Regional, z=0'][j])
                kv=np.arange(1,c.particles//2+1)*2*np.pi/c.box
                for i in (0,2,4,6,8):
                    _,p=spectrum(states[i*16,0],c)
                    _,q=spectrum(ref[i,0],c)
                    ax[0,2].loglog(kv,p,label=f'z={1/a[i*16]-1:.1f}')
                    ax[0,2].loglog(kv,q,'k:',lw=.8)
                    ax[1,0].plot(kv,100*(p/q-1))
                ax[0,2].set(xlabel='k [h/Mpc]',ylabel='Raw CIC P(k) [(Mpc/h)³]')
                ax[0,2].legend(fontsize=7)
                ax[1,0].set(xlabel='k [h/Mpc]',ylabel='Relative power difference [%]')
                ax[1,1].semilogy(a[1:],[r['momentum'] for r in m['rows']])
                ax[1,1].axhline(1e-6,ls=':',color='black')
                ax[1,1].set(xlabel='Scale factor',ylabel='Normalized mean momentum drift')
                for lo in (0,2,6):
                    vals=[(r['a'],b['rms']) for r in ac['physical_samples'] for b in r.get('bins',[]) if b['low']==lo]
                    if vals:
                        x,y=zip(*vals)
                        ax[1,2].semilogy(x,y,'.',label=f'd ≥ {lo} Mpc/h')
                ax[1,2].set(xlabel='Scale factor',ylabel='Force RMS / reference RMS')
                ax[1,2].legend(fontsize=7)
                fig.tight_layout()
                fig.savefig(out/f'physics-{seed}.png')
                plt.close(fig)
    for row in tables:
        relevant=[v for v in tables if v['seed']==row['seed']]
        baseline=next(v for v in relevant if v['layout']=='slab2' and v['n']==row['n'])
        row['strong_ideal_efficiency_vs_two']=baseline['ideal_parallel_compute_estimate_s']/row['ideal_parallel_compute_estimate_s']*2/row['workers']
        row['strong_accuracy_comparable']=baseline['passed'] and row['passed']
        row['strong_observed_serial_wall_ratio']=baseline['actual_wall_s']/row['actual_wall_s']
        if row['layout']=='weak16':
            small=next(v for v in relevant if v['n']==12 and v['layout']=='slab2')
            row['weak_ideal_efficiency']=small['ideal_parallel_compute_estimate_s']/row['ideal_parallel_compute_estimate_s']
            row['weak_accuracy_comparable']=small['passed'] and row['passed']
            row['weak_observed_serial_wall_ratio']=small['actual_wall_s']/row['actual_wall_s']
    (out/'scaling.json').write_text(json.dumps(tables,indent=2)+'\n')
    fig,axes=plt.subplots(2,2,figsize=(12,8))
    for seed in (42,316927):
        sub=[r for r in tables if r['n']==24 and r['seed']==seed]
        for ax,key,label in zip(axes.flat,['actual_wall_s','ideal_parallel_compute_estimate_s','max_worker_rss_mib','total_payload_bytes'],
                                ['Measured sequential wall [s]','Idealized critical path [s]','Maximum sampled tile RSS [MiB]','Payload estimate [bytes]']):
            ax.plot([r['layout'] for r in sub],[r[key] for r in sub],'.-',label=str(seed))
            ax.set_ylabel(label)
            ax.legend()
    fig.tight_layout()
    fig.savefig(out/'scaling.png')
    plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(12,4),sharey=True)
    for seed,ax in zip((42,316927),axes):
        for r in tables:
            if r['n']!=24 or r['seed']!=seed:
                continue
            src=sorted((root/f'n24-seed{seed}'/r['layout']).glob('acceptance-*.json'))[-1]
            samples=read(src)['physical_samples']
            peaks=[max((v['rms'] for sample in samples for v in sample.get('bins',[]) if v['low']==lo),default=np.nan)
                   for lo in (0,2,6)]
            ax.semilogy(['0–2','2–6','≥6'],peaks,'.-',label=r['layout'])
        ax.axhline(.02,color='k',ls=':')
        ax.set(title=f'Seed {seed}',xlabel='Distance to nearest partition face [Mpc/h]',
               ylabel='Maximum sampled bin RMS / reference RMS')
        ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out/'boundary.png')
    plt.close(fig)
    shutil.copyfile(root/'environment.json',out/'environment.json')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    args=p.parse_args()
    export(args.root,args.out)
