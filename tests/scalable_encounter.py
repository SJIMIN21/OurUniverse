"""Two-body approach through the spline core against a high-accuracy ODE solution."""
import json
import numpy as np
from scipy.integrate import solve_ivp
from engine.model import H
from research.scalable_regional import tile
from tests.scalable_regions import C,TreePM,OUT,counters


def main():
    op=TreePM(C,3,2.5,12.5,.2)
    x=np.array([[48.-.8,48.,48.],[48.+.8,48.02,48.]])
    p=np.array([[1.,0.,0.],[-1.,0.,0.]])
    def rhs(a,y):
        q,v=y.reshape(2,2,3)
        return np.array([v/(a**3*H(a,C)),op.pairs(q)[0]/(a*a*H(a,C))]).ravel()
    ref=solve_ivp(rhs,(.8,1.),np.stack([x,p]).ravel(),method='DOP853',rtol=1e-11,atol=1e-12,dense_output=True)
    assert ref.success
    path=ref.sol(np.linspace(.8,1.,1001)).T.reshape(-1,2,2,3)
    closest=np.linalg.norm(path[:,0,0]-path[:,0,1],axis=1).min()
    rows=[]
    for eta in (.04,.01,.0025):
        stat=counters()
        q,v=tile(op,x,p,np.zeros_like(x),np.ones(2,bool),.8,1.,eta,stat)
        rows.append(dict(eta=eta,substeps=stat['substeps'],rejected=stat['rejected'],
                         position_rms=np.sqrt(np.mean((q-path[-1,0])**2)),
                         momentum_rms=np.sqrt(np.mean((v-path[-1,1])**2))))
    assert closest<op.h
    (OUT/'encounter.json').write_text(json.dumps(dict(closest=closest,support=op.h,rows=rows),indent=2)+'\n')


if __name__=='__main__':
    main()
