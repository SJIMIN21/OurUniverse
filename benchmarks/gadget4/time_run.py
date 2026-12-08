"""Time a fresh one-rank process including startup, I/O and finalization."""
import argparse
import json
from pathlib import Path
import resource
import shutil
import subprocess
import sys
from time import perf_counter


def run(source,binary,dest):
    dest.mkdir()
    for name in ['ic.hdf5','outputs.txt','param.txt',next(source.glob('ewald_table*.dat')).name]:
        shutil.copy(source/name,dest/name)
    start=perf_counter()
    with (dest/'run.log').open('w') as log:
        subprocess.run([binary,'param.txt'],cwd=dest,stdout=log,stderr=subprocess.STDOUT,check=True)
    data=dict(wall_seconds=perf_counter()-start,
              peak_mib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/(2**20 if sys.platform=='darwin' else 1024))
    (dest/'timing.json').write_text(json.dumps(data,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('source','binary','dest'):
        p.add_argument(key,type=Path)
    run(**vars(p.parse_args()))
