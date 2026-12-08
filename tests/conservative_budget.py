"""Measure actual force work minus the discrete potential gradient along one trajectory."""
import json
import numpy as np
from scipy.integrate import simpson
from engine.conservative import Candidate
from engine.model import Config,H
from engine.initial import initial_state
from tests.conservative_suite import OUT,TABLE,evolution,rms


if __name__=='__main__':
    c=Config(64,32,.315,16)
    start=initial_state(c,.02,43,TABLE)
    grid=np.geomspace(.02,.04,33)
    result=[]
    for order in (2,3,4):
        grad=Candidate(c,order,True)
        for variational in (False,True):
            solver=Candidate(c,order,variational)
            states,li=evolution(start,grid,c,solver)
            work=[]
            defect=[]
            for s in states:
                g,wa=solver.evaluate(s.x)
                conservative=grad.evaluate(s.x)[0]
                velocity=s.p/(s.a*s.a*H(s.a,c))
                defect.append(np.mean(np.sum((g-conservative)*velocity,axis=1))/s.a)
                work.append(np.mean(np.sum(s.p**2,axis=1))/s.a**2+wa/s.a)
            t=np.log(grid)
            den=np.trapezoid(abs(np.array(work)),t)
            spatial=simpson(defect,x=t)/den
            quad=(np.trapezoid(work,t)-simpson(work,x=t))/den
            result.append(dict(order=order,variational=variational,li=li,spatial=spatial,
                               quadrature=quad,remainder=li-spatial-quad,denominator=den))
    (OUT/'work-budget.json').write_text(json.dumps(result,indent=2)+'\n')
