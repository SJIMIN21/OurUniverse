import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from tests.convergence_d import OUT


def read(name):
    return json.loads((OUT/(name+'.json')).read_text())


if __name__=='__main__':
    audit={r['label']:r for r in read('audit')}
    fig,axes=plt.subplots(1,3,figsize=(13,4),layout='constrained')
    for ax,names,key,label in zip(axes,[['coarse-time','native','fine-time'],['native','mesh48','mesh64'],['native','particles24','particles32']],
            ['steps','m','n'],['Time steps','Mesh cells / side','Particles / side']):
        rows=[audit[name] for name in names]
        for field in ('residual','spatial','quadrature','remainder'):
            ax.plot([r[key] for r in rows],[100*abs(r[field]) for r in rows],'o-',label=field)
        ax.axhline(1,color='grey',ls='--')
        ax.set(xlabel=label,ylabel='Absolute normalized contribution (%)',yscale='log')
    axes[0].legend()
    fig.savefig(OUT/'pm-audit.png',dpi=150)
    fig,axes=plt.subplots(1,3,figsize=(14,4),layout='constrained')
    for ax,source in zip(axes,['frequency','late-frequency']):
        data=read(source)
        for reroute in (False,True):
            rows=[r for r in data if r['reroute']==reroute]
            ax.plot([r['outer'] for r in rows],[100*r['rows'][-1]['dp'] for r in rows],'o-',
                    label='High k in short' if reroute else 'Standard D')
        ax.set(xlabel='Outer intervals',ylabel='Final momentum RMS error (%)',yscale='log',title=source)
        ax.legend()
    for row in read('holdout'):
        axes[2].plot([r['a'] for r in row['rows']],[100*r['power'] for r in row['rows']],label=row['label'])
    axes[2].set(xlabel='Scale factor',ylabel='Max shell power discrepancy (%)',xscale='log',title='Full-amplitude holdout')
    axes[2].legend()
    fig.savefig(OUT/'sync.png',dpi=150)
    fig,axes=plt.subplots(1,3,figsize=(13,4),layout='constrained')
    for local in (False,True):
        rows=[r for r in read('workspace') if r['local']==local and r['n']==32]
        for ax,field,label in zip(axes,['seconds','rss','bytes'],['Integration wall time (s)','Process peak RSS (MiB)','Projected particle payload (MB)']):
            ax.plot([r['domains'] for r in rows],[r[field]/(1e6 if field=='bytes' else 1) for r in rows],
                    'o-' if local else 's--',label='Regional FFT' if local else 'Full FFT per slab')
            ax.set(xlabel='Domains',ylabel=label,xticks=[2,4,8])
    axes[0].legend()
    fig.savefig(OUT/'workspaces.png',dpi=150)
    fig,ax=plt.subplots(layout='constrained')
    for r in read('sweep'):
        ax.scatter(r['bytes']/1e6,r['rows'][-1]['dp']*100)
        ax.annotate(r['label'],(r['bytes']/1e6,r['rows'][-1]['dp']*100),fontsize=7,rotation=20)
    ax.set(xlabel='Projected particle payload (MB)',ylabel='Final momentum RMS error (%)',yscale='log')
    fig.savefig(OUT/'accuracy-bytes.png',dpi=150)
