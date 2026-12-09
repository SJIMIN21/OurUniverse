"""Measure each private tile in a fresh process; no global mesh is created there."""
import json
from pathlib import Path
import resource
import subprocess
import sys
from tempfile import TemporaryDirectory
import numpy as np
from research.scalable_regional import tile
from engine.treepm_research import TreePM
from engine.model import Config,coefficient
from engine.regional import masks


class LocalPairs:
    pairs=TreePM.pairs

    def __init__(self,c):
        self.c,self.h,self.cut,self.scale=c,.56,12.5,2.5


def worker(path):
    data=np.load(path)
    c=Config(96,48,.315,12)
    rss=lambda:resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(2**20 if sys.platform=='darwin' else 1024)
    before=rss()
    tile(LocalPairs(c),data['x'],data['p'],data['long'],data['own'],float(data['a']),float(data['b']),float(data['eta']),
         dict(short_calls=0,substeps=0,rejected=0))
    print(json.dumps(dict(peak_rss_mib=rss(),baseline_mib=before)))


def measure():
    from tests.scalable_reference import C,OUT,CACHE
    rows=[]
    with TemporaryDirectory() as tmp:
        for path in sorted(OUT.glob('region-*.json')):
            d=json.loads(path.read_text())
            # Mid-run saved state. Replay the next real outer interval.
            x,p=np.load(CACHE/(path.stem+'.npz'))['samples'][6]
            grid=np.geomspace(.02,1,d['outer']+1)
            i=d['outer']*6//8
            a,b=grid[i:i+2]
            long=TreePM(C,3,2.5,12.5,.2).pm.evaluate(x)[0]
            half=p+coefficient(a,(a+b)/2,2,C)*long
            for j in (0,1):
                own,inc=masks(x,C,j,2,d['buffer'])
                batch=Path(tmp)/'tile.npz'
                np.savez(batch,x=x[inc],p=half[inc],long=long[inc],own=own[inc],a=a,b=b,eta=d['eta'])
                m=json.loads(subprocess.check_output([sys.executable,'-m','tests.scalable_memory',str(batch)]))
                rows.append(dict(case=path.name,worker=j,included=int(inc.sum()),a=a,**m))
    (OUT/'worker-memory.json').write_text(json.dumps(rows,indent=2)+'\n')


if __name__=='__main__':
    if len(sys.argv)>1:
        worker(sys.argv[1])
    else:
        measure()
