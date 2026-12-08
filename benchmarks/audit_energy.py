"""Reanalyse archived comparison output; no particle data or engine run required."""
import argparse
import json
from pathlib import Path
import numpy as np


def measure(rows, shift=0.):
    a, t, w = np.array([[r['a'],r['T'],r['W']] for r in rows]).T
    assert len(a)>=2 and np.isfinite([a,t,w]).all()
    assert np.all(a>0) and np.all(np.diff(a)>0) and np.all(t>=0)
    w = w + shift/a
    f = 2*t+w
    k = np.trapezoid(t,a)
    assert k>0
    residual = a[-1]*(t[-1]+w[-1])-a[0]*(t[0]+w[0])+k
    denom = np.trapezoid(abs(f),np.log(a))
    assert denom>0
    legacy = (t[-1]+w[-1]-t[0]-w[0]+np.trapezoid(f,np.log(a)))/denom
    return dict(samples=len(a),integral_T_da=float(k),residual=float(residual),
                normalized=float(residual/k),legacy=float(legacy))


def audit(data):
    series = data['series']
    assert set(series)=={'production','TSC-S','PCS-S','GADGET-4'}
    result = {}
    reference = [r['a'] for r in series['GADGET-4']]
    for name,rows in series.items():
        assert len(rows)==9
        np.testing.assert_allclose([r['a'] for r in rows],reference,rtol=2e-8,atol=0)
        shift = -rows[0]['a']*rows[0]['W']
        raw = measure(rows)
        shifted = measure(rows,shift)
        coarse = measure(rows[::2])
        error = abs(raw['residual']-shifted['residual'])
        assert error<1e-12
        result[name] = dict(initial_aW=-shift,raw=raw,shifted_initial_W_zero=shifted,
                            coarse_five_samples=coarse,gauge_error=error)
    return dict(normalization='R / integral T da; not historical gate',series=result)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    result=audit(json.loads(args.source.read_text()))
    result['source']=str(args.source)
    with args.output.open('x') as f:
        f.write(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    main()
