import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from engine.model import Config,grid_positions
from engine.locality import Kernel,gaussian_mass
from engine.global_local import Counts,outer_step
from tests.kernel_locality import OUT,save,trial,shells,rms


def read(name):
    return json.loads((OUT/(name+'.json')).read_text())


def main():
    c=Config(64,32,.315,16)
    h=c.box/c.mesh
    # Signed short-force samples on +x; mesh impulse is one unit of contrast.
    r=h*np.arange(1,c.mesh//2)
    fig,ax=plt.subplots(1,2,figsize=(11,4),layout='constrained')
    profiles={}
    for kind in ('A','B','C','D','uncapped-control'):
        k=Kernel(c,kind,4.,12 if kind=='D' else 56)
        if kind=='C':
            profile=-1.5*c.omega_m*h**3/(4*np.pi*r*r)*(gaussian_mass(r/2)-gaussian_mass(r/8))
        else:
            profile=np.fft.ifftn(k.short,axes=(1,2,3)).real[0,1:len(r)+1,0,0]
        profiles[kind]=profile.tolist()
        ax[0].plot(r,profile,marker='.',label=kind)
        rows=[row for row in read('physical-transfer') if row['kind']==kind]
        if rows:
            ax[1].plot([row['mode'] for row in rows],[row['transfer'] for row in rows],'.-',label=kind)
    save('radial',dict(radius=r.tolist(),profiles=profiles))
    ax[0].set(xlabel='Radius along +x [Mpc/h]',ylabel='Signed short acceleration / cell impulse')
    ax[0].set_yscale('symlog',linthresh=1e-4)
    ax[1].axhline(1,color='grey')
    ax[1].set(xlabel='Fundamental mode multiple',ylabel='Measured linear force transfer')
    ax[1].set_yscale('symlog',linthresh=1)
    for a in ax:a.legend()
    fig.savefig(OUT/'force-transfer.png',dpi=160)
    fig,ax=plt.subplots(1,2,figsize=(11,4),layout='constrained')
    c,grid,ref=trial(43)
    spectra={}
    for kind in 'ABCD':
        k=Kernel(c,kind,4,12)
        s=ref[0]
        f=None
        for i in range(0,len(grid)-1,2):
            s,f=outer_step(s,grid[i:i+3],k,16,Counts(),f)
        ratio=shells(s,c)/shells(ref[-1],c)
        spectra[kind]=ratio.tolist()
        ax[0].plot(np.arange(1,len(ratio)+1)*2*np.pi/c.box,ratio,'.-',label=kind)
        rows=[r for r in read('development') if r['kind']==kind]
        ax[1].plot(range(6),[100*abs(r['energy']) for r in rows],'.-',label=kind)
    save('shell-ratios-seed43',spectra)
    ax[0].axhline(1,color='grey')
    ax[0].set(xlabel='k [h/Mpc]',ylabel='Final shell P / serial P')
    ax[1].axhline(1,color='grey',ls='--')
    ax[1].set(yscale='log',xlabel='Seed / input power multiplier',ylabel='Reference LI residual (%)',
              xticks=range(6),xticklabels=['42/.01','42/1','43/.01','43/1','44/.01','44/1'])
    for a in ax:a.legend()
    fig.savefig(OUT/'power-energy.png',dpi=160)
    # Isolate crossing of a pair shell exactly at the sharp radial limit.
    q=grid_positions(16,64)+.74
    dx=np.zeros_like(q)
    dx[:,0]=1e-4*np.sin(2*np.pi*q[:,0]/64)
    values={}
    for cut in (11.99,12.,12.01):
        k=Kernel(c,'C',4.,cut)
        def acc(x):return k.force(x,k.long)+k.force(x,k.short)
        values[cut]=rms((acc(q+dx)-acc(q-dx))/2-1.5*c.omega_m*dx)/rms(1.5*c.omega_m*dx)
    save('pair-shell',values)


if __name__=='__main__':
    main()
