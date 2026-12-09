"""Render diagnostic panels from recorded Phase 3F experiments."""
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from tests.treepm_matched import OUT


def main():
    seed=json.loads((OUT/'seed-42.json').read_text())
    ext=json.loads((OUT/'external.json').read_text())
    fig,axes=plt.subplots(2,2,figsize=(10,7))
    for name in ('D','TSC','PCS'):
        axes[0,0].semilogy([r['a'] for r in seed['forces']],[r[name]['rms'] for r in seed['forces']],'.-',label=name)
    axes[0,0].set(xlabel='Scale factor',ylabel='Relative force RMS vs periodic spline')
    for r in ext['trajectory']:
        axes[0,1].plot([p['a'] for p in r['samples']],[p['density_r'] for p in r['samples']],'.-',label=str(r['steps'])+' steps')
    axes[0,1].set(xlabel='Scale factor',ylabel='Density correlation with GADGET-4')
    for r in seed['regions'][:3]:
        axes[1,0].scatter(r['estimated_bytes']/2**20,r['vs_reference']['density_r'],label=f"Stride {r['stride']}")
    axes[1,0].set(xlabel='Estimated slab payload [MiB]',ylabel='Final density correlation vs 128-step Ewald')
    vals=list(ext['gadget_energy'].values())
    axes[1,1].semilogx([v['samples'] for v in vals],[100*v['normalized'] for v in vals],'.-',label='GADGET-4')
    axes[1,1].set(xlabel='Energy snapshots',ylabel='Gauge-invariant residual [%]')
    for ax in axes.flat:
        ax.legend()
    fig.tight_layout()
    fig.savefig(OUT/'comparison.png')


if __name__=='__main__':
    main()
