import type { WorkKind, WorkerHardware } from "../api/types";

export const fmt = (n: number, d = 0) => n.toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d });
export const fmtCompact = (n: number) => n.toLocaleString("en-US", { notation: "compact", maximumFractionDigits: 1 });
export const fmtZ = (z: number) => (z >= 10 ? z.toFixed(0) : z.toFixed(2));

/** Plain-language names for work unit kinds (no jargon on the user side). */
export const KIND_LABEL: Record<WorkKind, string> = {
  mass_assignment: "Mapping where matter is",
  kick_drift: "Moving matter under gravity",
  validation: "Independent verification",
  field_solve: "Solving the gravity field",
};

export const zOf = (a: number) => 1 / a - 1;

/** Cosmic age at redshift z for flat ΛCDM with the engine's parameters (Ωm = 0.315, h = 0.674). */
export function ageGyr(z: number) {
  const om = 0.315, ol = 1 - om, h0 = 67.4;
  const a = 1 / (1 + z);
  const age = (2 / (3 * Math.sqrt(ol))) * Math.asinh(Math.sqrt(ol / om) * a ** 1.5) * (977.8 / h0);
  return age < 1 ? age.toFixed(2) : age.toFixed(1);
}

export const OS_LABEL: Record<WorkerHardware["os"], string> = { windows: "Windows", macos: "macOS", linux: "Linux", other: "Other" };

export function ago(iso: string | null) {
  if (!iso) return "never";
  const s = Math.max(0, (Date.now() - Date.parse(iso)) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}

export function detectOs(): WorkerHardware["os"] | "ios" | "android" {
  const ua = navigator.userAgent;
  if (/iPhone|iPad|iPod/.test(ua)) return "ios";
  if (/Android/.test(ua)) return "android";
  if (/Mac/.test(ua)) return "macos";
  if (/Win/.test(ua)) return "windows";
  if (/Linux/.test(ua)) return "linux";
  return "other";
}
