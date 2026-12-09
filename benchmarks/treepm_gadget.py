"""Run the pinned Phase 3E binary with the Phase 3F initial state and dense outputs."""
from pathlib import Path
import shutil
import subprocess
import sys
import numpy as np
from benchmarks.external_pm import snapshot
from benchmarks.gadget4.prepare import prepare
from engine.initial import initial_state
from engine.model import Config


def run(root,src):
    c=Config(64,32,.315,8)
    s=initial_state(c,.02,42,np.loadtxt('results/run/linear-z0.txt'))
    root.mkdir()
    ic=root/'ou.h5'
    snapshot(ic,s,c,0.,'IC only')
    dest=root/'native'
    prepare(ic,src,dest)
    par=dest/'param.txt'
    lines=par.read_text().splitlines()
    par.write_text('\n'.join('MaxSizeTimestep .007' if line.split()[:1]==['MaxSizeTimestep'] else line for line in lines)+'\n')
    np.savetxt(dest/'outputs.txt',np.geomspace(.02,1,257))
    cached=Path.home()/'OU-data/phase-3e/native16'
    for path in cached.glob('ewald_table*.dat'):
        shutil.copy(path,dest)
    with (dest/'run.log').open('w') as f:
        subprocess.run([src/'Native16','param.txt'],cwd=dest,stdout=f,stderr=subprocess.STDOUT,check=True)


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]))
