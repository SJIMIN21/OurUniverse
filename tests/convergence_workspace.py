"""Fresh subprocess per benchmark, timed integration only; peak RSS is whole process."""
import json
import subprocess
import sys
import tempfile
from time import perf_counter
import numpy as np
from engine.regional import Regional
from engine.locality import Kernel
from engine.model import Config,State,grid_positions
from engine.initial import initial_state
from distributed.local import peak_mib
from tests.convergence_d import OUT,TABLE


def one(n,domains,local,path):
    c=Config(64,2*n,.315,n)
    s=initial_state(c,.02,43,TABLE)
    ids=s.ids
    k=Kernel(c,'D',2.,8.)
    reg=Regional(k,domains,12,local)
    grid=np.geomspace(.02,.04,9)
    f=None
    start=perf_counter()
    snapshots=[]
    for i in range(0,8,2):
        s,f=reg.step(s,grid[i:i+3],f)
        assert np.array_equal(s.ids,ids)
        snapshots.append((s.x.copy(),s.p.copy()))
    elapsed=perf_counter()-start
    mem=peak_mib()
    np.save(path,snapshots)
    print(json.dumps(dict(n=n,domains=domains,local=local,seconds=elapsed,rss=mem,bytes=reg.bytes,
                          ghosts=reg.ghosts,migrations=reg.migrations,planes=reg.max_planes)))


def main():
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        for n in (16,32):
            for domains in (2,4,8):
                data=[]
                for local in (0,1):
                    path=f'{tmp}/trajectory.npy'
                    row=json.loads(subprocess.check_output([sys.executable,'-m',__spec__.name,
                          str(n),str(domains),str(local),path],text=True))
                    data.append(np.load(path))
                    rows.append(row)
                maxerr=np.max(abs(data[0]-data[1]),axis=(0,2,3)).tolist()
                rows[-1]['max_x_p_difference']=maxerr
                assert max(maxerr)<1e-10
                (OUT/'workspace.json').write_text(json.dumps(rows,indent=2)+'\n')
    c=Config(64,32,.315,16)
    q=grid_positions(16,64)+.02
    p=np.zeros_like(q)
    p[:,0]=1.
    grid=np.geomspace(.02,.04,5)
    for domain in (2,4,8):
        s=State(q,p,.02)
        reg=Regional(Kernel(c,'D',4.,8.),domain,12)
        s,_=reg.step(s,grid)
        assert reg.migrations and np.array_equal(s.ids,np.arange(len(q))) and np.all(s.mass==1)
        print(domain,reg.migrations)


if __name__=='__main__':
    if len(sys.argv)==1:
        main()
    else:
        one(int(sys.argv[1]),int(sys.argv[2]),bool(int(sys.argv[3])),sys.argv[4])
