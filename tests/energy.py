"""Layzer-Irvine energy balance, normalized by integrated absolute work."""
import numpy as np
from engine.mesh import density,wavevectors
from engine.model import Config
from engine.initial import initial_state
from engine.step import advance


def potential(x,a,c):
    rho=density(x,c)
    delta=rho/rho.mean()-1
    k2,_=wavevectors(c)
    active=(k2>0)&(k2<(np.pi*c.particles/c.box)**2)
    phi=np.zeros(k2.shape,complex)
    phi[active]=-1.5*c.omega_m*np.fft.fftn(delta)[active]/k2[active]
    return .5*np.mean(delta*np.fft.ifftn(phi).real)/a


def energies(s,c):
    kinetic = .5*np.mean(np.sum(s.p**2,axis=1))/s.a**2
    offset = .5*c.box/c.mesh
    return kinetic, .5*(potential(s.x,s.a,c)+potential(s.x-offset,s.a,c))


if __name__=='__main__':
    table=np.loadtxt('results/run/linear-z0.txt')
    for n,m in [(16,32),(32,64)]:
        c=Config(particles=n,mesh=m)
        for steps in (10,20):
            grid=np.geomspace(.02,.04,steps+1)
            s=initial_state(c,grid[0],42,table)
            values=[energies(s,c)]
            for a in grid[1:]:
                s=advance(s,a,c)
                values.append(energies(s,c))
            T,U=np.array(values).T
            work=np.trapezoid(2*T+U,np.log(grid))
            residual=(T[-1]+U[-1]-T[0]-U[0]+work)/np.trapezoid(abs(2*T+U),np.log(grid))
            print(n,m,steps,'normalized energy balance residual',residual)
