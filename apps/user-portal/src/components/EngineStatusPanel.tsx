import { useTranslation } from "react-i18next";
import type { EngineCheck } from "../api/types";
import { api } from "../api/client";
import { useApi } from "../lib/useApi";

function CheckRow({ c }: { c: EngineCheck }) {
  const { t } = useTranslation();
  const icon = c.passed === null ? "○" : c.passed ? "✓" : "✕";
  const color = c.passed === null ? "var(--text-3)" : c.passed ? "var(--good)" : "var(--bad)";
  const status = c.passed === null ? t("Not run") : c.passed ? t("Pass") : t("Fail");
  const fmtV = (v: number) => (Math.abs(v) < 1e-3 && v !== 0 ? v.toExponential(2) : Number(v.toPrecision(5)).toString());
  return (
    <div className="list-item" style={{ alignItems: "flex-start" }}>
      <div style={{ display: "flex", gap: 12 }}>
        <span aria-hidden style={{ color, fontWeight: 700, width: 14 }}>{icon}</span>
        <div>
          <div>{t(c.name)}{!c.required && <span className="faint"> · {t("supplementary")}</span>}</div>
          <div className="faint" style={{ fontSize: 13 }}>{t(c.description)} <span className="num">({c.config})</span></div>
        </div>
      </div>
      <div style={{ textAlign: "right", whiteSpace: "nowrap", fontSize: 13 }}>
        <div style={{ color }}>{status}</div>
        {(c.measured !== null || c.tolerance !== null) && (
          <div className="faint num">
            {c.measured !== null ? `${fmtV(c.measured)}${c.unit}` : ""}
            {c.tolerance !== null ? ` · ${t("required")} ${c.tolerance}` : ` · ${t("no limit set yet")}`}
          </div>
        )}
      </div>
    </div>
  );
}

/** Read-only view of the engine team's published status and verification results. */
export default function EngineStatusPanel({ compact }: { compact?: boolean }) {
  const { t } = useTranslation();
  const { data, error } = useApi(() => api.engineStatus(), []);
  if (error) return <p className="faint">{t("Engine status is not available yet.")}</p>;
  if (!data) return null;
  const b = data.current_build;
  const required = b?.validation.filter((c) => c.required) ?? [];
  const failed = required.filter((c) => c.passed === false).length;
  const notRun = required.filter((c) => c.passed === null).length;

  return (
    <div className="panel stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div>
          <div className="faint" style={{ fontSize: 13 }}>{data.phase} · {t(data.phase_title)}</div>
          <p style={{ marginTop: 4 }}>{t(data.summary)}</p>
        </div>
      </div>
      {b && (
        <div className="row">
          <span className={`badge ${b.scientific_status === "accepted" ? "good" : "warn"}`}>
            {b.scientific_status === "accepted" ? t("Scientifically accepted") : t("Not yet scientifically accepted")}
          </span>
          <span className="badge">{b.ic_spectrum === "lcdm_calibrated" ? t("Calibrated ΛCDM initial conditions") : t("Illustrative initial spectrum")}</span>
          <span className={`badge ${failed ? "bad" : notRun ? "warn" : "good"}`}>
            {failed ? `${failed} ${t("required check failing")}` : notRun ? `${notRun} ${t("checks not run")}` : t("All required checks pass")}
          </span>
        </div>
      )}
      {!compact && (
        <div style={{ display: "flex", gap: 6, overflowX: "auto", paddingBottom: 4 }} aria-label={t("Roadmap")}>
          {data.milestones.map((m) => (
            <div key={m.stage} title={t(m.title)} style={{ flex: "1 0 72px", minWidth: 72 }}>
              <div style={{ height: 3, borderRadius: 2, background: m.state === "done" ? "var(--text)" : m.state === "in_progress" ? "var(--accent)" : "rgba(255,255,255,.12)" }} />
              <div className="num" style={{ fontSize: 11, marginTop: 6, color: m.state === "planned" ? "var(--text-3)" : "var(--text)" }}>{t("Stage")} {m.stage}</div>
              <div style={{ fontSize: 11, color: "var(--text-3)", lineHeight: 1.3 }}>{t(m.title)}</div>
            </div>
          ))}
        </div>
      )}
      {!compact && data.research && data.research.length > 0 && (
        <details>
          <summary>{t("Research in progress")} · {t("Phase")} {data.research[0].phase}–{data.research[data.research.length - 1].phase} ›</summary>
          <p className="faint" style={{ fontSize: 12, margin: "8px 0 0" }}>{t("Results from the engine team's research branches. They are not part of the accepted engine that runs simulations.")}</p>
          <div className="list" style={{ marginTop: 8 }}>
            {data.research.map((r) => (
              <div key={r.phase} className="list-item" style={{ alignItems: "flex-start" }}>
                <div>
                  <div><span className="num faint">{r.phase}</span> · {t(r.title)}</div>
                  <div className="faint" style={{ fontSize: 13 }}>{t(r.finding)}</div>
                  <div className="faint num" style={{ fontSize: 11, marginTop: 2 }}>{r.source}</div>
                </div>
                <span className="badge warn" style={{ whiteSpace: "normal", maxWidth: 220, textAlign: "left" }}>{t(r.decision)}</span>
              </div>
            ))}
          </div>
        </details>
      )}
      {b && (
        <details>
          <summary>{t("Verification checks")} ({b.validation.length}) ›</summary>
          <div className="list" style={{ marginTop: 8 }}>
            {b.validation.map((c) => <CheckRow key={c.test} c={c} />)}
          </div>
          {b.notes.length > 0 && (
            <ul className="faint" style={{ fontSize: 12, margin: "8px 0 0", paddingLeft: 18 }}>
              {b.notes.map((n) => <li key={n}>{n}</li>)}
            </ul>
          )}
          <p className="faint" style={{ fontSize: 12, marginTop: 8 }}>
            {t("Build")} {b.build_id} · {t("Source")}: {b.source} · {t("Units")}: {data.units.length}, {data.units.time}
          </p>
        </details>
      )}
    </div>
  );
}
