import { useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import type { Worker } from "../api/types";
import { api } from "../api/client";
import { useApi } from "../lib/useApi";
import { useAuth } from "../lib/auth";
import { ago, fmt, fmtZ, KIND_LABEL, OS_LABEL, zOf } from "../lib/format";
import { Bar, Stat } from "../components/Stat";
import { ProvenanceBadge, SimulatedWorkerNotice } from "../components/Provenance";
import SharedUniverse from "../components/SharedUniverse";

export function MeTabs({ active }: { active: "overview" | "history" }) {
  const { t } = useTranslation();
  return (
    <div className="segmented" role="tablist">
      <Link to="/me" className={active === "overview" ? "active" : ""}>{t("Overview")}</Link>
      <Link to="/me/history" className={active === "history" ? "active" : ""}>{t("History")}</Link>
    </div>
  );
}

/** Human status derived only from what the worker itself reported. */
function describe(w: Worker, t: (s: string) => string): { title: string; detail: string; dot: string } {
  if (!w.connected)
    return {
      title: t("Offline"),
      detail: w.desired_state === "computing"
        ? `${t("Will start when")} ${w.name} ${t("comes online. Last seen")} ${ago(w.last_heartbeat)}.`
        : `${t("Open the UNIVERSE app on")} ${w.name}. ${t("Last seen")} ${ago(w.last_heartbeat)}.`,
      dot: "off",
    };
  if (w.desired_state === "computing") {
    if (w.computing) return { title: t("Computing"), detail: t("Thank you. Your computer is helping build the universe."), dot: "on" };
    if (w.activity === "paused_by_rule") return { title: t("Paused"), detail: `${w.activity_reason ?? t("A rule in your settings")}. ${t("It will resume automatically.")}`, dot: "warn" };
    return { title: t("Starting…"), detail: t("Waiting for your computer to pick up a task."), dot: "warn" };
  }
  if (w.computing) return { title: t("Stopping…"), detail: t("Waiting for your computer to confirm."), dot: "warn" };
  return { title: t("Not computing"), detail: t("Your computer is connected and idle."), dot: "off" };
}

export default function Dashboard() {
  const { t } = useTranslation();
  const { user, ready } = useAuth();
  const workers = useApi(() => api.workers(), [user?.user_id], 2000);
  const contrib = useApi(() => api.contribution(), [user?.user_id], 5000);
  const recent = useApi(() => api.workUnits(6), [user?.user_id], 5000);
  const [selected, setSelected] = useState<string | null>(null);
  const [askConsent, setAskConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  if (ready && !user) return <Navigate to="/join" replace />;
  const list = workers.data ?? [];
  const w = list.find((x) => x.worker_id === selected) ?? list.find((x) => x.connected) ?? list[0] ?? null;
  const c = contrib.data;

  const setState = async (state: "computing" | "stopped") => {
    if (!w) return;
    setBusy(true); setErr(null);
    try {
      if (state === "computing" && !w.consent.granted) { setAskConsent(true); return; }
      await api.command(w.worker_id, state === "computing" ? "start" : "stop");
      await workers.reload();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const grant = async () => {
    if (!w) return;
    setBusy(true);
    try { await api.setConsent(w.worker_id, true); await api.command(w.worker_id, "start"); setAskConsent(false); await workers.reload(); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  const st = w ? describe(w, t) : null;
  const wu = w?.current_work;

  return (
    <main className="page stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div>
          <h1 className="page-title">{t("My Contribution")}</h1>
          <p className="muted">{user ? `${t("Hello")}, ${user.display_name}.` : ""}</p>
        </div>
        <div className="row"><ProvenanceBadge p={workers.provenance} /><MeTabs active="overview" /></div>
      </div>

      <SimulatedWorkerNotice p={workers.provenance} />

      {workers.loading && !workers.data ? null : !w ? (
        <div className="panel stack" style={{ alignItems: "flex-start" }}>
          <h2>{t("No computer connected")}</h2>
          <p className="muted">{t("Connect a computer to start contributing. Nothing runs until you allow it.")}</p>
          <Link to="/join" className="btn">{t("Connect your computer")}</Link>
        </div>
      ) : (
        <div className="panel stack">
          <div className="status-hero">
            <div>
              <div className="row" style={{ gap: 10 }}><span className={`dot ${st!.dot}`} /><h2>{st!.title}</h2></div>
              <p className="muted" style={{ marginTop: 4 }}>{st!.detail}</p>
            </div>
            {w.desired_state === "computing" ? (
              <button className="btn large stop" disabled={busy} onClick={() => setState("stopped")}>{t("Stop Computing")}</button>
            ) : (
              <button className="btn large" disabled={busy} onClick={() => setState("computing")}>{t("Start Computing")}</button>
            )}
          </div>

          {askConsent && (
            <div className="panel flat stack">
              <p>{t("Allow UNIVERSE to use")} <b>{w.name}</b> {t("for scientific computing within the limits in Settings?")}</p>
              <div className="row">
                <button className="btn small" onClick={grant} disabled={busy}>{t("Allow and start")}</button>
                <Link to="/settings" className="btn small secondary">{t("Review limits")}</Link>
                <button className="btn small ghost" onClick={() => setAskConsent(false)}>{t("Cancel")}</button>
              </div>
            </div>
          )}
          {err && <p className="error">{err}</p>}

          <div className="grid grid-2" style={{ marginTop: 6 }}>
            <div className="stack" style={{ gap: 8 }}>
              <div className="faint" style={{ fontSize: 13 }}>{t("Connected computer")}</div>
              <div>
                <b>{w.name}</b>
                <div className="faint" style={{ fontSize: 13 }}>
                  {w.hardware ? `${OS_LABEL[w.hardware.os]} · ${w.hardware.cpu_cores} ${t("cores")} · ${w.hardware.memory_gb} GB${w.hardware.gpu ? ` · ${w.hardware.gpu.name}` : ""}` : t("Hardware not reported")}
                </div>
              </div>
              {list.length > 1 && (
                <select className="input" value={w.worker_id} onChange={(e) => setSelected(e.target.value)} aria-label={t("Choose computer")}>
                  {list.map((x) => <option key={x.worker_id} value={x.worker_id}>{x.name} · {x.connected ? t("online") : t("offline")}</option>)}
                </select>
              )}
              {w.usage && (
                <div className="stack" style={{ gap: 8, marginTop: 6 }}>
                  <div className="usage"><span>CPU</span><Bar value={w.usage.cpu_pct / 100} /><span className="num">{w.usage.cpu_pct}%</span></div>
                  <div className="usage"><span>GPU</span>{w.usage.gpu_pct === null ? <span className="faint">{t("Not used")}</span> : <Bar value={w.usage.gpu_pct / 100} />}<span className="num">{w.usage.gpu_pct === null ? "" : `${w.usage.gpu_pct}%`}</span></div>
                  <div className="usage"><span>{t("Memory")}</span><Bar value={w.usage.memory_gb / Math.max(1, w.hardware?.memory_gb ?? 1)} /><span className="num">{w.usage.memory_gb} GB</span></div>
                </div>
              )}
            </div>
            <div className="stack" style={{ gap: 8 }}>
              <div className="faint" style={{ fontSize: 13 }}>{t("Current task")}</div>
              {wu ? (
                <>
                  <b>{t(KIND_LABEL[wu.kind])}</b>
                  <div className="faint" style={{ fontSize: 13 }}>
                    {t("Step")} {wu.step} · z {fmtZ(zOf(wu.a_start))} → {fmtZ(zOf(wu.a_end))}
                    {wu.particle_range && ` · ${t("particles")} ${fmt(wu.particle_range[0])}–${fmt(wu.particle_range[1])}`}
                  </div>
                  <Bar value={wu.progress ?? 0} accent />
                  <div className="faint num" style={{ fontSize: 13 }}>{wu.progress === null ? t("progress not reported") : `${fmt(wu.progress * 100)}%`}</div>
                </>
              ) : (
                <p className="faint">{w.connected ? t("No task right now.") : t("Not available while offline.")}</p>
              )}
            </div>
          </div>
        </div>
      )}

      <SharedUniverse />

      <div className="grid grid-4">
        <div className="panel"><Stat label={t("Verified credits")} value={c ? fmt(c.verified_credits) : "—"} sub={t("Permanent record")} /></div>
        <div className="panel"><Stat label={t("Pending credits")} value={c ? fmt(c.pending_credits) : "—"} sub={t("Awaiting verification, not issued")} /></div>
        <div className="panel"><Stat label={t("Verified tasks")} value={c ? fmt(c.completed_work_units) : "—"} sub={c ? `${fmt(c.lifetime_work)} ${t("work units of effort")}` : ""} /></div>
        <div className="panel"><Stat label={t("Tokens")} value="—" sub={t("Not yet available. Credits are your contribution record.")} disabled /></div>
      </div>

      <h2 className="section-title">{t("Recent tasks")}</h2>
      <div className="panel">
        {recent.data?.length ? (
          <div className="list">
            {recent.data.map((x) => (
              <div className="list-item" key={x.work_id}>
                <div>
                  <div>{t(KIND_LABEL[x.kind])}</div>
                  <div className="faint" style={{ fontSize: 13 }}>{t("Step")} {x.step} · z {fmtZ(zOf(x.a_start))} · {ago(x.completed_at ?? x.started_at)}</div>
                </div>
                <TaskStatus s={x.status} />
              </div>
            ))}
          </div>
        ) : (
          <p className="faint">{t("Your completed tasks will appear here.")}</p>
        )}
      </div>
    </main>
  );
}

function TaskStatus({ s }: { s: string }) {
  const { t } = useTranslation();
  const map: Record<string, [string, string]> = {
    leased: [t("In progress"), "var(--text-2)"],
    submitted: [t("Submitted"), "var(--text-2)"],
    verifying: [t("Verifying"), "var(--warn)"],
    verified: [t("Verified"), "var(--good)"],
    rejected: [t("Not accepted"), "var(--bad)"],
  };
  const [label, color] = map[s] ?? [s, "var(--text-2)"];
  return <span style={{ color, fontSize: 13 }}>{label}</span>;
}
