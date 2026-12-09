"""Summarize a playback-check.mjs recording.

    python scripts/e2e/playback_analyze.py <recording dir> [--expect N]

Reads timeline.json (per animation frame: WebGL points drawn, HUD redshift, <img> state, window.__playback),
requests.json and the screencast frames, and prints/writes summary.json:
  - the order of HUD redshifts shown (must be monotonic during forward playback, no skipped snapshots)
  - per shown snapshot: the distinct WebGL point counts drawn while it was on the HUD (LOD changes),
    animation frames where 0 points were drawn, and frames where HUD and drawn data disagree (when __playback exists)
  - map view: frames where the <img> was not decoded (complete=false or naturalWidth=0), and image box changes
  - luminance of the viewer area per screencast frame and the largest frame-to-frame jumps
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def main():
    d = Path(sys.argv[1])
    expect = int(sys.argv[sys.argv.index('--expect') + 1]) if '--expect' in sys.argv else None
    tl = json.loads((d / 'timeline.json').read_text())
    frames = tl['frames']
    view = tl['view']
    out = {'view': view, 'mode': tl['mode'], 'animation_frames': len(frames)}

    # ---- HUD sequence (what the user reads) and what was drawn while it was shown
    seq = []
    for f in frames:
        if not seq or seq[-1]['hud'] != f['hud']:
            seq.append({'hud': f['hud'], 't0': f['t'], 'frames': 0, 'points': {}, 'zero_frames': 0, 'img_pending': 0, 'img_rects': set(), 'pb': set()})
        s = seq[-1]
        s['frames'] += 1
        s['t1'] = f['t']
        if view == '3d':
            s['points'][f['points']] = s['points'].get(f['points'], 0) + 1
            if f['points'] == 0:
                s['zero_frames'] += 1
        else:
            img, cv = f.get('img'), f.get('canvas')
            if cv:  # fixed canvas: "not decoded" means nothing drawn, or a different snapshot drawn than the HUD/log says
                if not cv['w'] or not cv['visible'] or (f.get('pb') and cv['snapshot'] != f['pb'].get('snapshot_id')):
                    s['img_pending'] += 1
                r = cv['rect']
                s['img_rects'].add((round(r['x']), round(r['y']), round(r['width']), round(r['height'])))
            else:
                if not img or not img['complete'] or not img['w']:
                    s['img_pending'] += 1
                if img:
                    r = img['rect']
                    s['img_rects'].add((round(r['x']), round(r['y']), round(r['width']), round(r['height'])))
        if f.get('pb'):
            s['pb'].add(f['pb'].get('snapshot_id'))
    zs = [float(re.search(r'[-\d.]+$', s['hud']).group()) for s in seq if s['hud']]
    out['hud_sequence'] = [s['hud'] for s in seq]
    out['distinct_snapshots_shown'] = len(seq)
    out['monotonic_z'] = all(b <= a for a, b in zip(zs, zs[1:]))
    if expect:
        out['expected_snapshots'] = expect
    rows = []
    for s in seq:
        row = {'hud': s['hud'], 'ms': round(s['t1'] - s['t0'], 1), 'frames': s['frames']}
        if view == '3d':
            row['points_drawn'] = {str(k): v for k, v in sorted(s['points'].items())}
            row['lod_changes_while_shown'] = max(0, len([k for k in s['points'] if k]) - 1)
            row['zero_point_frames'] = s['zero_frames']
        else:
            row['img_not_decoded_frames'] = s['img_pending']
            row['img_boxes'] = sorted(s['img_rects'])
        if s['pb']:
            row['rendered_snapshot_ids'] = sorted(x for x in s['pb'] if x)
        rows.append(row)
    out['per_snapshot'] = rows
    if view == '3d':
        out['snapshots_with_lod_change'] = sum(r['lod_changes_while_shown'] > 0 for r in rows)
        out['snapshots_with_zero_point_frames'] = sum(r['zero_point_frames'] > 0 for r in rows)
        counts = sorted({int(k) for r in rows for k in r['points_drawn'] if int(k)})
        out['distinct_point_counts'] = counts
    else:
        out['snapshots_with_undecoded_image_frames'] = sum(r['img_not_decoded_frames'] > 0 for r in rows)
        out['distinct_image_boxes'] = sorted({b for r in rows for b in r['img_boxes']})

    # ---- per animation frame: does the HUD text equal what the renderer says it drew in that frame?
    with_pb = [f for f in frames if f.get('pb') and f['hud']]
    if with_pb:
        out['frames_hud_vs_rendered_mismatch'] = sum(f['hud'] != f['pb']['hud'] for f in with_pb)
        out['frames_checked_hud_vs_rendered'] = len(with_pb)
        if view == '3d':
            # every frame after the first commit must draw exactly the committed particle count
            out['frames_points_differ_from_committed_count'] = sum(1 for f in with_pb if f['points'] and f['pb'].get('count') and f['points'] != f['pb']['count'])

    if tl.get('playback'):
        allpb = tl['playback']
        # playback starts from the frame on screen when Play was pressed; earlier commits belong to the page load/rewind
        before = [k for k, p in enumerate(allpb) if p['commit_ms'] < tl['t0'] and p.get('kind', 'real') == 'real']
        allpb = allpb[before[-1]:] if before else allpb
        pb = [p for p in allpb if p.get('kind', 'real') == 'real']
        out['interpolated_intervals'] = sum(p.get('kind') == 'interpolated' for p in allpb)
        out['committed_frames'] = len(pb)
        out['committed_ids'] = [p['snapshot_id'] for p in pb]
        out['committed_lods'] = sorted({p.get('lod') for p in pb})
        dt = [p['commit_ms'] - p['ready_ms'] for p in pb if p.get('ready_ms') is not None]
        out['ready_to_commit_note'] = 'time a ready frame waited before it was drawn (prefetch makes this the hold time)'
        if dt:
            out['ready_to_commit_ms'] = {'median': float(np.median(dt)), 'max': float(np.max(dt))}
        lt = [p['ready_ms'] - p['request_ms'] for p in pb if p.get('ready_ms') is not None]
        if lt:
            out['request_to_ready_ms'] = {'median': float(np.median(lt)), 'max': float(np.max(lt))}
        gaps = np.diff([p['commit_ms'] for p in pb])
        if len(gaps):
            out['interval_between_commits_ms'] = {'median': float(np.median(gaps)), 'min': float(gaps.min()), 'max': float(gaps.max())}
        out['committed_counts'] = sorted({p.get('count') for p in pb if p.get('count')})
        ids = out['committed_ids']
        out['committed_unique'] = len(set(ids))
        out['committed_in_order'] = ids == sorted(ids, key=lambda x: int(x.rsplit('.', 1)[1]))

    # ---- luminance of the viewer area in the screencast
    fm = json.loads((d / 'frames.json').read_text())['frames']
    lum = []
    for f in fm:
        im = Image.open(d / 'frames' / f['file']).convert('L')
        w, h = im.size
        box = (int(w * .30), int(h * .10), int(w * .97), int(h * .85)) if view == '3d' else (int(w * .30), int(h * .05), int(w * .97), int(h * .85))
        a = np.asarray(im.crop(box), dtype=np.float32)
        lum.append(float(a.mean()))
    lum = np.array(lum)
    if len(lum) > 2:
        jumps = np.abs(np.diff(lum))
        rel = jumps / np.maximum(lum[:-1], 1)
        order = np.argsort(rel)[::-1][:8]
        out['luminance'] = {'frames': len(lum), 'mean': float(lum.mean()), 'min': float(lum.min()), 'max': float(lum.max()),
                            'jumps_over_15pct': int((rel > .15).sum()), 'jumps_over_30pct': int((rel > .30).sum()),
                            'largest_relative_jumps': [{'frame': fm[i + 1]['file'], 'from': round(float(lum[i]), 2), 'to': round(float(lum[i + 1]), 2)} for i in order]}
    req = json.loads((d / 'requests.json').read_text())
    if req:
        ms = np.array([r['ms'] for r in req if r['ms'] and r['ms'] > 0])
        out['requests'] = {'count': len(req), 'median_ms': float(np.median(ms)) if len(ms) else None,
                           'max_ms': float(ms.max()) if len(ms) else None,
                           'lod_levels': sorted({int(r['url'].split('lod=')[1].split('&')[0]) for r in req if 'lod=' in r['url']})}
    (d / 'summary.json').write_text(json.dumps(out, indent=1, default=list))
    keys = [k for k in out if k not in ('per_snapshot', 'hud_sequence', 'committed_ids')]
    print(json.dumps({k: out[k] for k in keys}, indent=1, default=list))


if __name__ == '__main__':
    main()
