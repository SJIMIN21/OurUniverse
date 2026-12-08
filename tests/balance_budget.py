"""Energy budget at fixed particle realization, in the native code units."""
import numpy as np
from scipy.integrate import simpson
from engine.initial import initial_state
from engine.model import Config, State
from engine.mesh import force
from engine.step import advance
from tests.energy import energies


def budget(mesh, steps):
    c = Config(mesh=mesh)
    table = np.loadtxt("results/run/linear-z0.txt") * [1., .01]
    grid = np.geomspace(.02,.04,steps+1)
    s = initial_state(c,grid[0],42,table)
    rows = []
    for i,a in enumerate(grid):
        if i:
            s = advance(s,a,c)
        T,U = energies(s,c)
        # dx/d ln a in our H0=1 units
        v = s.p/(a*a*np.sqrt(c.omega_m/a**3+1-c.omega_m))
        eps = 1e-5
        plus,minus = [energies(State((s.x+sign*eps*v)%c.box,s.p,a),c)[1]
                      for sign in (1,-1)]
        defect = (plus-minus)/(2*eps)+np.mean(np.sum(force(s.x,c)*v,axis=1))/a
        rows.append((T,U,defect))
    T,U,defect = np.array(rows).T
    t = np.log(grid)
    w = 2*T+U
    denominator = np.trapezoid(abs(w),t)
    residual = T[-1]+U[-1]-T[0]-U[0]+np.trapezoid(w,t)
    print(mesh,steps,residual,denominator,residual/denominator,
          simpson(defect,x=t)/denominator,
          (np.trapezoid(w,t)-simpson(w,x=t))/denominator,flush=True)


if __name__=='__main__':
    print("mesh steps residual denominator ratio spatial/den trap_minus_simpson/den")
    for mesh,steps in ((64,20),(64,40),(96,20)):
        budget(mesh,steps)
