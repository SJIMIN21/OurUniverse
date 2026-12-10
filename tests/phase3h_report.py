"""Render the research decision solely from the verified campaign outputs."""
from pathlib import Path
import json
import sys
from tests.phase3h_publish import read,export


def report(root,out):
    export(root,out)
    rows=read(out/'scaling.json')
    expected={(n,s,name) for s in (42,316927) for n,names in [(24,('slab2','slab4','slab8','brick4','brick8','weak16')),(12,('slab2',))] for name in names}
    actual={(r['n'],r['seed'],r['layout']) for r in rows}
    passed=sum(r['passed'] for r in rows)
    status='PASS' if expected==actual and passed==len(expected) else 'PARTIAL PASS' if passed else 'FAIL'
    lines=['# Phase 3H · full-history cosmological validation','',
        f'**{status}**. {passed} of {len(expected)} preregistered runs passed all research gates; {len(actual)} have acceptance records. Production approval is withheld.',
        '', '## Physical and performance results','',
        'Each 192 Mpc/h run evolved 13,824 particles on a 96³ mesh through 128 global intervals. The small weak-scaling control used 1,728 particles. All runs used full-amplitude CAMB/Zel’dovich initial conditions, compensated TSC, spline epsilon 0.2, split scale 2.5, cutoff 12.5, buffer 13.5 Mpc/h and eta 0.01. Peculiar velocities use 100p/a km/s. Separate IC file hashes and CAMB table bounds are recorded below. The historical synthetic fixtures remain in the same directory.',
        '', '|L|Seed|Layout|Gate result|z=0 density r|RMS dx Mpc/h|RMS dv km/s|Worst boundary RMS %|Max normalized momentum drift|',
        '|---:|---:|---|---|---:|---:|---:|---:|---:|']
    for r in rows:
        fails=', '.join(k for k,v in r['gates'].items() if not v)
        f=r['final']
        lines.append(f"|{8*r['n']}|{r['seed']}|{r['layout']}|{fails or 'PASS'}|{f['density_r']:.7f}|{f['position_rms']:.4g}|{f['peculiar_velocity_rms_km_s']:.4g}|{100*r['force_errors'][2]:.3g}|{r['max_momentum']:.3g}|")
    lines+=['','|L|Seed|Layout|Ghost/owner|Peak sampled tile RSS MiB|Mean pairs per worker per interval|Coordinator s|Max imbalance|Payload MB|Measured wall s|Ideal s|Strong efficiency¹|',
        '|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in rows:
        eff=f"{r['strong_ideal_efficiency_vs_two']:.3f}" if r['strong_accuracy_comparable'] else 'unqualified'
        lines.append(f"|{8*r['n']}|{r['seed']}|{r['layout']}|{r['ghost_per_owner']:.3f}|{r['max_sampled_worker_rss_mib']:.1f}|{r['mean_pairs_per_worker_interval']:.0f}|{r['coordinator_seconds']:.1f}|{r['max_imbalance']:.2f}|{r['total_payload_bytes']/1e6:.1f}|{r['actual_wall_s']:.1f}|{r['ideal_parallel_compute_estimate_s']:.1f}|{eff}|")
    lines+=['','¹ E(P)=2Tideal(2)/(P Tideal(P)). Tideal is the sum of the slowest worker per interval plus coordinator. Measured wall includes sequential execution, instrumentation, energy diagnostics and writing raw states. Pair counts include rejected trials. The model deducts diagnostic neighbor-count time from tile times. No workers crossed a network. Payload is modeled at 88 bytes per included input and 56 per returned owner. RSS measures fresh processes at three epochs, including interpreter overhead. Migration counts are changes of the canonical owner between adjacent global endpoints; intervening crossings that return to the original domain are unobservable.',
        '','## Physical range, independent ICs and reference convergence','']
    import numpy as np
    for path in sorted(root.glob('n*-seed*')):
        meta=read(path/'ic.json')
        table=np.loadtxt(path/'linear-z0.txt')
        checks=sorted(path.glob('convergence-*.json'))
        if not checks:
            continue
        for attempt in checks[:-1]:
            initial_check=read(attempt)
            lines.append(f"- {path.name} first refinement ({attempt.stem}): gates {initial_check['gates']}, minimum density correlation {min(row['density_r'] for row in initial_check['rows']):.9f}.")
        m=read(checks[-1])
        lines.append(f"- {path.name}: k range {table[0,0]:.5g}–{table[-1,0]:.5g} h/Mpc, IC SHA-256 `{meta['ic_sha256']}`. {checks[-1].stem}, gates {m['gates']}; z=0 correlation {m['rows'][-1]['density_r']:.8f}, LI {100*m['li'][0]:.4f}% and {100*m['li'][1]:.4f}%.")
    lines+=['','## Work reduction and weak scaling','']
    for seed in (42,316927):
        large=[r for r in rows if r['n']==24 and r['seed']==seed]
        if not large:
            continue
        two=next(r for r in large if r['layout']=='slab2')
        mem=read(root/f'n24-seed{seed}/slab2/full-source-memory.json')['max_sampled_worker_rss_mib']
        lines.append(f"- Seed {seed}: full-source short-force worker replay peaked at {mem:.1f} MiB versus {two['max_sampled_worker_rss_mib']:.1f} MiB for the largest sampled 2-slab worker. These are upper observed samples of short-only tasks. The full-source worker allocated no global FFT.")
        qualified=[r for r in large if r['passed']]
        if two['passed'] and qualified:
            best=min(qualified,key=lambda r:r['maximum_worker_history_compute_s'])
            lines.append(f"- Among passed layouts, {best['layout']} achieved the lowest busiest-worker compute time, {best['maximum_worker_history_compute_s']:.2f} s versus {two['maximum_worker_history_compute_s']:.2f} s with two slabs. Sampled RSS was {best['max_sampled_worker_rss_mib']:.1f} vs {two['max_sampled_worker_rss_mib']:.1f} MiB, and total payload was {best['total_payload_bytes']/1e6:.1f} vs {two['total_payload_bytes']/1e6:.1f} MB. Maximum worker history pair counts were {best['maximum_worker_history_pairs']:,} vs {two['maximum_worker_history_pairs']:,}.")
        else:
            lines.append("- No accuracy-qualified reduction versus two slabs can be established for this seed from the observed runs.")
        for r in large:
            if r['layout']=='weak16':
                lines.append(f"- Weak scaling, seed {seed}: ideal E=Tsmall/Tlarge={r['weak_ideal_efficiency']:.3f}. Accuracy-qualified: {r['weak_accuracy_comparable']}. Both layouts average 864 owners per worker; transverse faces become ghost boundaries in the larger run.")
        low=min(large,key=lambda r:r['ideal_parallel_compute_estimate_s'])
        lines.append(f"- Smallest modeled critical path for seed {seed}: {low['layout']}, coordinator fraction {low['coordinator_seconds']/low['ideal_parallel_compute_estimate_s']:.1%}. Qualification depends on the gate table above.")
    lines+=['','## Momentum diagnostics','',
        'Every layout has a worst-interval four-condition short-force replay. A supplemental 16-condition replay of each large two-slab run varies cutoff (12.5/20 Mpc/h), sources (private/full), clock (private/union) and global updates (one/two). The initial membership and clocks are held fixed, and the midpoint belongs to all schedules. Signed conditional vector contrasts include every interaction order. These local controls cannot uniquely apportion integrated full-history drift. Pair truncation is symmetric for a full source and shared clock; it can still interact with missing ghosts or different trajectories.']
    for seed in (42,316927):
        path=root/f'n24-seed{seed}/slab2/factorial.json'
        if path.exists():
            m=read(path)
            lines+=['',f"Seed {seed}, interval {m['interval']} ({m['a']:.5g}–{m['b']:.5g}). Norms of signed contrasts in mean canonical momentum:"]
            for name,vec in m['vector_contrasts'].items():
                lines.append(f"- {name}: {np.linalg.norm(vec):.3g}")
    lines+=['','## Comparison with Phase 3G','',
        'Phase 3G used 96 Mpc/h and 1,728 particles. Two slabs at 128 intervals passed both seeds with ghost/owner ≈0.52 and projected exchange ≈41.95 MB. The 13,824-particle geometry test in 3G used a tiled snapshot. Here, the large-box table reports actual full histories with independent long-wavelength modes. The realizations and timing conditions differ, so changes in error or speed cannot be attributed solely to box size. [Phase 3G report](../phase-3g/report.md)',
        '','## Reproduce','',
        'From the repository root with the versions in [environment.json](cosmological/environment.json). Start in a fresh external data directory; complete files can be reused by the campaign driver.',
        '```bash','export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1','DATA="$HOME/OU-data/phase-3h"',
        '.venv/bin/python -m tests.phase3h_campaign "$DATA"',
        '.venv/bin/python -m tests.phase3h_report "$DATA" results/phase-3h/cosmological','```',
        '','[Raw metrics](cosmological/raw/) · [Scaling data](cosmological/scaling.json) · [Development density, P(k), momentum and boundary errors](cosmological/physics-42.png) · [Holdout figures](cosmological/physics-316927.png) · [Performance figures](cosmological/scaling.png) · [Distance-binned force errors](cosmological/boundary.png)',
        '','The historical synthetic report is preserved at commit 0a4b3ae. No large simulation arrays are stored in Git.']
    (out.parent/'report.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    report(Path(sys.argv[1]),Path(sys.argv[2]))
