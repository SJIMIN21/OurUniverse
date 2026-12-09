# Explore playback stabilization (user portal)

Data: the visualization reference run (`sim_ref_visual-reference-64-run`, 64³ particles, 33 engine snapshots
z = 49 → 0, ≈ 540 MB HDF5; see `docs/visual-reference-run.md` on `visualization/reference-run`). Used as is: no engine
change, no rerun. Measured in Google Chrome (Playwright, 1280×800, DPR 1) against the local dev stack.

## How it was measured

`scripts/e2e/playback-check.mjs` plays all 33 snapshots and records, without trusting the app:

- every WebGL `drawArrays(POINTS)` call, summed per animation frame (particles actually drawn);
- per animation frame: the HUD redshift text, the density map `<img>`/canvas state and box, `window.__playback.current`;
- a CDP screencast (luminance per frame) and every particle/density request.

`scripts/e2e/playback_analyze.py <dir> --expect 33` turns that into `summary.json`. Summaries are in
`docs/portal/playback/`; raw recordings (frames, timelines) are not committed.

## Root cause (before, reproduced)

| Suspect | Finding |
|---|---|
| Progressive LOD on every snapshot change (3D) | **Cause.** 32 of 33 transitions drew the 8,192-particle level for 2–6 frames, then 262,144 (`before-3d-snapshots`: point counts `[8192, 262144]`, requests at LOD 0, 1 and 2, LOD 2 duplicating LOD 1). |
| Particle size / brightness depending on count | **Cause (amplifies the above).** Point size was `∝ 1/√n` (5.7× larger at 8,192) and the density colour grid was `∛n·0.6` cells (12 vs 38), so the coarse frames looked bigger, blurrier and differently coloured: the visible flash (`before-3d-lod-flash.jpg`, left full set, right the 8,192 frame at the same z). Viewer luminance dipped ≈ 10 % (25.0 → 21.5). |
| Async loading, HUD vs data | **Cause.** A `setInterval` advanced the slider every 1.4 s / 0.45 s regardless of loading; the HUD showed the new z immediately while the old (or coarse) particles were still on screen. No prefetch. |
| Image load/decode delay (2D) | **Cause.** Swapping `<img src>` left 1–2 animation frames with no decoded image in 31 of 33 transitions (`before-map-snapshots`). |
| Dropped / out-of-order frames | Not observed locally (33/33, monotonic), but nothing prevented it: the timer skipped ahead whenever a load took longer than the interval. |
| Periodic boundary crossing | Not a cause in snapshots mode: real data was never tweened. Relevant only for the new smooth mode (below). |
| PNG plot area / axes | Not a cause: all 33 PNGs have the same size and the same plot box (checked per pixel), and the `<img>` box never moved. |

## What changed

`apps/user-portal/src/lib/playback.ts`, `lib/usePlayback.ts`, `lib/interp.ts`, `components/MapCanvas.tsx`;
`Explore.tsx` and `UniverseView.tsx` use them (the landing page keeps its own one-shot loader).

- **Fixed LOD.** One level for the whole playback: the device's top level clamped to what the server offers (here
  LOD 1 = all 262,144). No progressive refinement in Explore. Point size and density grid follow from that count,
  so they are constant during playback.
- **Prefetch, switch only when ready.** A frame store loads the next 3 snapshots ahead (particles + density
  estimate, or a decoded `ImageBitmap`). Playback advances only when the next frame is complete; if it is late the
  current snapshot stays on screen (playback waits, never skips). Seeking keeps the current frame until the requested
  one is ready.
- **Atomic frame + HUD.** React no longer renders the redshift/a/step/age. The renderer writes them into `[data-hud]`
  slots in the same animation frame in which it uploads the particle arrays or draws the map, so HUD and image can
  never disagree. `window.__playback` logs every applied frame (snapshot id, LOD, count, request/ready/commit times).
- **Camera.** The WebGL canvas and orbit controls are not remounted between frames; only buffers change.
- **2D map.** Drawn on one canvas whose size is the PNG size (identical for all snapshots); the previous image stays
  until the next decoded one is drawn.
- **Smooth 3D (optional, "Smooth" toggle, `?smooth=1`).** Between two saved snapshots with identical particle ids in the
  same order, positions move along the **minimum-image** displacement in the periodic box (no streak across the box for
  particles that cross a face); colours blend. Each saved snapshot is shown with the **engine's coordinates unchanged**
  for the first quarter of its interval. During blending the HUD shows `z ≈` and a dashed "Visualization
  interpolation — not computed by the engine" note naming the two saved steps. "Saved steps" (default) shows only the
  engine snapshots.

