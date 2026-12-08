import type { Provenance } from "../api/types";
import { useTranslation } from "react-i18next";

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
