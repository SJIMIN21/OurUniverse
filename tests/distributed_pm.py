import json
from pathlib import Path
from time import perf_counter

import numpy as np
from distributed.local import Coordinator,peak_mib
from engine.initial import initial_state
from engine.mesh import density,wavevectors
from engine.model import Config
from engine.step import advance
from engine.storage import load,save
from visualization.export_snapshot import export

OUT=Path('results/phase-2a')


class KillAfterSend:
    """Interrupt one assigned child after the first complete request is delivered."""
    def __init__(self,proc,pipe):
        self.proc,self.pipe=proc,pipe

    def send_bytes(self,data):
        self.pipe.send_bytes(data)
        self.proc.kill()
        self.proc.join()

    def __getattr__(self,name):
        return getattr(self.pipe,name)


def shells(s,c):
    rho=density(s.x,c)
    power=abs(np.fft.fftn(rho/rho.mean()-1)/rho.size)**2*c.box**3
    modes=np.sqrt(wavevectors(c)[0])*c.box/(2*np.pi)
    mask=(modes>0)&(modes<=c.particles/2)
    bins=np.rint(modes[mask]).astype(int)
    return np.bincount(bins,weights=power[mask])[1:]/np.bincount(bins)[1:]


def main():
    c=Config()
    grid=np.geomspace(.02,.04,21)
    table=np.loadtxt('results/run/linear-z0.txt')*[1.,.01]
    initial=initial_state(c,grid[0],42,table)
    run=OUT/'run'
    run.mkdir(exist_ok=True)
    save(run/'initial.h5',initial,c,0,grid)
    serial=[initial]
    start=perf_counter()
    for a in grid[1:]:
        serial.append(advance(serial[-1],a,c))
    report=dict(serial_compute_seconds=perf_counter()-start)
    reference_power=[shells(s,c) for s in serial]
    for recovery in (False,True):
        coord=Coordinator(c)
        assert len({p.pid for p,_ in coord.slots})==2
        s=initial
        rows=[]
        elapsed=0.
        try:
            for i,a in enumerate(grid[1:],1):
                if recovery and i==6:
                    proc,pipe=coord.slots[0]
                    coord.slots[0]=(proc,KillAfterSend(proc,pipe))
                start=perf_counter()
                s=coord.advance(s,a)
                save(run/'state.h5',s,c,i,grid)
                elapsed+=perf_counter()-start
                ref=serial[i]
                dx=s.x-ref.x
                dx-=c.box*np.rint(dx/c.box)
                errors=[float(np.max(abs(dx))),float(np.max(abs(s.p-ref.p))),
                        float(np.max(abs(shells(s,c)/reference_power[i]-1)))]
                assert s.step==ref.step and s.a==ref.a
                assert np.array_equal(s.ids,ref.ids) and np.array_equal(s.mass,ref.mass)
                assert np.all(np.array(errors)<[1e-10,1e-10,1e-9]),errors
                rows.append(errors)
            task=next(iter(coord.accepted))
            assert not coord.accept(task,task)
            assert len(coord.accepted)==8*(len(grid)-1)
            assert coord.metrics['retries']==int(recovery)
            report['recovery' if recovery else 'normal']=dict(
                **coord.metrics,steps=rows,seconds_including_checkpoint=elapsed,
                driver_peak_mib=peak_mib(),accepted=len(coord.accepted))
        finally:
            coord.close()
    loaded,_,_,_=load(run/'state.h5')
    assert np.array_equal(loaded.x,s.x)
    for source in (Path('results/run'),run):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            dest=export(source,Path(folder))
            manifest=json.loads((dest/'manifest.json').read_text())
            data=load(source/'state.h5')[0]
            for lod in manifest['lods']:
                ids=np.fromfile(dest/lod['ids'],dtype='<u4')
                pos=np.fromfile(dest/lod['positions'],dtype='<f4').reshape(-1,3)
                expected=(data.x[ids]/manifest['box_mpc_h']).astype('<f4')%1.
                assert np.array_equal(expected,pos)
    (OUT/'measurements.json').write_text(json.dumps(report,indent=2)+'\n')
    for mode in ('normal','recovery'):
        print(mode,np.max(report[mode]['steps'],axis=0),report[mode]['retries'])


if __name__=='__main__':
    main()
