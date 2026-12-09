"""Compare scientific values from local reruns against pinned independent results."""
import json
from pathlib import Path
import subprocess
from benchmarks.audit_energy import audit


def historical(path):
    return json.loads(subprocess.check_output(['git','show','064a46c:'+path]))


def delta(x,y):
    if isinstance(x,dict):
        assert x.keys()==y.keys()
        return max(delta(v,y[k]) for k,v in x.items() if k!='wall_seconds')
    if isinstance(x,list):
        return max(delta(a,b) for a,b in zip(x,y,strict=True))
    if isinstance(x,(float,int)):
        return abs(x-y)
    assert x==y
    return 0.


if __name__=='__main__':
    root=Path('results/phase-3f')
    archive=historical('results/phase-3e/energy-audit-16.json')
    source=json.loads(subprocess.check_output(['git','cat-file','blob',archive['source_blob']]))
    exact=audit(source)
    observed=json.loads((root/'energy-audit.json').read_text())
    archived=archive['series']
    results=dict(review='064a46c',original_blob=archive['source_blob'],
        original_energy_max_absolute_delta=delta(exact['series'],archived),
        updated_energy_max_absolute_delta=delta(observed['series'],archived),
        native_control_max_absolute_delta=delta(historical('results/phase-3e/native-window-control.json'),
                                                json.loads((root/'native-window-control.json').read_text())))
    (root/'reproduction.json').write_text(json.dumps(results,indent=2)+'\n')
