"""Collect measured run metrics, verifying the native cosmological IC contract."""
import json
from pathlib import Path
import sys
import h5py
import numpy as np
from benchmarks.compare_external import read


def summarize(root,out):
    perf=[]
    checks=[]
    for n in [16,32]:
        gadget=root/f'native{n}'
        a,x,p,w,ids=read(gadget/'output/snapshot_000.hdf5',True)
        with h5py.File(gadget/'ic.hdf5') as initial, h5py.File(gadget/'output/snapshot_000.hdf5') as snap:
            for k in ['Time','BoxSize','MassTable','NumPart_Total']:
                np.testing.assert_array_equal(initial['Header'].attrs[k],snap['Header'].attrs[k])
            mass=float(snap['Header'].attrs['MassTable'][1])
        for name in ['production','TSC-S','PCS-S']:
            path=root/f'{name}-{n}'
            b,y,v,_,idx=read(path/'snap-000.h5',False)
            dx=float(abs((x-y+32)%64-32).max())
            dp=float(abs(v-p).max())
            np.testing.assert_array_equal(idx,ids)
            assert a==b and dx<1e-12 and dp<1e-14
            checks.append(dict(n=n,solver=name,max_periodic_dx=dx,max_dp=dp,
                               particle_mass_msun_h=mass*1e10,count=len(ids)))
            d=json.loads((path/'manifest.json').read_text())
            perf.append({k:d[k] for k in ['n','solver','wall_seconds','peak_mib','force_seconds','force_calls']})
        timed=root/f'timed{n}'
        timing=json.loads((timed/'timing.json').read_text())
        final_block=(timed/'output/cpu.txt').read_text().rsplit('Step ',1)[1]
        timers={fields[0]:float(fields[3]) for line in final_block.splitlines()
                if (fields:=line.split()) and fields[0] in ('treegrav','pm_grav')}
        log=(timed/'run.log').read_text()
        assert 'Final time=1 reached' in log
        perf.append(dict(n=n,solver='GADGET-4',**timing,tree_seconds=timers['treegrav'],
            pm_seconds=timers['pm_grav'],tree_calls=log.count('GRAVTREE: tree-forces are calculated'),
            pm_calls=log.count('PM-PERIODIC: Starting periodic PM calculation')))
    for name,data in [('performance',perf),('ic-check',checks)]:
        (out/f'{name}.json').write_text(json.dumps(data,indent=2)+'\n')


if __name__=='__main__':
    summarize(Path(sys.argv[1]),Path(sys.argv[2]))