## Results (after; all 33 snapshots)

| Check | Before 3D | After 3D | After 3D smooth | After 3D, +400 ms latency | Before map | After map |
|---|---|---|---|---|---|---|
| Snapshots shown, in order | 33, monotonic | 33, monotonic | 33 saved + 32 blends, monotonic | 33, monotonic | 33, monotonic | 33, monotonic |
| Committed snapshot ids unique / in order | — | 33 / yes | 33 / yes | 33 / yes | — | 33 / yes |
| Particle counts drawn | 8,192 and 262,144 | 262,144 only | 262,144 only | 262,144 only | — | — |
| Snapshots with an LOD change while shown | 32 | 0 | 0 | 0 | — | — |
| Frames whose drawn count ≠ committed count | — | 0 / 2,868 | 0 / 2,866 | 0 / 2,866 | — | — |
| Frames where HUD ≠ rendered frame | (HUD led data) | 0 / 2,868 | 0 / 2,866 | 0 / 2,866 | (HUD led image) | 0 / 1,001 |
| Snapshots with frames lacking a decoded image | — | — | — | — | 31 | 0 |
| Map box (x, y, w, h) | — | — | — | — | 550,188,500,400 | 550,188,500,400 |
| LOD requested | 0, 1, 2 | 1 | 1 | 1 | — | — |
| Viewer luminance range | 21.5–25.0 | 24.2–25.6 (smooth drift with z) | 24.1–26.0 | 24.2–25.6 | 61.1–64.7 | 61.1–64.7 |
| Interval between snapshot switches, median (max) | timer 1,400 | 1,425 (5,402*) | 1,433 (5,389*) | 1,427 (3,508) | timer 450 | 467 (4,516*) |
| Request → frame ready, median (max) | — | 80 (201) ms | 69 (213) ms | 1,426 (3,466) ms | — | 24 (28) ms |

\* the first interval includes the 4 s the script waits on snapshot 0 before pressing Play.
With 400 ms added latency, loads (1.4–3.5 s) are slower than the 1.4 s hold, and playback waited for the next frame
instead of skipping: still 33/33 in order with no coarse frames.

Data checks (not browser):

- `snapshot-match.json` (`scripts/e2e/snapshot_match.py`): for all 33 snapshots the served particle positions equal
  the HDF5 `x / box` for the same ids (worst difference 3.0×10⁻⁸ box units, float32 rounding), ids are identical and in
  the same order in every snapshot, and step / a / z equal each checkpoint's manifest.
- `interp-check.json` (`scripts/e2e/interp-check.mts`, runs the viewer's own `lib/interp.ts` on the served arrays): over
  32 intervals, 32,313 particle–interval face crossings. Interpolation is exact at t = 0 and t = 1, stays inside
  [0, 1), and the largest jump between 30 sub-steps is 1.4×10⁻³ box (= the largest real displacement / 30); naive linear
  interpolation would jump 4.7×10⁻² box per sub-step (a crossing particle sweeping across the box).

## Re-running

```bash
scripts/dev-portals.sh                       # dev stack; the run dir must be under results/ (hardlinked, not symlinked)
NODE_PATH=<playwright> PW_CHANNEL=chrome node scripts/e2e/playback-check.mjs --view 3d --mode snapshots --out /tmp/pb/3d
NODE_PATH=<playwright> PW_CHANNEL=chrome node scripts/e2e/playback-check.mjs --view 3d --mode smooth --out /tmp/pb/smooth
NODE_PATH=<playwright> PW_CHANNEL=chrome node scripts/e2e/playback-check.mjs --view map --out /tmp/pb/map
python scripts/e2e/playback_analyze.py /tmp/pb/3d --expect 33
python scripts/e2e/snapshot_match.py results/visual-reference-64/run --out /tmp/pb/snapshot-match.json
apps/user-portal/node_modules/.bin/tsx scripts/e2e/interp-check.mts --out /tmp/pb/interp-check.json
```

## Limits

- Measured on one Mac (Apple silicon, Chrome) with the server on localhost. Phones get LOD 1 as well here because the
  server offers only two levels (8,192 and all); a phone that cannot hold 262,144 points would need a server level in
  between, chosen once per playback.
- Smooth mode is a display aid. Its in-between frames are linear in comoving position and log-linear in a; they are
  not trajectories and not engine output.
