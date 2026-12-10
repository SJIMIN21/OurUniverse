"""Resume verified artifacts, gate regional execution, then run the frozen holdout."""
import argparse
import json
import os
import platform
import sys
from pathlib import Path
from time import perf_counter
from importlib.metadata import version
from research.phase3h_runner import prepare,reference,regional,write_json,SHAPES
from tests.phase3h_factors import run as factor_replay
from tests.phase3h_verify import preflight,check_ic,refs,validate
from tests.phase3h_diagnostics import clock_control,rss_samples
from research.phase3h_runner import config
import numpy as np


def campaign(root):
    preflight()
    root.mkdir(parents=True,exist_ok=True)
    if not (root/'environment.json').exists():
        write_json(root/'environment.json',dict(platform=platform.platform(),python=sys.version,
            packages={k:version(k) for k in ('numpy','scipy','camb','finufft','h5py','matplotlib')},
            threads={k:os.environ.get(k) for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS')}))
    for seed in (42,316927):
        for n in (24,12):
            path=root/f'n{n}-seed{seed}'
            if not (path/'ic.json').exists():
                prepare(root,n,seed)
            check_ic(root,n,seed)
            for steps in (1024,2048,4096):
                dest=path/f'reference-{steps}'
                if not (dest/'metrics.json').exists():
                    reference(root,n,seed,steps)
                if steps>1024:
                    _,result=refs(root,n,seed,steps)
                    result['passed']=bool(result['passed'])
                    check=path/f'convergence-{steps}.json'
                    if not check.exists():
                        write_json(check,result)
                    if result['passed']:
                        break
            else:
                print('Reference did not converge:',path,flush=True)
                continue
            for name in SHAPES if n==24 else ('slab2',):
                dest=path/name
                print('Regional',dest,flush=True)
                if not (dest/'metrics.json').exists():
                    start=perf_counter()
                    regional(root,n,seed,name)
                    write_json(dest/'wall.json',dict(wall_seconds=perf_counter()-start))
                if not (dest/f'acceptance-{steps}.json').exists():
                    validate(root,n,seed,name,steps)
                with np.load(dest/'states.npz') as data:
                    states,a=data['states'],data['a']
                for kind,fn in [('momentum',clock_control),('memory',rss_samples)]:
                    output=dest/f'{kind}-control.json'
                    if not output.exists():
                        write_json(output,fn(config(n),SHAPES[name],states,a))
                if n==24 and name=='slab2':
                    if not (dest/'factorial.json').exists():
                        factor_replay(dest,n)
                    if not (dest/'full-source-memory.json').exists():
                        write_json(dest/'full-source-memory.json',rss_samples(config(n),(1,1,1),states,a))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    campaign(p.parse_args().root)
