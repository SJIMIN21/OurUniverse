import { Link, Navigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { useApi } from "../lib/useApi";
import { useAuth } from "../lib/auth";
import { fmt, KIND_LABEL } from "../lib/format";
import { Bar, Stat } from "../components/Stat";
import { ProvenanceBadge } from "../components/Provenance";
import TimelineChart from "../components/TimelineChart";
import { MeTabs } from "./Dashboard";

export default function Contribution() {
  const { t } = useTranslation();
  const { user, ready } = useAuth();
  const contrib = useApi(() => api.contribution(), [user?.user_id]);
  const ledger = useApi(() => api.ledger(15), [user?.user_id]);
  const history = useApi(() => api.workUnits(15), [user?.user_id]);
  if (ready && !user) return <Navigate to="/join" replace />;
  const c = contrib.data;
  const totalKind = Math.max(1, ...(c?.by_kind.map((k) => k.credits) ?? [1]));

  return (
    <main className="page stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h1 className="page-title">{t("My Contribution")}</h1>
        <div className="row"><ProvenanceBadge p={contrib.provenance} /><MeTabs active="history" /></div>
      </div>

      <div className="panel">
        <div className="grid grid-4">
          <Stat label={t("Lifetime verified credits")} value={c ? fmt(c.verified_credits) : "—"} />
          <Stat label={t("Verified tasks")} value={c ? fmt(c.completed_work_units) : "—"} />
          <Stat label={t("Lifetime work")} value={c ? fmt(c.lifetime_work) : "—"} sub={t("normalized work units")} />
          <Stat label={t("Simulations")} value={c ? fmt(c.by_simulation.length) : "—"} />
        </div>
      </div>

      <h2 className="section-title">{t("Last 60 days")}</h2>
      <div className="panel">
        {c && c.timeline.some((d) => d.credits > 0)
          ? <TimelineChart data={c.timeline} unit={t("credits")} />
          : <p className="faint">{t("Verified credits will appear here day by day.")}</p>}
      </div>

      <div className="grid grid-2">
        <div>
          <h2 className="section-title">{t("What your computer calculated")}</h2>
          <div className="panel">
            {c?.by_kind.length ? (
              <div className="stack">
                {c.by_kind.map((k) => (
                  <div className="hbar" key={k.kind}>
                    <span>{t(KIND_LABEL[k.kind])}</span>
                    <span className="num muted">{fmt(k.credits)} · {fmt(k.work_units)} {t("tasks")}</span>
                    <Bar value={k.credits / totalKind} />
                  </div>
                ))}
                <p className="faint" style={{ fontSize: 12 }}>{t("Gas, stars and other physics will appear when the engine adds them (stage 7).")}</p>
              </div>
            ) : <p className="faint">{t("Nothing verified yet.")}</p>}
          </div>
        </div>
        <div>
          <h2 className="section-title">{t("By simulation")}</h2>
          <div className="panel">
            {c?.by_simulation.length ? (
              <div className="list">
                {c.by_simulation.map((s) => (
                  <div className="list-item" key={s.simulation_id}>
                    <span>{s.name}</span>
                    <span className="num muted">{fmt(s.credits)} {t("credits")} · {fmt(s.work_units)} {t("tasks")}</span>
                  </div>
                ))}
              </div>
            ) : <p className="faint">{t("Nothing verified yet.")}</p>}
            <Link to="/explore?mine=1" className="link" style={{ display: "inline-block", marginTop: 12 }}>{t("See the matter you helped move")} ›</Link>
          </div>
        </div>
      </div>

      <h2 className="section-title">{t("Work history")}</h2>
      <div className="panel" style={{ overflowX: "auto" }}>
        {history.data?.length ? (
          <table className="table">
            <thead><tr><th>{t("Task")}</th><th>{t("Step")}</th><th>{t("Particles")}</th><th>{t("Input")}</th><th>{t("Result")}</th><th>{t("Status")}</th></tr></thead>
            <tbody>
              {history.data.map((w) => (
                <tr key={w.work_id}>
                  <td>{t(KIND_LABEL[w.kind])}<div className="faint num" style={{ fontSize: 11 }}>{w.work_id}</div></td>
                  <td className="num">{w.step}<div className="faint" style={{ fontSize: 11 }}>a {w.a_start.toFixed(3)}→{w.a_end.toFixed(3)}</div></td>
                  <td className="num">{w.particle_range ? `${fmt(w.particle_range[0])}–${fmt(w.particle_range[1] - 1)}` : "—"}</td>
                  <td className="num faint" title={w.input_hash ?? ""}>{w.input_hash ? w.input_hash.slice(0, 10) : "—"}</td>
                  <td className="num faint" title={w.output_hash ?? ""}>{w.output_hash ? w.output_hash.slice(0, 10) : "—"}</td>
                  <td>{w.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <p className="faint">{t("Your tasks will appear here once your computer has computed.")}</p>}
      </div>

      <h2 className="section-title">{t("Achievements")}</h2>
      <div className="panel">
        {c?.achievements.length ? (
          <div className="list">
            {c.achievements.map((a) => (
              <div className="list-item" key={a.id}>
                <div><div>{t(a.title)}</div><div className="faint" style={{ fontSize: 13 }}>{t(a.description)}</div></div>
                <span className="faint num" style={{ fontSize: 13 }}>{a.earned_at.slice(0, 10)}</span>
              </div>
            ))}
          </div>
        ) : <p className="faint">{t("Your first verified task earns your first achievement.")}</p>}
      </div>

      <h2 className="section-title">{t("Research acknowledgements")}</h2>
      <div className="panel">
        {c?.acknowledgements.length ? (
          <div className="list">{c.acknowledgements.map((a) => <div className="list-item" key={a.title}>{a.url ? <a className="link" href={a.url}>{a.title}</a> : a.title}</div>)}</div>
        ) : <p className="faint">{t("No publications or datasets yet. When results built with your computing are published, they will be listed here with your acknowledgement.")}</p>}
      </div>

      <h2 className="section-title">{t("Credit record")}</h2>
      <div className="panel stack">
        <p className="muted" style={{ fontSize: 14 }}>
          {t("Credits are issued only for results that passed independent verification, and are never removed. Tokens are not issued yet; if they are introduced, transferring tokens will not change this record.")}
        </p>
        {ledger.data?.length ? (
          <div className="list">
            {ledger.data.map((e) => (
              <div className="list-item" key={e.entry_id}>
                <div>
                  <div>{e.kind === "compute" ? t("Verified computation") : e.kind === "verification" ? t("Verification of another result") : t("Correction")}</div>
                  <div className="faint num" style={{ fontSize: 12 }}>{e.created_at.slice(0, 16).replace("T", " ")} · {e.work_id ?? t("correction")}</div>
                </div>
                <span className="num">+{fmt(e.amount)}</span>
              </div>
            ))}
          </div>
        ) : null}
      </div>
    </main>
  );
}
