"""Check analytic pair work, equal-and-opposite forces and periodic migrations."""
import numpy as np
from engine.model import State
from tests.treepm_matched import C,TreePM,PairRegions


def check():
    op=TreePM(C,3,2.5,12.5,.2)
    for distance in (.14,.28,.48,.56,1.,10.,12.49,12.51):
        x=np.array([[20.,16.,16.],[20.+distance,16.,16.]])
        g,w=op.pairs(x)
        np.testing.assert_allclose(g.sum(axis=0),0,atol=1e-14)
        dx=np.zeros_like(x)
        dx[1,0]=1e-6
        derivative=(op.pairs(x+dx)[1]-op.pairs(x-dx)[1])/(2e-6)
        np.testing.assert_allclose(-derivative*C.particles**3,g[1,0],rtol=1e-6,atol=1e-9)
    x=np.array([[63.999,1.,1.],[31.999,33.,33.],[3.,20.,11.],[40.,30.,20.]])
    s=State(x,np.tile([.1,0.,0.],(4,1)),.02)
    r=PairRegions(op,2,16)
    y,_=r.step(s,np.array([.02,.0201,.0202]))
    assert y.x[0,0]<1 and y.x[1,0]>32 and r.migrations==2
    np.testing.assert_array_equal(y.ids,s.ids)
    np.testing.assert_array_equal(y.mass,s.mass)


if __name__=='__main__':
    check()
    print('PASS: spline pair work, pair momentum, periodic and internal migration, IDs, masses')
