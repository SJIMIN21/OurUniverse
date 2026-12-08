import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import type { Provenance } from "../api/types";
import { FUTURE_LAYERS } from "../api/types";
import { api } from "../api/client";
import { useApi } from "../lib/useApi";
import { useAuth } from "../lib/auth";
import { fmt, fmtZ, zOf } from "../lib/format";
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
  const sim = sims.data?.find((s) => s.simulation_id === simId) ?? sims.data?.[0] ?? null;
  const snaps = useApi(async () => (sim ? api.snapshots(sim.simulation_id) : { data: [], provenance: "mock" as Provenance }), [sim?.simulation_id]);
  const list = snaps.data ?? [];
  const [idx, setIdx] = useState<number | null>(null);
  const i = idx === null ? list.length - 1 : Math.max(0, Math.min(idx, list.length - 1));
  const snap = list[i] ?? null;
  const [view, setView] = useState<View>("3d");
  const [playing, setPlaying] = useState(false);
  const [mine, setMine] = useState(params.get("mine") === "1");
  const [prov, setProv] = useState<Provenance | null>(null);
  const [loading, setLoading] = useState(false);
  const [colorMode, setColorMode] = useState<ColorMode>("density");
  const [spin, setSpin] = useState(false);
  const [resetKey, setResetKey] = useState(0);
  const lods = useMemo(() => deviceLods(2), []);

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

  const has3d = (snap?.lods.length ?? 0) > 0;
  const hasMap = Boolean(snap?.density_image);
  const anyMap = list.some((s) => s.density_image);
  useEffect(() => {
    setIdx(null); setPlaying(false); setView("3d");
    setColorMode(sim?.partition ? "group" : "density");
  }, [sim?.simulation_id]); // eslint-disable-line react-hooks/exhaustive-deps
  const roleOf = (k: number) => (list.length > 1 && k === 0 ? t("Initial") : k === list.length - 1 ? (sim?.status === "completed" ? t("Final") : t("Latest")) : `${t("Step")} ${list[k].step}`);

  // Playback walks the steps that have data for the current view.
  const playable = useMemo(() => list.map((s, k) => ({ s, k })).filter(({ s }) => (view === "3d" ? s.lods.length > 0 : Boolean(s.density_image))).map(({ k }) => k), [list, view]);
  useEffect(() => {
    if (!playing) return;
    const h = setInterval(() => {
      setIdx((cur) => {
        const c = cur ?? list.length - 1;
        const next = playable.find((k) => k > c);
        if (next === undefined) { setPlaying(false); return c; }
        return next;
      });
    }, view === "map" ? 450 : 1400);
    return () => clearInterval(h);
  }, [playing, playable, list.length, view]);
  const play = () => {
    if (!playing && playable.length && i >= playable[playable.length - 1]) setIdx(playable[0]);
    setPlaying(!playing);
  };

  // Show the 3D cloud of the nearest step that has particles, so the canvas keeps its last image.
  const snap3d = has3d ? snap : null;

  return (
    <div className="explore">
      {view === "3d" && (
        <UniverseView snapshotId={snap3d?.snapshot_id ?? null} lods={lods} interactive autoRotate={spin} highlight={highlight}
          colorMode={colorMode} groups={groups} resetKey={resetKey} onProvenance={setProv} onLoading={setLoading} />
      )}
      {snap && (
        <div className="explore-hud num" aria-live="polite">
          <div className="hud-z">z = {fmtZ(zOf(snap.a))}</div>
          <div>{list.length > 1 && list.length <= 6 && <>{roleOf(i)} · </>}a = {snap.a.toFixed(4)} · {t("step")} {snap.step}{sim?.total_steps ? `/${sim.total_steps}` : ""}</div>
          <div>{t("cosmic age")} ≈ {ageGyr(zOf(snap.a))} Gyr</div>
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
          {hasMap ? (
            <img src={snap!.density_image!} alt={`${t("Projected dark matter density")} z = ${fmtZ(zOf(snap!.a))}`} />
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
              <button key={s.snapshot_id} className={`btn small ${k === i ? "" : "secondary"}`} onClick={() => { setPlaying(false); setIdx(k); }} aria-pressed={k === i}>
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
            {view === "3d" && has3d && <> · {fmt(snap.lods[Math.min(lods[lods.length - 1], snap.lods.length - 1)].particle_count)} {t("shown")}</>}
            {loading && view === "3d" && <span> · {t("loading…")}</span>}
            <br />{t("Step")} {snap.step}{sim.total_steps ? ` / ${sim.total_steps}` : ""} · a = {snap.a.toFixed(3)}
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
          <button className="play" onClick={play} disabled={playable.length < 2} aria-label={playing ? t("Pause") : t("Play")}>{playing ? "❚❚" : "▶"}</button>
          <input type="range" min={0} max={list.length - 1} step={1} value={i} onChange={(e) => { setPlaying(false); setIdx(Number(e.target.value)); }} aria-label={t("Time")} />
          <div className="num" style={{ minWidth: 92, textAlign: "right" }}>
            <div style={{ fontWeight: 600 }}>z = {snap ? fmtZ(zOf(snap.a)) : "—"}</div>
            <div className="faint" style={{ fontSize: 11 }}>{snap ? `${t("age")} ≈ ${ageGyr(zOf(snap.a))} Gyr` : ""}</div>
          </div>
        </div>
      )}
    </div>
  );
}

/** Cosmic age at redshift z for flat ΛCDM with the engine's parameters (Ωm = 0.315, h = 0.674). */
function ageGyr(z: number) {
  const om = 0.315, ol = 1 - om, h0 = 67.4;
  const a = 1 / (1 + z);
  const age = (2 / (3 * Math.sqrt(ol))) * Math.asinh(Math.sqrt(ol / om) * a ** 1.5) * (977.8 / h0);
  return age < 1 ? age.toFixed(2) : age.toFixed(1);
}
