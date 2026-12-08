import { useTranslation } from "react-i18next";
import type { Provenance, StepPhase } from "../api/types";
import { api } from "../api/client";
import { useApi } from "../lib/useApi";
import { fmt, fmtZ, zOf } from "../lib/format";
import { Bar } from "./Stat";
import { ProvenanceBadge, SimulatedWorkerNotice } from "./Provenance";

const PHASE: Record<StepPhase, string> = {
  deposit: "Mapping where matter is",
  field_solve: "Solving the gravity field",
  kick_drift: "Moving matter under gravity",
  validate: "Checking results",
  commit: "Saving the new state",
  idle: "Waiting",
};

/** Live state of the universe that participants compute together, step by step. */
export default function SharedUniverse() {
  const { t } = useTranslation();
  const sims = useApi(() => api.simulations(), []);
  const sim = sims.data?.find((s) => s.mode === "distributed") ?? null;
  const prog = useApi(async () => (sim ? api.progress(sim.simulation_id) : { data: null, provenance: "mock" as Provenance }), [sim?.simulation_id], 3000);
  const p = prog.data;
  if (!sim) return null;
  const expansion = Math.max(0, Math.min(1, Math.log(sim.a / 0.02) / Math.log(sim.target_a / 0.02)));
  return (
    <div className="panel stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div>
          <div className="faint" style={{ fontSize: 13 }}>{t("The shared universe")}</div>
          <b>{sim.name}</b>
        </div>
        <ProvenanceBadge p={prog.provenance ?? sim.provenance} />
      </div>
      <SimulatedWorkerNotice p={prog.provenance ?? sim.provenance} compact />
      {p && (
        <>
          <div className="grid grid-2">
            <div className="stack" style={{ gap: 6 }}>
              <div className="num">{t("Step")} {p.step}{p.total_steps ? ` / ${p.total_steps}` : ""} · z = {fmtZ(zOf(p.a))}</div>
              <Bar value={expansion} />
              <div className="faint" style={{ fontSize: 12 }}>{sim.target_a >= 0.999 ? t("From z = {{z0}} to today", { z0: fmtZ(1 / 0.02 - 1) }) : t("From z = {{z0}} to z = {{z1}}", { z0: fmtZ(1 / 0.02 - 1), z1: fmtZ(zOf(sim.target_a)) })}</div>
            </div>
            <div className="stack" style={{ gap: 6 }}>
              <div>{t("This step")}: {t(PHASE[p.phase])}</div>
              <Bar value={p.chunks_total ? p.chunks_verified / p.chunks_total : 0} accent />
              <div className="faint num" style={{ fontSize: 12 }}>
                {fmt(p.chunks_verified)} / {fmt(p.chunks_total)} {t("parts verified")} · {fmt(p.chunks_leased)} {t("computing")} · {fmt(p.chunks_submitted)} {t("awaiting check")} · {fmt(p.active_workers)} {t("computers online")}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
