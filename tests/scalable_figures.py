import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from tests.scalable_reference import OUT


def main():
    fig,axes=plt.subplots(1,3,figsize=(13,4))
    cases=json.loads((OUT/'acceptance.json').read_text())
    for seed,group in cases.items():
        for row in group['cases']:
            d=json.loads((OUT/row['file']).read_text())
            if d['buffer']==13.5 and d['eta']==.01:
                axes[0].scatter(d['bytes']/1e6,1-row['series'][-1]['density_r'],
                                marker='o' if row['passed'] else 'x',label=f"{seed}, {d['outer']}")
    axes[0].set(xlabel='Payload [MB]',ylabel='1 − final density correlation',yscale='log')
    axes[0].legend(fontsize=7)
    geometry=json.loads((OUT/'geometry.json').read_text())['box']
    for domains in (2,4):
        rows=[r for r in geometry if r['domains']==domains and r['buffer']==13.5 and r['cut']==12.5]
        axes[1].plot([r['L']/domains for r in rows],
                     [sum(a['included'] for a in r['regions'])/r['n']**3-1 for r in rows],'o-',label=f'{domains} slabs')
    axes[1].set(xlabel='Slab width [Mpc/h]',ylabel='Ghosts per owned particle')
    axes[1].legend()
    for seed,group in cases.items():
        row=next(v for v in group['cases'] if v['file']==f'region-{seed}-128-0.01-13.5.json')
        axes[2].semilogx([r['a'] for r in row['series']],[r['position_rms'] for r in row['series']],'.-',label=seed)
    axes[2].set(xlabel='Scale factor',ylabel='RMS displacement vs serial [Mpc/h]')
    axes[2].legend()
    fig.tight_layout()
    fig.savefig(OUT/'scaling.png')


if __name__=='__main__':
    main()
