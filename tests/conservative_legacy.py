"""Apply original Phase 1B tolerances and growth targets, including unfiltered D²."""
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
import json
import numpy as np
from tests import phase1b
from engine.conservative import Candidate,weights
from tests.conservative_suite import OUT,evolution


if __name__=='__main__':
    selected=json.loads((OUT/'selection.json').read_text())['winner']
    order={'CIC':2,'TSC':3,'PCS':4}[selected[:3]]
    @lru_cache
    def solver(c,cut):
        return Candidate(c,order,selected[-1]=='V',smoothing=2*c.box/64,cutoff=np.pi*cut/c.box)

    def evolve(s,c,final,steps,cutoff=None):
        return evolution(s,np.geomspace(s.a,final,steps+1),c,solver(c,cutoff or c.particles))[0]

    def energy(s,c):
        return .5*np.mean(np.sum(s.p*s.p,axis=1))/s.a**2,solver(c,c.particles).evaluate(s.x)[1]/s.a

    dest=OUT/'legacy-gates'
    dest.mkdir(exist_ok=True)
    with patch.object(phase1b,'OUT',dest),patch.object(phase1b,'evolve',evolve),patch.object(phase1b,'energies',energy),patch.object(phase1b,'force',lambda x,c:solver(c,c.particles).evaluate(x)[0]):
        passed=phase1b.main()
    rng=np.random.default_rng(2)
    _,w,_=weights(rng.uniform(-64,64,(1000,3)),order)
    assert np.max(abs(np.prod(sum(w),axis=1)-1))<1e-12
    raise SystemExit(0 if passed else 1)
