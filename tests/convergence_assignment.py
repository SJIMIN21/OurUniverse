"""Distinguish the CIC window from sampling aliases on fixed original-amplitude particles."""
import json
import numpy as np
from engine.initial import initial_state
from engine.model import Config,State,H
from engine.mesh import force,density
from tests.energy import energies
from tests.locality_controls import cic_control
from tests.convergence_audit import diagnostic
from tests.convergence_d import OUT,TABLE,rms


if __name__=='__main__':
    c=Config(64,32,.315,16)
    s=initial_state(c,.02,43,TABLE)
    shifts=[np.zeros(3),np.ones(3)*.5]
    g,T,U,analytic=diagnostic(s,c,np.pi*16/64,shifts)
    v=s.p/(s.a**2*H(s.a,c))
    eps=1e-6
    plus,minus=[energies(State((s.x+sign*eps*v)%64,s.p,s.a),c)[1] for sign in (1,-1)]
    fd=(plus-minus)/(2*eps)+np.mean(np.sum(g*v,axis=1))/s.a
    assert rms(g-force(s.x,c))<1e-12 and abs(fd-analytic)<1e-8
    modes=np.array([[i,j,k] for i in range(1,8) for j in range(0,6) for k in range(0,3) if i*i+j*j+k*k<64])
    kv=modes*2*np.pi/64
    exact=np.exp(-1j*(s.x@kv.T)).mean(0)
    window=np.prod(np.sinc(modes/c.mesh)**2,axis=1)
    samples=[]
    for shift in shifts:
        delta=density(s.x-2*shift,c)/(16/32)**3-1
        samples.append(np.fft.fftn(delta)[tuple(modes.T)]/32**3*np.exp(-1j*(kv@(2*shift))))
    report=dict(force_audit_rms_difference=rms(g-force(s.x,c)),analytic_work_defect=analytic,fd_work_defect=fd,
                cic_window_l2=np.linalg.norm(exact*(1-window))/np.linalg.norm(exact),
                single_grid_alias_l2=np.linalg.norm(samples[0]-window*exact)/np.linalg.norm(exact),
                interlaced_alias_l2=np.linalg.norm(np.mean(samples,axis=0)-window*exact)/np.linalg.norm(exact),
                mode_count=len(modes),isolated_scatter_gather=cic_control())
    (OUT/'assignment.json').write_text(json.dumps(report,indent=2)+'\n')
