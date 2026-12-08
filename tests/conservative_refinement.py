"""Check the selected solver against a reference with a smaller integration step."""
import json
import numpy as np
from engine.model import Config
from engine.initial import initial_state
from tests.conservative_suite import OUT,TABLE,evolution,candidate,shells,rms
from tests.conservative_reference import FourierReference


if __name__=='__main__':
    c=Config()
    s=initial_state(c,.02,804731,TABLE)
    name=json.loads((OUT/'selection.json').read_text())['winner']
    data=[]
    for end,steps in ((.04,20),(1.,64)):
        exact=FourierReference(c)
        fine,_=evolution(s,np.geomspace(.02,end,2*steps+1),c,exact)
        regular,_=evolution(s,np.geomspace(.02,end,steps+1),c,exact)
        matched,_=evolution(s,np.geomspace(.02,end,steps+1),c,candidate(c,name))
        for label,path in [('reference',regular),('selected',matched)]:
            pk=max(np.max(abs(shells(y,c)[:8]/shells(fine[i*2],c)[:8]-1)) for i,y in enumerate(path))
            dx=path[-1].x-fine[-1].x
            dx-=64*np.rint(dx/64)
            data.append(dict(end=end,comparison=label,power_error=pk,position_rms=rms(dx)))
    (OUT/'time-refined-reference.json').write_text(json.dumps(data,indent=2)+'\n')
