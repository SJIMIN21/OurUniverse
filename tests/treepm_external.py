"""Matched GADGET spline and original-amplitude trajectory comparison."""
import sys
import h5py
from engine.model import State
from benchmarks.compare_external import read
from tests.treepm_matched import C,OUT,TABLE,PeriodicReference,TreePM,evolution,compare,measure,errors,initial_state
from pathlib import Path
import json
import numpy as np


def run(root):
    files=sorted((root/'native/output').glob('snapshot_*.hdf5'))
    assert len(files)==257
    gadget=[]
    energy=[]
    force=[]
    exact=PeriodicReference()
    for i,f in enumerate(files):
        a,x,p,w,ids=read(f,True)
        s=State(x,p,a,ids.astype(np.uint64))
        gadget.append(s)
        energy.append(dict(a=a,T=np.mean(p*p)*1.5/a**2,W=w))
        if i%32==0:
            with h5py.File(f) as data:
                group=data['PartType1']
                g=group['Acceleration'][:][np.argsort(group['ParticleIDs'][:])]*a*a/100**2
                eps=float(data['Parameters'].attrs['SofteningComovingClass0'])
                assert abs(eps-.2)<1e-14
            f0=exact.evaluate(x)[0]
            force.append(dict(a=a,gadget=errors(g,f0),TSC=errors(TreePM(C,3,2.5,12.5,.2).evaluate(x)[0],f0)))
    ini=initial_state(C,.02,42,TABLE)
    np.testing.assert_allclose(gadget[0].x,ini.x,atol=1e-13,rtol=0)
    np.testing.assert_allclose(gadget[0].p,ini.p,atol=1e-15,rtol=0)
    np.testing.assert_array_equal(ini.ids,gadget[0].ids)
    rows=[]
    for steps in (128,512,2048):
        grid=np.geomspace(.02,1,steps+1)
        op=TreePM(C,3,2.5,12.5,.2)
        path,li=evolution(ini,grid,C,op)
        samples=[]
        for i in range(0,257,32):
            s=path[i*steps//256]
            np.testing.assert_allclose(s.a,gadget[i].a,rtol=1e-8)
            samples.append(dict(a=s.a,**compare(s,gadget[i],C)))
        rows.append(dict(steps=steps,li=li,samples=samples))
    out=dict(gadget_energy={str(stride):measure(energy[::stride]) for stride in (1,2,4,8,32)},
             gadget_energy_series=energy,force=force,trajectory=rows)
    (OUT/'external.json').write_text(json.dumps(out,indent=2)+'\n')


if __name__=='__main__':
    run(Path(sys.argv[1]))
