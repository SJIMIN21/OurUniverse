import { useTranslation } from "react-i18next";
import type { DistributedReport, Simulation } from "../api/types";
import { api } from "../api/client";
import { useApi } from "../lib/useApi";
import { fmt } from "../lib/format";
import { Stat } from "./Stat";
import { GROUP_COLORS } from "./UniverseView";

const sci = (v: number) => (v === 0 ? "0" : Math.abs(v) < 1e-3 ? v.toExponential(2) : Number(v.toPrecision(4)).toString());
const sec = (v: number | null) => (v === null ? "—" : `${v.toFixed(v < 10 ? 2 : 1)} s`);
const mib = (v: number | null) => (v === null ? "—" : `${v.toFixed(0)} MiB`);
const gb = (v: number | null) => (v === null ? "—" : v >= 1e9 ? `${(v / 1e9).toFixed(2)} GB` : `${(v / 1e6).toFixed(0)} MB`);

/** Legend of which particles each worker computed. Shared with Explore. */
export function PartitionLegend({ sim, compact }: { sim: Simulation; compact?: boolean }) {
  const { t } = useTranslation();
  const p = sim.partition;
  if (!p) return null;
  const n = sim.particles_per_side ** 3;
  return (
    <div className="stack" style={{ gap: 6 }}>
      {p.workers.map((w, k) => (
        <div key={w.worker} className="row" style={{ gap: 8, fontSize: compact ? 12 : 13, flexWrap: "nowrap" }}>
          <span aria-hidden style={{ width: 10, height: 10, borderRadius: 3, background: GROUP_COLORS[k % GROUP_COLORS.length], flex: "none" }} />
          <span style={{ whiteSpace: "nowrap" }}>{t(w.worker)}</span>
          <span className="faint num">
            {t("IDs")} {fmt(w.id_start)}–{fmt(w.id_end - 1)} · {Math.round(((w.id_end - w.id_start) / n) * 100)}%
          </span>
        </div>
      ))}
      {!compact && <div className="faint" style={{ fontSize: 11 }}>
        {t("Split")}: {p.source}
        {p.declared_by === "portal" && <> · {t("reconstructed by the portal from engine code; the results do not record it yet")}</>}
      </div>}
    </div>
  );
}

function Checks({ r }: { r: DistributedReport }) {
  const { t } = useTranslation();
  return (
    <div className="list">
      {r.checks.map((c) => {
        const color = c.passed === null ? "var(--text-3)" : c.passed ? "var(--good)" : "var(--bad)";
        return (
          <div key={c.name} className="list-item" style={{ alignItems: "flex-start" }}>
            <div style={{ display: "flex", gap: 12 }}>
              <span aria-hidden style={{ color, fontWeight: 700, width: 14 }}>{c.passed === null ? "○" : c.passed ? "✓" : "✕"}</span>
              <div>
                <div>{t(c.name)}</div>
                <div className="faint" style={{ fontSize: 13 }}>{t(c.description)}</div>
              </div>
            </div>
            <div style={{ textAlign: "right", whiteSpace: "nowrap", fontSize: 13 }}>
              <div style={{ color }}>{c.passed === null ? t("Reported") : c.passed ? t("Pass") : t("Fail")}</div>
              <div className="faint num">
                {typeof c.measured === "number" ? sci(c.measured) : c.measured} {t(c.unit)}
                {c.tolerance !== null && ` · ${t("required")} ${c.tolerance}`}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

/** Read-only view of a split-vs-serial engine validation (e.g. results/phase-2a). */
export default function DistributedReportPanel({ sim }: { sim: Simulation }) {
  const { t } = useTranslation();
  const { data: r, error } = useApi(() => api.distributedReport(sim.simulation_id), [sim.simulation_id]);
  if (error) return <p className="faint">{t("No validation report for this run.")}</p>;
  if (!r) return null;
  const perf = r.performance;
  return (
    <div className="panel stack">
      <div>
        <div className="faint" style={{ fontSize: 13 }}>{t("Stage")} {r.phase} · {t("One universe, split across local workers")}</div>
        <p style={{ marginTop: 4 }}>
          {t("The engine computed one box with a coordinator and {{n}} worker processes, and compared every step with the same run in a single process.", { n: r.workers })}
        </p>
      </div>
      <div className="row">
        {r.verdict && (
          <span className="badge" style={{ color: r.verdict === "pass" ? "var(--good)" : "var(--bad)" }}>
            {r.verdict === "pass" ? t("Engine report: pass") : t("Engine report: fail")}
          </span>
        )}
        <span className="badge">{t("Local processes on one machine · no remote computers")}</span>
        <span className="badge num">{r.config}</span>
      </div>

      <div>
        <div className="faint" style={{ fontSize: 12, marginBottom: 6 }}>{t("Who computed which particles")}</div>
        <PartitionLegend sim={sim} />
      </div>

      <details open>
        <summary>{t("Split vs single-process checks")} ({r.checks.length}) ›</summary>
        <div style={{ marginTop: 8 }}><Checks r={r} /></div>
      </details>

      <details>
        <summary>{t("Test runs")} ({r.runs.length}) ›</summary>
        <div className="table-wrap" style={{ marginTop: 8 }}>
          <table className="table">
            <thead>
              <tr>
                <th>{t("Run")}</th><th className="num">{t("Tasks accepted")}</th><th className="num">{t("Retries")}</th>
                <th className="num">{t("Duplicates rejected")}</th><th className="num">{t("Max position error")}</th><th className="num">{t("Time incl. checkpoint")}</th>
              </tr>
            </thead>
            <tbody>
              {r.runs.map((x) => (
                <tr key={x.name} title={t(x.description)}>
                  <td>{t(x.name)}<div className="faint" style={{ fontSize: 12 }}>{t(x.description)}</div></td>
                  <td className="num">{fmt(x.accepted)}</td><td className="num">{x.retries}</td><td className="num">{x.duplicate_rejections}</td>
                  <td className="num">{sci(x.max_errors.position)}</td><td className="num">{sec(x.seconds_including_checkpoint)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>

      {perf && (
        <details>
          <summary>{t("Performance (single standalone run)")} ›</summary>
          <div className="grid grid-4" style={{ marginTop: 12 }}>
            <Stat label={t("Wall time")} value={sec(perf.wall_seconds)} sub={`${t("single process")}: ${sec(perf.serial_compute_seconds)}`} />
            <Stat label={t("Sum + FFT on coordinator")} value={sec(perf.reduce_fft_seconds)} />
            <Stat label={t("Send, compute, collect")} value={sec(perf.dispatch_seconds)} />
            <Stat label={t("Data moved")} value={gb(perf.bytes_sent)} sub={`${t("received")} ${gb(perf.bytes_received)}`} />
            <Stat label={t("Coordinator memory peak")} value={mib(perf.coordinator_peak_mib)} />
            <Stat label={t("Worker memory peak")} value={mib(perf.worker_peak_mib)} sub={t("per process")} />
          </div>
          <ul className="faint" style={{ fontSize: 12, margin: "12px 0 0", paddingLeft: 18 }}>
            {perf.caveats.map((c) => <li key={c}>{t(c)}</li>)}
          </ul>
        </details>
      )}
      <p className="faint" style={{ fontSize: 12 }}>{t("Source")}: {r.source}</p>
    </div>
  );
}
