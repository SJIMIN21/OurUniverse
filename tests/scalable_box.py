"""Controlled late-time response to modes longer than a 64 Mpc/h subvolume."""
import json
import numpy as np
from tests.scalable_reference import OUT,initial,TreePM
from tests.scalable_regions import advance_regions,counters
from engine.model import Config,State,grid_positions
from benchmarks.native_window_control import compare


def main():
    small=Config(64,32,.315,8)
    large=Config(128,64,.315,16)
    base=initial(small,42)
    new=initial(large,913457)
    q=grid_positions(16,128)
    dis=(new.x-q+64)%128-64
    k=np.fft.fftfreq(16)*16
    r2=k[:,None,None]**2+k[None,:,None]**2+k[None,None,:]**2
    keep=(r2>0)&(r2<4)
    def low(v):
        coeff=np.fft.fftn(v.reshape(16,16,16,3),axes=(0,1,2))
        return np.fft.ifftn(coeff*keep[...,None],axes=(0,1,2)).real.reshape(-1,3)
    disp=np.tile(((base.x-grid_positions(8,64)+32)%64-32).reshape(8,8,8,3),(2,2,2,1)).reshape(-1,3)
    p=np.tile(base.p.reshape(8,8,8,3),(2,2,2,1)).reshape(-1,3)
    fields=[]
    grid=np.geomspace(.02,1,129)
    for extra in (False,True):
        s=State((q+disp+extra*low(dis))%128,p+extra*low(new.p),.02)
        op=TreePM(large,3,2.5,12.5,.2)
        long=op.pm.evaluate(s.x)[0]
        stat=counters()
        for b in grid[1:]:
            s,long,_=advance_regions(op,s,b,long,2,13.5,.01,stat)
        fields.append(s)
    (OUT/'long-modes.json').write_text(json.dumps(dict(n=16,L=128,mesh=64,added_modes=int(keep.sum()),
               undefined_ratio_shells=[1],final=compare(fields[1],fields[0],large)),indent=2)+'\n')


if __name__=='__main__':
    main()
