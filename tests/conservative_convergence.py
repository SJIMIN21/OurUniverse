import json
import numpy as np
from engine.conservative import Candidate
from engine.model import Config,State,grid_positions
from tests.conservative_suite import OUT,NAMES,evolution,rms


def mode(c,a,k_index=1):
    # EdS filtered growing eigenmode p=a^(3/2) d(x)/da on a cold sheet.
    q=grid_positions(c.particles,c.box)+.37
    k=2*np.pi*k_index/c.box
    gamma=(-1+np.sqrt(1+24*np.exp(-4*k*k)))/4
    disp=np.zeros_like(q)
    disp[:,0]=.001*np.sin(k*q[:,0])
    return q,disp,gamma,State(q+a*disp,a**1.5*gamma*disp,a)


def main():
    cutoff=16*np.pi/64
    rows=[]
    for name in NAMES:
        for n,m,steps in [(16,32,8),(16,32,16),(16,32,32),(16,48,16),(16,64,16),(24,48,16),(32,48,16)]:
            c=Config(64,m,1.,n)
            solver=Candidate(c,{'CIC':2,'TSC':3,'PCS':4}[name[:3]],name[-1]=='V',cutoff=cutoff)
            q,disp,gamma,s=mode(c,.05)
            path,li=evolution(s,np.geomspace(.05,.1,steps+1),c,solver)
            dx=path[-1].x-q
            dx-=c.box*np.rint(dx/c.box)
            expected=.05*2**gamma*disp
            error=rms(dx-expected)/rms(expected)
            gain=np.sum(dx*disp)/np.sum(disp*disp)/.05
            rows.append(dict(name=name,n=n,m=m,steps=steps,li=li,gain=gain,expected=2**gamma,
                             gain_error=abs(gain/2**gamma-1),position_error=error))
    (OUT/'convergence.json').write_text(json.dumps(rows,indent=2)+'\n')


if __name__=='__main__':
    main()
