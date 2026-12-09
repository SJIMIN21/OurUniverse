"""Sequential, audit-free timing of all force evaluations in matched workloads."""
import json
import sys
from pathlib import Path
from time import perf_counter,process_time
import numpy as np
from tests.scalable_regions import counters,advance_regions,C,initial,TreePM,OUT


def main(paths):
    output=OUT/'cost.json'
    rows=json.loads(output.read_text()) if paths and output.exists() else []
    for path in paths or sorted(OUT.glob('region-*.json')):
        rows=[row for row in rows if row['case']!=path.name]
        d=json.loads(path.read_text())
        s=initial(C,d['seed'])
        op=TreePM(C,3,2.5,12.5,.2)
        costs={}
        def timer(name,fn):
            costs[name]=dict(seconds=0.,cpu_seconds=0.,calls=0)
            def call(x):
                tic,cpu=perf_counter(),process_time()
                value=fn(x)
                costs[name]['seconds']+=perf_counter()-tic
                costs[name]['cpu_seconds']+=process_time()-cpu
                costs[name]['calls']+=1
                return value
            return call
        op.pairs=timer('short',op.pairs)
        op.pm.evaluate=timer('long',op.pm.evaluate)
        start=perf_counter()
        long=op.pm.evaluate(s.x)[0]
        stat=counters()
        for b in np.geomspace(.02,1,d['outer']+1)[1:]:
            s,long,_=advance_regions(op,s,b,long,2,d['buffer'],d['eta'],stat)
        rows.append(dict(case=path.name,wall=perf_counter()-start,**costs))
        assert costs['short']['calls']==d['short_calls']
    (OUT/'cost.json').write_text(json.dumps(rows,indent=2)+'\n')


if __name__=='__main__':
    main([Path(arg) for arg in sys.argv[1:]])
