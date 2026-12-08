"""Match the energy diagnostic's endpoint sampling to the stride-two experiment."""
import numpy as np
from pathlib import Path
from engine.initial import initial_state
from engine.step import advance
from engine.storage import load
from tests.energy import energies


if __name__=='__main__':
    _,c,_,grid=load(Path('results/phase-2a/run/initial.h5'))
    table=np.loadtxt('results/run/linear-z0.txt')*[1.,.01]
    for seed in (42,43):
        s=initial_state(c,grid[0],seed,table)
        values=[energies(s,c)]
        for i,end in enumerate(grid[1:],1):
            s=advance(s,end,c)
            if i%2==0:
                values.append(energies(s,c))
        T,U=np.array(values).T
        w=2*T+U
        t=np.log(grid[::2])
        print(seed,abs(T[-1]+U[-1]-T[0]-U[0]+np.trapezoid(w,t))/np.trapezoid(abs(w),t))
