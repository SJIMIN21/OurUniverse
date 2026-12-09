import type { Provenance } from "../api/types";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

/** Labels data that is not live, verified backend data. Renders nothing for "live". */
export function ProvenanceBadge({ p, style }: { p: Provenance | null | undefined; style?: React.CSSProperties }) {
  const { t } = useTranslation();
  if (!p || p === "live") return null;
  if (p === "example")
    return (
      <span className="badge example" style={style} title={t("This is an illustrative visualization. It is not output of a UNIVERSE simulation.")}>
        {t("Illustrative example · not simulation output")}
      </span>
    );
  return (
    <span className="badge mock" style={style} title={t("Served by the development mock server. Accounts, computers and credits here are not real.")}>
      {t("Development data")}
    </span>
  );
}

/**
 * Shown wherever worker state appears while the remote Worker API is not live:
 * the computer, its status, task progress and credits come from the fixture server
 * and the mock worker, which computes no physics.
 */
export function SimulatedWorkerNotice({ p, compact }: { p: Provenance | null | undefined; compact?: boolean }) {
  const { t } = useTranslation();
  if (p === "live") return null;
  return (
    <div className="notice-sim" role="note">
      <b>{t("Simulated connection")}</b>{" "}
      {compact
        ? t("Remote computers cannot connect yet. This status is development data.")
        : t("Remote computers cannot connect to UNIVERSE yet; that interface is still being built. The computer, its status, tasks and credits shown here come from a development server and a test worker that computes no physics.")}
      {!compact && <> <Link className="link" to="/explore">{t("See real engine output")} ›</Link></>}
    </div>
  );
}
