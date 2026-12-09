"""Apply fixed temporal-reference, accuracy and locality criteria."""
import json
import numpy as np
from benchmarks.native_window_control import compare
from engine.model import State
from tests.scalable_reference import C,CACHE,OUT


def compare_series(samples,truth):
    rows=[]
    for a,(x,p),(xr,pr) in zip(np.geomspace(.02,1,9),samples,truth,strict=True):
        row=compare(State(x,p,a),State(xr,pr,a),C)
        row['a']=a
        rows.append(row)
    return rows


def field_gates(rows):
    return dict(density=min(r['density_r'] for r in rows)>.999,
                power=max(abs(v-1) for r in rows for v in r['power_ratio'][:C.particles//4])<.02)


def main():
    result={}
    for seed in (42,913457):
        coarse=np.load(CACHE/f'{seed}-1024.npz')
        fine=np.load(CACHE/f'{seed}-2048.npz')
        rows=compare_series(coarse['samples'],fine['samples'])
        reference=field_gates(rows)
        reference['energy']=max(abs(coarse['li']),abs(fine['li']))<.01
        cases=[]
        for fname in sorted(OUT.glob(f'region-{seed}-*.json')):
            d=json.loads(fname.read_text())
            states=np.load(CACHE/(fname.stem+'.npz'))['samples']
            series=compare_series(states,fine['samples'])
            gates=field_gates(series)
            rms,peak,boundary=d['endpoint_force_errors']
            physics=json.loads((OUT/fname.name.replace('region-','physical-')).read_text())
            rms=max(rms,max(r['rms'] for r in physics['rows']))
            peak=max(peak,max(r['peak'] for r in physics['rows']))
            boundary=max(boundary,max(r['boundary'] for r in physics['rows']))
            gates.update(reference=all(reference.values()),force=rms<.01 and peak<.05,
                         boundary=boundary<.02,momentum=physics['max_momentum']<1e-6,identity=d['identities'],
                         energy=abs(d['energy']['legacy'])<.01,locality=d['peak_fraction']<1)
            cases.append(dict(file=fname.name,series=series,force_errors=[rms,peak,boundary],gates=gates,passed=all(gates.values())))
        result[seed]=dict(reference=reference,ref_series=rows,li=[float(coarse['li']),float(fine['li'])],
                          serial_seconds=[float(coarse['wall']),float(fine['wall'])],cases=cases)
    (OUT/'acceptance.json').write_text(json.dumps(result,indent=2,default=bool)+'\n')


if __name__=='__main__':
    main()
