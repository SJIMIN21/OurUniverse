import type { ReactNode } from "react";

export function Stat({ label, value, sub, disabled }: { label: ReactNode; value: ReactNode; sub?: ReactNode; disabled?: boolean }) {
  return (
    <div className={`stat${disabled ? " disabled" : ""}`}>
      <div className="label">{label}</div>
      <div className="value">{value}</div>
      {sub && <div className="sub">{sub}</div>}
    </div>
  );
}

export function Bar({ value, accent }: { value: number; accent?: boolean }) {
  return (
    <div className={`bar${accent ? " accent" : ""}`} role="progressbar" aria-valuenow={Math.round(value * 100)} aria-valuemin={0} aria-valuemax={100}>
      <i style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%` }} />
    </div>
  );
}
