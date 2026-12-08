import subprocess
import sys
import tempfile
from pathlib import Path
import numpy as np
from engine.reference import acceleration, step
from engine.model import Config, State, grid_positions, coefficient
from engine.mesh import density, force, mesh_force_from_delta
from engine.step import advance
from engine.storage import save, load


def orbit(e,n,periods=1):
    mass=np.array([.5,.5])
    x=np.array([[-.5,0,0],[.5,0,0]])*(1-e)
    v=np.array([[0,-.5,0],[0,.5,0]])*np.sqrt((1+e)/(1-e))
    initial=x.copy()
    energy=lambda: .25*np.sum(v*v)-.25/np.linalg.norm(x[0]-x[1])
    E=energy()
    max_error=0
    for _ in range(n*periods):
        x,v=step(x,v,mass,2*np.pi/n)
        max_error=max(max_error,abs(energy()/E-1))
        assert np.linalg.norm(v.sum(axis=0)) < 1e-12
    return np.linalg.norm(x-initial),max_error


def main():
    np.testing.assert_allclose(acceleration(np.array([[0,0,0],[2,0,0]]),np.array([2,3]),1)[:,0],
                               [6/5**1.5,-4/5**1.5],rtol=1e-12,atol=1e-12)
    for e in (0,.3):
        errors=[orbit(e,n)[0] for n in (256,512,1024)]
        order=np.log2(errors[-2]/errors[-1])
        print('orbit',e,'order',order)
        assert 1.8<order<2.2
    error=orbit(0,1024,10)[1]
    print('10 orbit peak relative energy',error)
    assert error<1e-5
    c=Config(1,32,1,16)
    q=grid_positions(16,1)
    s=np.zeros_like(q)
    s[:,0]=1e-4*np.sin(2*np.pi*q[:,0])
    st=State((q+.05*s)%1,.05**1.5*s,.05)
    assert abs(density(st.x,c).sum()/len(q)-1)<1e-12
    assert np.max(abs(force(q,c)))<1e-13
    np.testing.assert_allclose(force(st.x+1,c),force(st.x,c),atol=1e-13)
    phase=2*np.pi*np.arange(32)[:,None,None]/32
    wave=np.broadcast_to(np.cos(phase),(32,)*3)
    g=mesh_force_from_delta(wave,c)
    assert np.max(abs(g[0]+1.5*np.sin(phase)/(2*np.pi)))<1e-13
    for power,value in [(2,2*(np.sqrt(.1)-np.sqrt(.05))),(3,2*(1/np.sqrt(.05)-1/np.sqrt(.1)))]:
        assert abs(coefficient(.05,.1,power,c)-value)<1e-12
    for a in np.linspace(.05,.1,41)[1:]:
        st=advance(st,a,c)
    ratio=np.sum(((st.x-q+.5)%1-.5)*s)/np.sum(s*s)/.05
    print('16/32 fundamental growth',ratio)
    assert abs(ratio/2-1)<.01
    c=Config(1,8,1,4)
    q=grid_positions(4,1)
    st=State(q,np.sin(q)*.001,.05)
    grid=np.linspace(.05,.1,101)
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/'state.h5'
        for i,a in enumerate(grid[1:],1):
            st=advance(st,a,c)
            if i==40:
                save(path,st,c,i,grid)
        subprocess.run([sys.executable,'-m','tests.validate',str(path)],check=True)
        restored,_,_,_=load(path)
        assert np.array_equal(st.x,restored.x) and np.array_equal(st.p,restored.p)
        path.write_bytes(path.read_bytes()[:80])
        try:
            load(path)
        except OSError:
            pass
        else:
            raise AssertionError('truncated checkpoint accepted')
    print('restart 40+60 bitwise, corrupted checkpoint rejection: PASS')
if __name__=='__main__':
    if len(sys.argv)==1:
        main()
    else:
        path=Path(sys.argv[1])
        st,c,i,grid=load(path)
        for a in grid[i+1:]:
            st=advance(st,a,c)
        save(path,st,c,len(grid)-1,grid)
