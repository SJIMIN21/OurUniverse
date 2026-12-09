import { useCallback, useEffect, useRef, useState } from "react";
import type { Snapshot } from "../api/types";
import { FrameStore, sameIds, type Frame, type PlayState } from "./playback";

export interface PlayerHandle {
  stateRef: React.MutableRefObject<PlayState>;
  /** Element whose [data-hud] descendants the renderer fills in the frame it draws. */
  hudRoot: React.RefObject<HTMLElement>;
  totalSteps: number | null;
}

interface Opts {
  list: Snapshot[];
  /** Indices into list that have data for `kind`, ascending. */
  playable: number[];
  kind: Frame["kind"];
  lod: number;
  /** 3D only: blend positions between saved snapshots (visualization interpolation). */
  smooth: boolean;
  /** Time each saved snapshot (snapshots mode) or each snapshot interval (smooth mode) takes. */
  holdMs: number;
  /** Changes when the simulation changes; drops all frames. */
  resetKey: string;
  hudRoot: React.RefObject<HTMLElement>;
  totalSteps: number | null;
}

const PREFETCH = 3;

/**
 * Drives Explore's playback. A snapshot is shown only once its frame is completely loaded (fixed LOD, density
 * computed, image decoded); playback never advances to a frame that is not ready, it waits on the current one.
 * Seeking keeps the current frame on screen until the requested one is ready.
 */
export function usePlayback(o: Opts) {
  const store = useRef(new FrameStore(12));
  const stateRef = useRef<PlayState>({ from: null, to: null, t: 0, version: 0 });
  const [shown, setShown] = useState<Frame | null>(null);
  const [want, setWant] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const opts = useRef(o);
  opts.current = o;

  const commit = useCallback((f: Frame) => {
    stateRef.current = { from: f, to: null, t: 0, version: stateRef.current.version + 1 };
    setShown(f);
  }, []);

  const prefetch = useCallback((k: number) => {
    const { list, playable, kind, lod } = opts.current;
    const ahead = playable.filter((p) => p > k).slice(0, PREFETCH);
    for (const p of ahead) store.current.load(list[p], p, kind, lod).catch(() => {});
    store.current.trim(k - 2, (ahead[ahead.length - 1] ?? k) + 1);
  }, []);

  useEffect(() => {
    store.current.clear();
    stateRef.current = { from: null, to: null, t: 0, version: stateRef.current.version + 1 };
    setShown(null); setWant(null); setPlaying(false); setError(null);
  }, [o.resetKey]);

  const target = want ?? o.list.length - 1;

  // Seek (slider, view or LOD change): load the requested frame, keep the current one until it is ready.
  useEffect(() => {
    if (playing || !o.list.length) return;
    const s = o.list[target];
    const cur = stateRef.current;
    if (!s || !o.playable.includes(target)) {
      // Nothing to draw for this step in this view: clear the canvas instead of leaving another step's data up.
      if (cur.from) { stateRef.current = { from: null, to: null, t: 0, version: cur.version + 1 }; setShown(null); }
      return;
    }
    if (cur.from && !cur.to && cur.from.kind === o.kind && cur.from.snapshot.snapshot_id === s.snapshot_id
      && (cur.from.kind === "map" || cur.from.lod === o.lod)) return;
    let cancelled = false;
    setError(null);
    store.current.load(s, target, o.kind, o.lod).then(
      (f) => { if (!cancelled) { commit(f); prefetch(target); } },
      (e) => { if (!cancelled) setError(String(e?.message ?? e)); },
    );
    return () => { cancelled = true; };
  }, [target, o.kind, o.lod, o.list, o.playable, playing, commit, prefetch]);

  // Playback loop: advance only to frames that are ready.
  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    let committedAt = performance.now();
    let blendStart: number | null = null;
    let lastFrom: Frame | null = null;
    let switching = "";
    const tick = (now: number) => {
      const { list, playable, kind, lod, smooth, holdMs } = opts.current;
      const st = stateRef.current;
      const cur = st.from;
      if (!cur || cur.kind !== kind) {
        // View switched during playback: load this view's frame at the same point and continue from there.
        const k = playable.find((p) => p >= (cur?.index ?? 0)) ?? playable[0];
        if (k === undefined) { setPlaying(false); return; }
        if (switching !== `${kind}:${k}`) {
          switching = `${kind}:${k}`;
          store.current.load(list[k], k, kind, lod).then((f) => { if (opts.current.kind === f.kind) { commit(f); setWant(k); } }, () => setPlaying(false));
        }
        raf = requestAnimationFrame(tick);
        return;
      }
      if (cur !== lastFrom) { lastFrom = cur; committedAt = now; blendStart = null; prefetch(cur.index); }
      const nextK = playable.find((k) => k > cur.index);
      if (nextK === undefined) { setPlaying(false); return; }
      const next = store.current.peek(list[nextK], kind, lod);
      const blendable = smooth && next && cur.kind === "particles" && next.kind === "particles" && sameIds(cur.ids, next.ids);
      if (blendable) {
        // Show the saved snapshot exactly for a quarter of the interval, then blend toward the next one.
        const dwell = holdMs * 0.25, blend = holdMs - dwell;
        if (blendStart === null && now - committedAt >= dwell) blendStart = now;
        if (blendStart !== null) {
          const t = (now - blendStart) / blend;
          if (t >= 1) { commit(next!); setWant(nextK); }
          else stateRef.current = { from: cur, to: next, t, version: st.version + 1 };
        }
      } else if (next && now - committedAt >= holdMs) {
        commit(next); setWant(nextK);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      // Pausing mid-blend returns to the saved snapshot the blend started from.
      const st = stateRef.current;
      if (st.to && st.from) stateRef.current = { from: st.from, to: null, t: 0, version: st.version + 1 };
    };
  }, [playing, commit, prefetch]);

  const play = useCallback(() => {
    if (playing) { setPlaying(false); return; }
    const { list, playable, kind, lod } = opts.current;
    if (playable.length < 2) return;
    const cur = stateRef.current.from;
    const atEnd = !cur || cur.index >= playable[playable.length - 1];
    if (!atEnd) { setPlaying(true); return; }
    const k0 = playable[0];
    store.current.load(list[k0], k0, kind, lod).then((f) => { commit(f); setWant(k0); setPlaying(true); }, (e) => setError(String(e?.message ?? e)));
  }, [playing, commit]);

  const seek = useCallback((k: number) => { setPlaying(false); setWant(k); }, []);

  const pending = o.playable.includes(target) && (!shown || shown.kind !== o.kind || shown.index !== target);
  const handle: PlayerHandle = { stateRef, hudRoot: o.hudRoot, totalSteps: o.totalSteps };
  return { shown, target, playing, play, seek, pending, error, handle };
}
