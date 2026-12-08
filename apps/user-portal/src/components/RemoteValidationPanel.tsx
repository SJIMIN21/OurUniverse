import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { useApi } from "../lib/useApi";
import { Stat } from "./Stat";

const sci = (v: number | null | undefined) => (v === null || v === undefined ? "—" : v === 0 ? "0" : v.toExponential(1));
const mb = (v: number) => `${(v / 1048576).toFixed(0)} MB`;

/** Phase 2B: the same PM step run by workers over encrypted network connections on one test machine.
 *  Read-only engine output; hidden when the server has no results/phase-2b. */
export default function RemoteValidationPanel() {
  const { t } = useTranslation();
  const { data } = useApi(() => api.remoteValidation(), []);
  if (!data) return null;
  const normal = data.cases.find((c) => c.case === "normal");
  const reassigned = data.cases.reduce((s, c) => s + (c.reassignments ?? 0), 0);
  const worst = Math.max(...data.cases.map((c) => Math.max(c.max_errors.position ?? 0, c.max_errors.momentum ?? 0)));
  return (
    <div className="panel stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div>
          <div className="faint" style={{ fontSize: 13 }}>Phase 2B · {t("Workers over the network (test on one machine)")}</div>
          <p style={{ marginTop: 4 }}>
            {t("Two worker programs computed one universe over encrypted connections. Even when a worker dropped out or stalled, its part was handed to the other one and the result still matched the single-computer engine exactly.")}
          </p>
        </div>
        <span className="badge" style={{ color: data.verdict === "pass" ? "var(--good)" : "var(--bad)" }}>
          {data.verdict === "pass" ? t("All checks pass") : t("A check failed")}
        </span>
      </div>
      <div className="grid grid-4">
        <Stat label={t("Largest difference from one computer")} value={sci(worst)} sub={t("required below 1e-10")} />
        <Stat label={t("Parts handed to another worker")} value={String(reassigned)} sub={t("after a drop, stall or duplicate")} />
        <Stat label={t("Data exchanged (20 steps)")} value={normal ? mb((normal.bytes_sent ?? 0) + (normal.bytes_received ?? 0)) : "—"} />
        <Stat label={t("Test cases")} value={`${data.cases.filter((c) => c.passed).length} / ${data.cases.length}`} sub={t("passed")} />
      </div>
      <p className="faint" style={{ fontSize: 12 }}>
        {t("Not measured yet")}: {data.scope.not_measured.join(", ")}. {t("This was a test, not shared computing: no credits come from it.")}{" "}
        {t("Source")}: {data.source.branch ?? "results"} @ {data.source.commit?.slice(0, 7) ?? "—"}
      </p>
    </div>
  );
}
