import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from tests.conservative_suite import OUT,NAMES


def read(name):
    return json.loads((OUT/(name+'.json')).read_text())


if __name__=='__main__':
    rows=read('development')
    fig,axes=plt.subplots(1,3,figsize=(13,4),layout='constrained')
    for ax,field,label,limit in zip(axes,['li','momentum','force'],['Absolute LI residual','Normalized momentum drift','Force RMS error'],[.01,1e-6,.01]):
        for i,name in enumerate(NAMES):
            vals=[abs(r[field]) if field!='force' else max(f[1] for f in r['forces']) for r in rows if r['name']==name]
            ax.scatter(np.full(len(vals),i),vals,s=15,alpha=.65)
        ax.axhline(limit,color='red',ls='--')
        ax.set(yscale='log',xticks=range(6),xticklabels=NAMES,ylabel=label)
        ax.tick_params(axis='x',rotation=45)
    fig.savefig(OUT/'tradeoffs.png',dpi=150)
    fig,axes=plt.subplots(1,2,figsize=(10,4),layout='constrained')
    data=read('convergence')
    for name in NAMES:
        rows=[r for r in data if r['name']==name and r['n']==16]
        for ax,field,points in [(axes[0],'steps',[r for r in rows if r['m']==32]),
                                (axes[1],'m',[r for r in rows if r['steps']==16])]:
            ax.plot([r[field] for r in points],[r['position_error'] for r in points],'o-',label=name)
            ax.set(yscale='log',xlabel=field,ylabel='Analytic growing displacement RMS error')
    axes[1].legend()
    fig.savefig(OUT/'convergence.png',dpi=150)
