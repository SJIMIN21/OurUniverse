import { useEffect, useRef } from "react";
import { hudFor, recordApplied, writeHud } from "../lib/playback";
import type { PlayerHandle } from "../lib/usePlayback";

/**
 * Density map playback on one fixed canvas. Frames arrive already decoded (ImageBitmap), so a frame is drawn in a
 * single animation frame together with its HUD text; the canvas keeps the previous image until then and its size
 * never changes between snapshots (every density PNG has the same pixel size and plot box).
 */
export default function MapCanvas({ player, label }: { player: PlayerHandle; label: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    let raf = 0;
    let seen = -1;
    const tick = () => {
      const st = player.stateRef.current;
      const f = st.from;
      const c = ref.current;
      if (c && !f && st.version !== seen) { seen = st.version; c.style.visibility = "hidden"; }
      if (c && f && f.kind === "map" && st.version !== seen) {
        seen = st.version;
        if (c.width !== f.bitmap.width || c.height !== f.bitmap.height) { c.width = f.bitmap.width; c.height = f.bitmap.height; }
        c.getContext("2d")!.drawImage(f.bitmap, 0, 0);
        c.dataset.snapshot = f.snapshot.snapshot_id;
        c.style.visibility = "visible";
        const h = hudFor(st, player.totalSteps);
        if (h) {
          writeHud(player.hudRoot.current, h);
          recordApplied(st, "map", h);
        }
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [player.stateRef, player.hudRoot, player.totalSteps]);
  return <canvas ref={ref} width={0} height={0} role="img" aria-label={label} style={{ visibility: "hidden" }} />;
}
