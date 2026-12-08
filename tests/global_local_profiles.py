"""Force truncation without domains, spatial error profile and kernel tails."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from engine.global_local import Split
from engine.mesh import force
from engine.storage import load
from tests.global_local import OUT,rms,direction


def main():
    s,c,_,_=load(Path('results/phase-2a/run/initial.h5'))
    g=force(s.x,c)
    norm=rms(g)
    results=[]
    d=np.minimum(s.x[:,0]%(c.box/2),c.box/2-s.x[:,0]%(c.box/2))
    for cutoff in (4,8,16,32,56):
        split=Split(c,2.,cutoff)
        full=split.force(s.x,split.long)+split.force(s.x,split.short)
        error=full-g
        tiled=direction(s,c,split,12)-g
        results.append(dict(cutoff=cutoff,full_rms=rms(error)/norm,
                            full_peak=np.max(np.linalg.norm(error,axis=1))/norm,
                            tiled_bins=[rms(tiled[(lo<=d)&(d<hi)])/norm for lo,hi in ((0,2),(2,8),(8,17))]))
    (OUT/'force-profiles.json').write_text(json.dumps(results,indent=2)+'\n')
    fig,axes=plt.subplots(1,2,figsize=(10,4),layout='constrained')
    cut,tail=np.loadtxt(OUT/'impulse.txt').T
    axes[0].plot(cut,100*tail,'o-')
    axes[0].set(xlabel='Radius [Mpc/h]',ylabel='Short-kernel L2 norm outside radius (%)')
    for row in results[:3]:
        axes[1].plot(['0–2','2–8','8–16'],100*np.array(row['tiled_bins']),'o-',label=str(row['cutoff']))
    axes[1].legend(title='Cut [Mpc/h]')
    axes[1].set(xlabel='Distance to slab edge [Mpc/h]',ylabel='Force RMS error (% of global RMS)')
    fig.savefig(OUT/'profiles.png',dpi=150)


if __name__=='__main__':
    main()
