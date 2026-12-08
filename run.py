import argparse
import json
import resource
import sys
import time
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from engine.initial import initial_state, linear_table
from engine.model import Config
from engine.mesh import density, wavevectors
from engine.step import advance
from engine.storage import load, save


def observe(state,c,out,index):
    rho=density(state.x,c)
    delta=rho/rho.mean()-1
    power=np.abs(np.fft.fftn(delta))**2*c.box**3/delta.size**2
    k=np.sqrt(wavevectors(c)[0])
    edges=(np.arange(c.particles//2+1)+.5)*2*np.pi/c.box
    count=np.histogram(k,edges)[0]
    def shell(field):
        return np.histogram(k,edges,weights=field)[0]/count
    np.savetxt(out/f'pk-{index:03}.txt',np.column_stack((shell(k),shell(power),count)),
               header='k [h/Mpc], raw CIC P [(Mpc/h)^3], mode count')
    fig,ax=plt.subplots(figsize=(5,4))
    im=ax.imshow(np.log10(np.maximum(rho.mean(axis=2)/rho.mean(),1e-4)).T,
                 origin='lower',extent=(0,c.box,0,c.box),vmin=-.6,vmax=.8,cmap='magma')
    ax.set(xlabel='x [Mpc/h]',ylabel='y [Mpc/h]',title=f'Dark matter   z = {1/state.a-1:.2f}')
    fig.colorbar(im,label='log10 projected density / mean')
    fig.tight_layout()
    fig.savefig(out/f'density-{index:03}.png')
    plt.close(fig)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=Path('results/run'))
    parser.add_argument('--spectrum',type=Path,help='z=0 linear k[h/Mpc], P[(Mpc/h)^3]')
    parser.add_argument('--resume',action='store_true')
    args=parser.parse_args()
    begin=time.perf_counter()
    out=args.out
    out.mkdir(parents=True,exist_ok=True)
    checkpoint=out/'state.h5'
    if args.resume:
        state,c,start,grid=load(checkpoint)
    else:
        if any(out.iterdir()):
            parser.error('new run requires an empty output directory')
        c=Config()
        table=linear_table(c) if args.spectrum is None else np.loadtxt(args.spectrum)
        np.savetxt(out/'linear-z0.txt',table)
        grid=np.geomspace(.02,1.,101)
        start=0
        state=initial_state(c,grid[0],42,table)
        observe(state,c,out,0)
        save(checkpoint,state,c,0,grid)
    for i in range(start+1,len(grid)):
        state=advance(state,grid[i],c)
        if i%5==0:
            observe(state,c,out,i)
            save(checkpoint,state,c,i,grid)
    frames=[Image.open(path).convert('RGB') for path in sorted(out.glob('density-*.png'))]
    frames[0].save(out/'evolution.gif',save_all=True,append_images=frames[1:],duration=220,loop=0)
    fig,ax=plt.subplots()
    for i in (0,50,100):
        k,p,_=np.loadtxt(out/f'pk-{i:03}.txt').T
        ax.loglog(k,p,label=f'z={1/grid[i]-1:.2f}')
    ax.set(xlabel='k [h/Mpc]',ylabel='raw CIC P(k) [(Mpc/h)^3]')
    ax.legend()
    fig.savefig(out/'power.png')
    rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps(dict(seconds=time.perf_counter()-begin,peak_MiB=rss/(2**20 if sys.platform=='darwin' else 1024))))
if __name__=='__main__':
    main()
