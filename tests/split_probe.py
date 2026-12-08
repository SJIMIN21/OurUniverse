"""Measure the actual band-limited PM impulse, including the sharp cutoff."""
import numpy as np
from engine.mesh import mesh_force_from_delta,wavevectors
from engine.model import Config


def main():
    c=Config()
    impulse=np.zeros((c.mesh,)*3)
    impulse[0,0,0]=1
    kernel=mesh_force_from_delta(impulse,c)
    k2,_=wavevectors(c)
    long=np.fft.ifftn(np.fft.fftn(kernel,axes=(1,2,3))*np.exp(-4*k2),axes=(1,2,3)).real
    short=kernel-long
    r=np.fft.fftfreq(c.mesh)*c.box
    radius=np.sqrt(r[:,None,None]**2+r[None,:,None]**2+r[None,None,:]**2)
    for cut in (4,8,16,32):
        print(cut,np.linalg.norm(short[:,radius>cut])/np.linalg.norm(short))
    assert np.max(abs(kernel-long-short)) < 1e-15


if __name__=='__main__':
    main()
