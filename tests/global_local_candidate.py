"""Follow-up: vary only Gaussian scale, retain original seed, gates and schedule."""
import json
from pathlib import Path
import numpy as np
from engine.initial import initial_state
from engine.step import advance
from engine.storage import load
from tests.global_local import OUT,evaluate


if __name__=='__main__':
    s,c,_,grid=load(Path('results/phase-2a/run/initial.h5'))
    refs=[s]
    for a in grid[1:]:
        refs.append(advance(refs[-1],a,c))
    rows=[evaluate(s,c,grid,refs,8,12,2,scale) for scale in (.5,.25)]
    (OUT/'candidate.json').write_text(json.dumps(rows,indent=2)+'\n')

    holdout=initial_state(c,grid[0],43,np.loadtxt('results/run/linear-z0.txt')*[1.,.01])
    refs=[holdout]
    for a in grid[1:]:
        refs.append(advance(refs[-1],a,c))
    row=evaluate(holdout,c,grid,refs,8,12,2,.25)
    (OUT/'holdout-seed43.json').write_text(json.dumps(row,indent=2)+'\n')
