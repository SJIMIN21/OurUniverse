"""Compare fundamental acceleration on a common Gaussian-filtered plane wave."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import h5py
import numpy as np
from engine.conservative import Candidate
from engine.model import Config,grid_positions
from engine.mesh import force


def probe(root,binary,out):
    c=Config(64,32,.315,16)
    q=grid_positions(16,64)+.31
    template=root/'native16'
    rows=[]
    for mode in (1,2,3):
        path=root/f'mode-{mode}'
        path.mkdir(exist_ok=False)
        shutil.copy(template/'ic.hdf5',path/'ic.hdf5')
        table=next(template.glob('ewald_table*.dat'))
        (path/table.name).symlink_to(table)
        a=.02
        k=2*np.pi*mode/c.box
        shape=np.sin(k*q[:,0])
        amp=.025
        x=q.copy()
        x[:,0]+=amp*shape
        with h5py.File(path/'ic.hdf5','r+') as f:
            f['PartType1/Coordinates'][:]=x
            f['PartType1/Velocities'][:]=0.
        text=(template/'param.txt').read_text().splitlines()
        (path/'param.txt').write_text('\n'.join('TimeMax .02001' if v.split()[:1]==['TimeMax'] else 'MaxSizeTimestep .0004' if v.split()[:1]==['MaxSizeTimestep'] else v for v in text)+'\n')
        (path/'outputs.txt').write_text('.02\n.02001\n')
        with (path/'run.log').open('w') as log:
            subprocess.run([binary,'param.txt'],cwd=path,stdout=log,stderr=subprocess.STDOUT,check=True)
        with h5py.File(path/'output/snapshot_000.hdf5') as f:
            gr=f['PartType1']
            idx=np.argsort(gr['ParticleIDs'][:])
            np.testing.assert_allclose(gr['Coordinates'][:][idx],x,atol=1e-10,rtol=0)
            external=gr['Acceleration'][:][idx,0]*a*a/100**2
        gaussian=np.exp(-(2*k)**2)
        window=np.sinc(k*c.box/c.mesh/(2*np.pi))**4
        responses=[('GADGET-4',external,gaussian),('production',force(x,c)[:,0],gaussian/window)]
        for name,order in [('TSC-S',3),('PCS-S',4)]:
            responses.append((name,Candidate(c,order,False).evaluate(x)[0][:,0],1.))
        target=1.5*c.omega_m*amp*gaussian
        for name,acc,weight in responses:
            gain=float(np.dot(acc,shape)/np.dot(shape,shape)*weight/target)
            rows.append(dict(mode=mode,solver=name,gain=gain,relative_error=gain-1))
    out.write_text(json.dumps(rows,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('root','binary','out'):
        p.add_argument(name,type=Path)
    probe(**vars(p.parse_args()))
