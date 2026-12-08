import json
import numpy as np
from engine.model import Config
from engine.initial import initial_state
from tests.conservative_suite import OUT,NAMES,TABLE,Candidate,Production,evolution,rms


def main():
    c=Config(64,32,.315,16)
    s=initial_state(c,.02,97,TABLE)
    axis=np.sinc(np.fft.fftfreq(c.mesh))**2
    cic=(axis[:,None,None]*axis[None,:,None]*axis[None,None,:])**2
    rows=[]
    for name in NAMES:
        solver=Candidate(c,{'CIC':2,'TSC':3,'PCS':4}[name[:3]],name[-1]=='V',smoothing=0.)
        # Recover the effective continuum CIC window of the original production solver.
        solver.green*=cic
        g,w=solver.evaluate(s.x)
        native=Production(c).evaluate(s.x)
        if name=='CIC-S':
            assert rms(g-native[0])/rms(g)<1e-12 and abs(w-native[1])<1e-12
        values=[]
        for steps in (8,16,32):
            states,li=evolution(s,np.geomspace(.02,.04,steps+1),c,solver)
            values.append(states[-1].x)
        order=np.log2(rms(values[0]-values[1])/rms(values[1]-values[2]))
        end=states[-1]
        rows.append(dict(name=name,observed_time_order=order,order_pass=bool(1.8<order<2.2),li=li,
                         momentum=max(np.linalg.norm(np.mean(y.p-s.p,axis=0))/rms(y.p) for y in states),
                         native_force_difference=rms(g-native[0])/rms(native[0])))
    (OUT/'native-band-control.json').write_text(json.dumps(rows,indent=2)+'\n')


if __name__=='__main__':
    main()
