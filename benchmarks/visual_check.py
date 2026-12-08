"""Verify every visualization payload and plot representative stored observables."""
import hashlib
import json
from pathlib import Path
import sys
import h5py
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


def check(root,out):
    entries=json.loads((root/'manifest.json').read_text())['snapshots']
    assert len(entries)>=30 and entries[0]['a']==.02 and entries[-1]['a']==1
    fig,axs=plt.subplots(2,3,figsize=(11,6))
    wanted=[0,len(entries)//2,len(entries)-1]
    for i,row in enumerate(entries):
        path=root/row['file']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==row['sha256']
        with h5py.File(path) as f:
            ids=f['ids'][:]
            if i==0:
                baseline=ids
                assert len(np.unique(ids))==64**3
            np.testing.assert_array_equal(ids,baseline)
            assert f.attrs['a']==row['a'] and np.isfinite(f['p'][:]).all()
            if i in wanted:
                j=wanted.index(i)
                axs[0,j].imshow(np.log10(f['projection'][:]),vmin=-1,vmax=1,origin='lower',extent=[0,64,0,64])
                axs[0,j].set_title(f"z = {row['z']:.2f}")
                axs[1,j].loglog(f['k'][:],f['power'][:])
                axs[1,j].set(xlabel='k [h/Mpc]',ylabel='P [(Mpc/h)³]',ylim=(.001,1e4))
    fig.tight_layout()
    fig.savefig(out)


if __name__=='__main__':
    check(Path(sys.argv[1]),Path(sys.argv[2]))
