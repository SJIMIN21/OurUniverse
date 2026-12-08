"""Prepare native collisionless GADGET-4 TreePM inputs from a real OU snapshot."""
import argparse
from pathlib import Path
import h5py
import numpy as np


def prepare(snapshot, source, dest):
    dest.mkdir(parents=True, exist_ok=False)
    with h5py.File(snapshot) as f, h5py.File(dest/'ic.hdf5','w') as out:
        a, box, om = (f.attrs[k] for k in ('a','box_mpc_h','omega_m'))
        x, p, ids = (f[k][:] for k in ('x','p','ids'))
        np.testing.assert_array_equal(f['mass'][:],np.ones(len(ids)))
        counts = np.array([0,len(ids)],dtype='u8')
        # Match GADGET's constants, example's units and Hubble=100.
        gravity = 6.6738e-8 * 1.989e43 / (3.085678e24 * 1e10)
        mass = om*3*100**2*box**3/(8*np.pi*gravity*len(ids))
        out.create_group('Header').attrs.update(NumPart_ThisFile=counts,NumPart_Total=counts,
            MassTable=[0.,mass],Time=a,Redshift=1/a-1,BoxSize=box,NumFilesPerSnapshot=1)
        group=out.create_group('PartType1')
        group['Coordinates']=x
        group['Velocities']=100*p/a**1.5
        group['ParticleIDs']=ids
        np.testing.assert_allclose(group['Velocities'][:]*a**1.5/100,p,rtol=5e-16)
    changes=dict(InitCondFile='./ic',ICFormat=3,TimeBegin=a,BoxSize=box,
                 Omega0=om,OmegaLambda=1-om,OmegaBaryon=.049,HubbleParam=.674,
                 MaxMemSize=256,MaxSizeTimestep=.04,SofteningComovingClass0=box/len(ids)**(1/3)/40,
                 SofteningMaxPhysClass0=box/len(ids)**(1/3)/40)
    lines=[]
    for line in (source/'examples/DM-L50-N128/param.txt').read_text().split('%----- N-GenIC')[0].splitlines():
        words=line.split()
        if words and words[0] in changes:
            line=f'{words[0]}  {changes.pop(words[0])}'
        lines.append(line)
    assert not changes
    (dest/'param.txt').write_text('\n'.join(lines)+'\n')
    np.savetxt(dest/'outputs.txt',np.geomspace(a,1,9))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ('snapshot','source','dest'):
        parser.add_argument(key,type=Path)
    prepare(**vars(parser.parse_args()))
