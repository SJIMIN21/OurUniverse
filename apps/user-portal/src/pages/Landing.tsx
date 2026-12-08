import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import type { Provenance } from "../api/types";
import { api } from "../api/client";
import { useApi } from "../lib/useApi";
import { useAuth } from "../lib/auth";
import { fmt, fmtCompact, fmtZ, zOf } from "../lib/format";
import UniverseView, { deviceLods } from "../components/UniverseView";
import { ProvenanceBadge } from "../components/Provenance";
import { Stat } from "../components/Stat";
import EngineStatusPanel from "../components/EngineStatusPanel";

export default function Landing() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const stats = useApi(() => api.networkStats(), [], 10_000);
  const sims = useApi(() => api.simulations(), []);
  // Prefer real engine output (reference runs are listed first); fall back to the example view.
  const simId = sims.data?.[0]?.simulation_id ?? null;
  const snaps = useApi(async () => (simId ? api.snapshots(simId) : { data: [], provenance: "mock" as Provenance }), [simId]);
  const withParticles = (snaps.data ?? []).filter((x) => x.lods.length > 0);
  const snap = withParticles.length ? withParticles[withParticles.length - 1] : null;
  const [vizProv, setVizProv] = useState<Provenance | null>(null);
  const lods = useMemo(() => deviceLods(1), []);
  const s = stats.data;

  return (
    <>
      <section className="hero">
        <UniverseView snapshotId={snap?.snapshot_id ?? null} lods={lods} autoRotate onProvenance={setVizProv} />
        <div className="hero-shade" />
        <div className="hero-badge">
          <VizBadge prov={vizProv} validation={snap?.validation} />
        </div>
        <div className="hero-content">
          <h1>{t("Build a Universe Together.")}</h1>
          <p className="tag">{t("Your computer. Our universe.")}</p>
          <p className="lede">{t("Donate your computing power to help simulate the evolution of the universe.")}</p>
          <Link to={user ? "/me" : "/join"} className="btn large">
            {user ? t("Go to my contribution") : t("Start Contributing")}
          </Link>
        </div>
        <div className="hero-stats">
          <Stat label={t("Simulation redshift")} value={s?.simulation ? `z = ${fmtZ(zOf(s.simulation.a))}` : "—"} />
          <Stat label={t("Progress")} value={s?.simulation ? `${fmt(progress(s.simulation.a, s.simulation.target_a) * 100)}%` : "—"} />
          <Stat label={t("Participants")} value={s ? fmt(s.participants) : "—"} />
          <Stat label={t("Active computers")} value={s ? fmt(s.active_workers) : "—"} />
          <Stat label={t("Verified work")} value={s ? `${fmtCompact(s.verified_work)}` : "—"} />
          {stats.provenance && stats.provenance !== "live" && (
            <div style={{ flexBasis: "100%", textAlign: "center" }}><ProvenanceBadge p={stats.provenance} /></div>
          )}
        </div>
      </section>

      <main className="page" style={{ paddingTop: 40 }}>
        <div className="row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
          <h2 className="section-title" style={{ margin: 0 }}>{t("How it works")}</h2>
          <ProvenanceBadge p={stats.provenance} />
        </div>
        <div className="how">
          <div className="panel">
            <div className="n">1</div>
            <h3>{t("Connect your computer")}</h3>
            <p className="muted">{t("Install the small UNIVERSE app and link it to your account. Nothing runs until you say so.")}</p>
          </div>
          <div className="panel">
            <div className="n">2</div>
            <h3>{t("Start computing")}</h3>
            <p className="muted">{t("Your computer calculates how gravity shapes one region of a shared universe, only within the limits you set.")}</p>
          </div>
          <div className="panel">
            <div className="n">3</div>
            <h3>{t("Explore your contribution")}</h3>
            <p className="muted">{t("Every result is independently checked. See exactly which part of the universe you helped build.")}</p>
          </div>
        </div>

        <h2 className="section-title">{t("Where the science is today")}</h2>
        <EngineStatusPanel />
      </main>
    </>
  );
}

/** Fraction of cosmic expansion completed, in log scale factor from a = 0.02 (z = 49). */
const progress = (a: number, target: number) => Math.max(0, Math.min(1, Math.log(a / 0.02) / Math.log(target / 0.02)));

export function VizBadge({ prov, validation }: { prov: Provenance | null; validation?: string }) {
  const { t } = useTranslation();
  if (prov === "live" && validation !== "passed")
    return (
      <span className="badge" style={{ color: "#9fd3ff", borderColor: "rgba(138,180,255,.35)" }} title={t("Real output of the UNIVERSE engine, computed on one computer. Not yet accepted through distributed verification.")}>
        {t("Real engine output · not yet verified")}
      </span>
    );
  return <ProvenanceBadge p={prov} />;
}
