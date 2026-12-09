import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import type { Provenance } from "../api/types";
import { FUTURE_LAYERS } from "../api/types";
import { api } from "../api/client";
import { useApi } from "../lib/useApi";
import { useAuth } from "../lib/auth";
import { fmt, fmtZ, zOf } from "../lib/format";
import { hudFor, playbackLod, writeHud, type Frame } from "../lib/playback";
import { usePlayback } from "../lib/usePlayback";
import MapCanvas from "../components/MapCanvas";
import UniverseView, { deviceLods, DENSITY_RANGE, DENSITY_STOPS, GROUP_COLORS, type ColorMode, type Highlight, type IdGroup } from "../components/UniverseView";
import { PartitionLegend } from "../components/DistributedReportPanel";
import { VizBadge } from "./Landing";

type View = "3d" | "map";

export default function Explore() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const [params] = useSearchParams();
  const sims = useApi(() => api.simulations(), []);
  const [simId, setSimId] = useState<string | null>(params.get("sim"));
  // Without ?sim=, open the most complete real run: a finished reference run that reaches the latest epoch,
  // then the most particles (the visualization reference run, z = 49 → 0), not the short Phase 2A test.
  const defaultSim = useMemo(() => {
    const done = (sims.data ?? []).filter((s) => s.mode === "reference" && s.status === "completed");
    return [...done].sort((x, y) => y.target_a - x.target_a || y.particles_per_side - x.particles_per_side)[0] ?? sims.data?.[0] ?? null;
  }, [sims.data]);
  const sim = sims.data?.find((s) => s.simulation_id === simId) ?? defaultSim;
  const snaps = useApi(async () => (sim ? api.snapshots(sim.simulation_id) : { data: [], provenance: "mock" as Provenance }), [sim?.simulation_id]);
  const list = snaps.data ?? [];
  const [view, setView] = useState<View>("3d");
  const [smooth, setSmooth] = useState(params.get("smooth") === "1");
  const [mine, setMine] = useState(params.get("mine") === "1");
  const [colorMode, setColorMode] = useState<ColorMode>("density");
  const [spin, setSpin] = useState(false);
  const [resetKey, setResetKey] = useState(0);
  const lods = useMemo(() => deviceLods(2), []);
  // One LOD for every frame: the device's top level, clamped to what the server has (no progressive refinement).
  const lod = useMemo(() => playbackLod(list, lods[lods.length - 1]), [list, lods]);
  const hudRoot = useRef<HTMLDivElement>(null);

  const distributed = sim?.mode === "distributed";
  const local = sim?.mode === "local_distributed";
  // Which worker process computed which particles (local split runs only).
  const groups: IdGroup[] | null = useMemo(
    () => sim?.partition?.workers.map((w, k) => ({ label: w.worker, ranges: [[w.id_start, w.id_end]] as [number, number][], color: GROUP_COLORS[k % GROUP_COLORS.length] })) ?? null,
    [sim?.partition],
  );
  const myWork = useApi(
    async () => (user && sim && distributed ? api.myWork(sim.simulation_id) : { data: null, provenance: "mock" as Provenance }),
    [user?.user_id, sim?.simulation_id],
  );
  const highlight: Highlight | null = useMemo(
    () => (mine && myWork.data?.particle_ranges.length ? { ranges: myWork.data.particle_ranges } : null),
    [mine, myWork.data],
  );

  // Playback walks the steps that have data for the current view.
  const playable = useMemo(() => list.map((s, k) => ({ s, k })).filter(({ s }) => (view === "3d" ? s.lods.length > 0 : Boolean(s.density_image))).map(({ k }) => k), [list, view]);
  const player = usePlayback({
    list, playable, kind: view === "3d" ? "particles" : "map", lod, smooth: smooth && view === "3d",
    holdMs: view === "map" ? 450 : 1400, resetKey: sim?.simulation_id ?? "", hudRoot, totalSteps: sim?.total_steps ?? null,
  });
  const i = Math.max(0, Math.min(player.target, list.length - 1));
  // Panel text follows the frame on screen; the slider follows the request.
  const snap = player.shown?.snapshot ?? list[i] ?? null;
  const prov = player.shown?.kind === "particles" ? player.shown.provenance : null;
  const shownCount = player.shown?.kind === "particles" ? player.shown.ids.length : null;
  const has3d = (snap?.lods.length ?? 0) > 0;
  const hasMap = Boolean(list[i]?.density_image);
  const anyMap = list.some((s) => s.density_image);
  useEffect(() => {
    setView("3d");
    setColorMode(sim?.partition ? "group" : "density");
  }, [sim?.simulation_id]); // eslint-disable-line react-hooks/exhaustive-deps
  const roleOf = (k: number) => (list.length > 1 && k === 0 ? t("Initial") : k === list.length - 1 ? (sim?.status === "completed" ? t("Final") : t("Latest")) : `${t("Step")} ${list[k].step}`);

  // Steps with nothing to draw in this view still get their redshift etc. in the HUD.
  useEffect(() => {
    if (player.shown || !snap) return;
    writeHud(hudRoot.current, hudFor({ from: { snapshot: snap } as Frame, to: null, t: 0, version: 0 }, sim?.total_steps ?? null));
  }, [player.shown, snap, sim?.total_steps]);
  const playing = player.playing;
  const loading = player.pending;

  // HUD values (redshift, a, step, age) are written by the renderer in the animation frame that draws the data
  // they describe; React only lays out empty [data-hud] slots, so it can never show a newer snapshot's numbers.
  return (
    <div className="explore" ref={hudRoot} data-interpolated="0">
      {view === "3d" && (
        <UniverseView snapshotId={null} lods={lods} interactive autoRotate={spin} highlight={highlight}
          colorMode={colorMode} groups={groups} resetKey={resetKey} player={player.handle} />
      )}
      {snap && (
        <div className="explore-hud num" aria-live="polite">
          <div className="hud-z" data-hud="z" />
          <div>{list.length > 1 && list.length <= 6 && <>{roleOf(i)} · </>}a = <span data-hud="a" /> · {t("step")} <span data-hud="step" /></div>
          <div>{t("cosmic age")} ≈ <span data-hud="age" /> Gyr</div>
          <div className="hud-interp" role="note">
            <strong>{t("Visualization interpolation")}</strong>
            <div data-hud="label" />
          </div>
          {view === "3d" && has3d && colorMode === "density" && (
            <div className="hud-legend">
              <div className="hud-bar" style={{ background: `linear-gradient(to right, ${DENSITY_STOPS.map(([p, r, g, b]) => `rgb(${r * 255},${g * 255},${b * 255}) ${p * 100}%`).join(",")})` }} />
              <div className="row" style={{ justifyContent: "space-between", gap: 0 }}><span>{DENSITY_RANGE[0]}</span><span>log₁₀ ρ/ρ̄</span><span>{DENSITY_RANGE[1]}</span></div>
            </div>
          )}
          {view === "3d" && has3d && colorMode === "group" && sim && (
            <div className="hud-legend" style={{ textAlign: "left", width: 250, color: "var(--text-2)" }}>
              <PartitionLegend sim={sim} compact />
              <div className="faint" style={{ fontSize: 11, marginTop: 4 }}>{t("Brightness follows local density.")}</div>
            </div>
          )}
          {view === "3d" && has3d && (
            <div className="row" style={{ gap: 6, marginTop: 8, justifyContent: "flex-end", flexWrap: "wrap" }}>
              {groups ? (
                <div className="segmented" role="radiogroup" aria-label={t("Colour")}>
                  {([["group", t("By worker")], ["density", t("Density")], ["plain", t("Plain")]] as [ColorMode, string][]).map(([m, l]) => (
                    <button key={m} role="radio" aria-checked={colorMode === m} className={colorMode === m ? "active" : ""} onClick={() => setColorMode(m)}>{l}</button>
                  ))}
                </div>
              ) : (
                <button className="btn small secondary" onClick={() => setColorMode(colorMode === "density" ? "plain" : "density")}>
                  {colorMode === "density" ? t("Plain colour") : t("Colour by density")}
                </button>
              )}
              <div className="segmented" role="radiogroup" aria-label={t("Playback")}>
                <button role="radio" aria-checked={!smooth} className={!smooth ? "active" : ""} onClick={() => setSmooth(false)} title={t("Show only the saved engine snapshots")}>{t("Saved steps")}</button>
                <button role="radio" aria-checked={smooth} className={smooth ? "active" : ""} onClick={() => setSmooth(true)} title={t("Blend positions between saved snapshots for viewing; frames in between are not computed by the engine")}>{t("Smooth")}</button>
              </div>
              <button className="btn small secondary" onClick={() => setSpin(!spin)} aria-pressed={spin}>{spin ? t("Stop rotation") : t("Rotate")}</button>
              <button className="btn small secondary" onClick={() => setResetKey(resetKey + 1)}>{t("Reset view")}</button>
            </div>
          )}
        </div>
      )}
      {view === "3d" && snap && !has3d && (
        <div className="explore-note">
          <p>{t("Particle positions were saved only at the end of this run.")}</p>
          {anyMap && <button className="btn small secondary" onClick={() => setView("map")}>{t("Show density map for this step")}</button>}
        </div>
      )}
      {view === "map" && (
        <div className="explore-map">
          {hasMap || player.shown?.kind === "map" ? (
            <MapCanvas player={player.handle} label={t("Projected dark matter density")} />
          ) : <p className="faint">{t("No density map for this step.")}</p>}
        </div>
      )}

      <aside className="explore-panel stack" style={{ gap: 12 }}>
        <div>
          {sims.data && sims.data.length > 1 ? (
            <select className="input" style={{ height: 38, width: "100%" }} value={sim?.simulation_id} onChange={(e) => setSimId(e.target.value)} aria-label={t("Simulation")}>
              {sims.data.map((s) => <option key={s.simulation_id} value={s.simulation_id}>{s.name}</option>)}
            </select>
          ) : <h3>{sim?.name ?? t("Universe")}</h3>}
          <div style={{ marginTop: 8 }}><VizBadge prov={view === "map" ? snap?.provenance ?? null : prov ?? snap?.provenance ?? null} validation={snap?.validation} /></div>
          {snap && <p className="faint" style={{ fontSize: 12, marginTop: 8 }}>{snap.source_note}</p>}
        </div>

        {local && (
          <div className="explore-callout">
            <div style={{ fontWeight: 600, fontSize: 13 }}>{t("Split across {{n}} local workers", { n: sim?.partition?.workers.length ?? 2 })}</div>
            <p className="faint" style={{ fontSize: 12, margin: "4px 0 0" }}>
              {t("Real engine output. A coordinator and worker processes on one machine computed this box and matched the single-process result at every step. No remote computers or participants were involved.")} {t("At this early time particles have moved only slightly, so both snapshots still show the starting lattice.")}
            </p>
            <Link className="link" style={{ fontSize: 12 }} to="/community#distributed">{t("Validation and performance")} ›</Link>
          </div>
        )}

        {list.length > 1 && list.length <= 6 && (
          <div className="snap-chips" role="group" aria-label={t("Saved snapshots")}>
            {list.map((s, k) => (
              <button key={s.snapshot_id} className={`btn small ${k === i ? "" : "secondary"}`} onClick={() => player.seek(k)} aria-pressed={k === i}>
                {roleOf(k)} · z = {fmtZ(zOf(s.a))}
              </button>
            ))}
          </div>
        )}

        {anyMap && (
          <div className="segmented" role="tablist" style={{ alignSelf: "flex-start" }}>
            <button className={view === "3d" ? "active" : ""} onClick={() => setView("3d")}>{t("3D particles")}</button>
            <button className={view === "map" ? "active" : ""} onClick={() => setView("map")}>{t("Density map")}</button>
          </div>
        )}

        {sim && snap && (
          <div className="faint num" style={{ fontSize: 13 }}>
            {fmt(sim.box_mpc_h)} Mpc/h {t("box")} · {sim.particles_per_side}³ {t("particles")}
            {view === "3d" && has3d && shownCount !== null && <> · {fmt(shownCount)} {t("shown")}</>}
            {loading && view === "3d" && <span> · {t("loading…")}</span>}
            <br />{t("Step")} {snap.step}{sim.total_steps ? ` / ${sim.total_steps}` : ""} · a = {snap.a.toFixed(3)}
            {player.error && <><br /><span style={{ color: "var(--danger, #e5484d)" }}>{t("Couldn't load this step.")}</span></>}
          </div>
        )}

        <div>
          <div className="faint" style={{ fontSize: 12, marginBottom: 4 }}>{t("Layers")}</div>
          <div className="layer"><span>{t("Dark matter")}</span><span className="dot on" aria-label={t("shown")} /></div>
          {FUTURE_LAYERS.map((f) => (
            <div key={f.id} className="layer locked">
              <span>{t(f.label)}</span><span style={{ fontSize: 12 }}>{t("Stage")} {f.stage}</span>
            </div>
          ))}
        </div>

        {view === "3d" && (
          <div className="layer" style={{ borderTop: "1px solid var(--line)" }}>
            <span>
              {t("Highlight my contribution")}
              {!user && <div className="faint" style={{ fontSize: 12 }}><Link to="/signin" className="link">{t("Sign in")}</Link> {t("to see the matter you computed")}</div>}
              {user && !distributed && <div className="faint" style={{ fontSize: 12 }}>{local ? t("This run was split across local processes on one computer, not by participants.") : t("This run was computed on one computer, not by participants.")}</div>}
              {highlight && <div className="faint" style={{ fontSize: 12 }}><span style={{ color: "var(--mine)" }}>●</span> {t("Particles your verified work moved")}</div>}
            </span>
            <label className="toggle">
              <input type="checkbox" checked={mine} disabled={!user || !distributed} onChange={(e) => setMine(e.target.checked)} />
              <span />
            </label>
          </div>
        )}
        {view === "3d" && <p className="faint" style={{ fontSize: 12 }}>{t("Drag to rotate · scroll or pinch to zoom · right-drag to pan")}</p>}
      </aside>

      {list.length > 0 && (
        <div className="explore-time">
          <button className="play" onClick={player.play} disabled={playable.length < 2} aria-label={playing ? t("Pause") : t("Play")}>{playing ? "❚❚" : "▶"}</button>
          <input type="range" min={0} max={list.length - 1} step={1} value={i} onChange={(e) => player.seek(Number(e.target.value))} aria-label={t("Time")} />
          <div className="num" style={{ minWidth: 92, textAlign: "right" }}>
            <div style={{ fontWeight: 600 }} data-hud="z" />
            <div className="faint" style={{ fontSize: 11 }}>{t("age")} ≈ <span data-hud="age" /> Gyr</div>
          </div>
        </div>
      )}
    </div>
  );
}
