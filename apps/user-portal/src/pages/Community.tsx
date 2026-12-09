import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { useApi } from "../lib/useApi";
import { fmt, fmtCompact, fmtZ, zOf } from "../lib/format";
import { Stat } from "../components/Stat";
import { ProvenanceBadge } from "../components/Provenance";
import EngineStatusPanel from "../components/EngineStatusPanel";
import DistributedReportPanel from "../components/DistributedReportPanel";
import RemoteValidationPanel from "../components/RemoteValidationPanel";
import { Link, useLocation } from "react-router-dom";
import { useEffect } from "react";

export default function Community() {
  const { t } = useTranslation();
  const stats = useApi(() => api.networkStats(), [], 10_000);
  const s = stats.data;
  const sims = useApi(() => api.simulations(), []);
  const localRuns = sims.data?.filter((x) => x.mode === "local_distributed") ?? [];
  const { hash } = useLocation();
  useEffect(() => {
    if (hash === "#distributed" && localRuns.length) setTimeout(() => document.getElementById("distributed")?.scrollIntoView({ behavior: "smooth" }), 300);
  }, [hash, localRuns.length]);
  return (
    <main className="page stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h1 className="page-title">{t("Community")}</h1>
        <ProvenanceBadge p={stats.provenance} />
      </div>
      <div className="panel grid grid-4">
        <Stat label={t("Participants")} value={s ? fmt(s.participants) : "—"} />
        <Stat label={t("Active computers")} value={s ? fmt(s.active_workers) : "—"} />
        <Stat label={t("Verified work")} value={s ? fmtCompact(s.verified_work) : "—"} sub={s ? `${fmt(s.verified_work_units)} ${t("tasks")}` : ""} />
        <Stat label={t("Current redshift")} value={s?.simulation ? fmtZ(zOf(s.simulation.a)) : "—"} sub={s?.simulation?.name} />
      </div>
      <h2 className="section-title">{t("Science progress")}</h2>
      <EngineStatusPanel />
      {localRuns.length > 0 && (
        <>
          <h2 className="section-title" id="distributed">{t("Splitting one universe")}</h2>
          {localRuns.map((sim) => (
            <div key={sim.simulation_id} className="stack" style={{ gap: 8 }}>
              <DistributedReportPanel sim={sim} />
              <Link className="link" style={{ fontSize: 13 }} to={`/explore?sim=${encodeURIComponent(sim.simulation_id)}`}>{t("See it in 3D, coloured by worker")} ›</Link>
            </div>
          ))}
        </>
      )}
      <RemoteValidationPanel />
      <p className="faint" style={{ marginTop: 16 }}>
        {t("The global network map, regional statistics, shared goals and leaderboard are coming soon. Only aggregated, anonymous data will be shown.")}
      </p>
    </main>
  );
}
