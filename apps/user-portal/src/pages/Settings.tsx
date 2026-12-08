import { useEffect, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import type { ComputeSettings, SettingsPreset } from "../api/types";
import { PRESETS } from "../api/types";
import { api } from "../api/client";
import { useApi } from "../lib/useApi";
import { useAuth } from "../lib/auth";
import { ProvenanceBadge } from "../components/Provenance";

const PRESET_INFO: { id: SettingsPreset; title: string; desc: string }[] = [
  { id: "light", title: "Light", desc: "A quarter of the processor, only when idle" },
  { id: "balanced", title: "Balanced", desc: "Half of the processor, only when idle" },
  { id: "maximum", title: "Maximum", desc: "Most of the processor and graphics, any time" },
  { id: "custom", title: "Custom", desc: "Set every limit yourself" },
];
const DAYS = ["S", "M", "T", "W", "T", "F", "S"];

export default function Settings() {
  const { t } = useTranslation();
  const { user, ready } = useAuth();
  const workers = useApi(() => api.workers(), [user?.user_id], 4000);
  const [wid, setWid] = useState<string | null>(null);
  const w = workers.data?.find((x) => x.worker_id === wid) ?? workers.data?.[0] ?? null;
  const state = useApi(async () => (w ? api.settings(w.worker_id) : Promise.reject(new Error("none"))), [w?.worker_id], 2500);
  const [draft, setDraft] = useState<ComputeSettings | null>(null);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [confirmRemove, setConfirmRemove] = useState(false);

  useEffect(() => { setDraft(null); }, [w?.worker_id]);
  if (ready && !user) return <Navigate to="/join" replace />;

  const saved = state.data?.settings ?? null;
  const s = draft ?? saved;
  const dirty = draft !== null && JSON.stringify(draft) !== JSON.stringify(saved);
  const edit = (patch: Partial<ComputeSettings>) => s && setDraft({ ...s, ...patch, preset: "custom" });
  const pickPreset = (p: SettingsPreset) => s && setDraft(p === "custom" ? { ...s, preset: "custom" } : { ...PRESETS[p], schedule: s.schedule });

  const save = async () => {
    if (!w || !draft) return;
    setSaving(true); setErr(null);
    try { state.setData((await api.saveSettings(w.worker_id, draft)).data); setDraft(null); }
    catch (e) { setErr((e as Error).message); } finally { setSaving(false); }
  };

  const applied = state.data && state.data.applied_version === state.data.version;
  const status = !state.data ? null
    : !state.data.connected ? { dot: "off", text: `${w?.name} ${t("is offline. Saved settings will apply when it reconnects.")}` }
    : applied ? { dot: "on", text: `${t("Applied on")} ${w?.name}` }
    : { dot: "warn", text: `${t("Waiting for")} ${w?.name} ${t("to apply…")}` };

  return (
    <main className="page stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h1 className="page-title">{t("Computing Settings")}</h1>
        <ProvenanceBadge p={workers.provenance} />
      </div>

      {workers.data && !w && (
        <div className="panel stack" style={{ alignItems: "flex-start" }}>
          <p>{t("Connect a computer first. Settings are sent to each computer and confirmed by it.")}</p>
          <Link to="/join" className="btn">{t("Connect your computer")}</Link>
        </div>
      )}

      {w && s && (
        <>
          <div className="row" style={{ justifyContent: "space-between" }}>
            {workers.data!.length > 1 ? (
              <select className="input" value={w.worker_id} onChange={(e) => setWid(e.target.value)} aria-label={t("Computer")}>
                {workers.data!.map((x) => <option key={x.worker_id} value={x.worker_id}>{x.name}</option>)}
              </select>
            ) : <b>{w.name}</b>}
            {status && !dirty && <span className="row muted" style={{ gap: 8, fontSize: 14 }}><span className={`dot ${status.dot}`} />{status.text}</span>}
          </div>

          <div className="presets" role="radiogroup" aria-label={t("Preset")}>
            {PRESET_INFO.map((p) => (
              <button key={p.id} role="radio" aria-checked={s.preset === p.id} className={`preset${s.preset === p.id ? " active" : ""}`} onClick={() => pickPreset(p.id)}>
                <b>{t(p.title)}</b><span>{t(p.desc)}</span>
              </button>
            ))}
          </div>

          <details className="panel" open={s.preset === "custom"}>
            <summary>{t("Advanced settings")} ›</summary>
            <div style={{ marginTop: 10 }}>
              <Slider label={t("Processor (CPU) limit")} value={s.cpu_limit_pct} min={5} max={100} step={5} unit="%" onChange={(v) => edit({ cpu_limit_pct: v })} />
              <Row label={t("Use graphics card (GPU)")} desc={t("Only on supported GPUs")}>
                <Toggle checked={s.gpu_enabled} onChange={(v) => edit({ gpu_enabled: v, gpu_limit_pct: v ? Math.max(s.gpu_limit_pct, 50) : 0 })} />
              </Row>
              {s.gpu_enabled && <Slider label={t("GPU limit")} value={s.gpu_limit_pct} min={10} max={100} step={5} unit="%" onChange={(v) => edit({ gpu_limit_pct: v })} />}
              <Slider label={t("Memory limit")} value={s.memory_limit_gb} min={1} max={Math.max(2, w.hardware?.memory_gb ?? 16)} step={1} unit=" GB" onChange={(v) => edit({ memory_limit_gb: v })} />
              <Slider label={t("Disk space limit")} value={s.disk_limit_gb} min={1} max={100} step={1} unit=" GB" onChange={(v) => edit({ disk_limit_gb: v })} />
              <Slider label={t("Network limit")} value={s.network_limit_mbps} min={1} max={100} step={1} unit=" Mbps" onChange={(v) => edit({ network_limit_mbps: v })} />
              <Row label={t("Only when idle")} desc={t("Pause while you use the computer")}><Toggle checked={s.idle_only} onChange={(v) => edit({ idle_only: v })} /></Row>
              <Row label={t("Battery protection")} desc={t("Pause when running on battery")}><Toggle checked={s.battery_protection} onChange={(v) => edit({ battery_protection: v })} /></Row>
              <Row label={t("Thermal protection")} desc={t("Pause when the computer gets hot")}><Toggle checked={s.thermal_protection} onChange={(v) => edit({ thermal_protection: v })} /></Row>
              <Row label={t("Schedule")} desc={s.schedule.enabled ? t("Compute only during these hours") : t("Any time")}>
                <Toggle checked={s.schedule.enabled} onChange={(v) => edit({ schedule: { ...s.schedule, enabled: v } })} />
              </Row>
              {s.schedule.enabled && (
                <div className="row" style={{ justifyContent: "flex-end", paddingBottom: 12 }}>
                  <input className="input" type="time" value={s.schedule.start} onChange={(e) => edit({ schedule: { ...s.schedule, start: e.target.value } })} aria-label={t("Start time")} />
                  <span className="faint">–</span>
                  <input className="input" type="time" value={s.schedule.end} onChange={(e) => edit({ schedule: { ...s.schedule, end: e.target.value } })} aria-label={t("End time")} />
                  <div className="segmented">
                    {DAYS.map((d, i) => (
                      <button key={i} className={s.schedule.days.includes(i) ? "active" : ""} onClick={() => edit({ schedule: { ...s.schedule, days: s.schedule.days.includes(i) ? s.schedule.days.filter((x) => x !== i) : [...s.schedule.days, i].sort() } })}>{d}</button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </details>

          {err && <p className="error">{err}</p>}
          <div className="row">
            <button className="btn" disabled={!dirty || saving} onClick={save}>{saving ? t("Saving…") : t("Save")}</button>
            {dirty && <button className="btn ghost" onClick={() => setDraft(null)}>{t("Discard")}</button>}
          </div>

          <h2 className="section-title">{t("This computer")}</h2>
          <div className="panel">
            <Row label={t("Permission to compute")} desc={w.consent.granted ? `${t("Granted")} ${w.consent.granted_at?.slice(0, 10) ?? ""}` : t("Not granted. Nothing runs on this computer.")}>
              {w.consent.granted
                ? <button className="btn small secondary" onClick={async () => { await api.setConsent(w.worker_id, false); workers.reload(); }}>{t("Revoke")}</button>
                : <Link to="/me" className="btn small">{t("Allow")}</Link>}
            </Row>
            <Row label={t("Remove this computer")} desc={t("Disconnects it from your account. Your contribution record stays.")}>
              {confirmRemove ? (
                <span className="row">
                  <button className="btn small" style={{ background: "var(--bad)" }} onClick={async () => { await api.removeWorker(w.worker_id); setConfirmRemove(false); setWid(null); workers.reload(); }}>{t("Remove")}</button>
                  <button className="btn small ghost" onClick={() => setConfirmRemove(false)}>{t("Cancel")}</button>
                </span>
              ) : <button className="btn small secondary" onClick={() => setConfirmRemove(true)}>{t("Remove")}</button>}
            </Row>
          </div>
        </>
      )}
    </main>
  );
}

function Row({ label, desc, children }: { label: string; desc?: string; children: React.ReactNode }) {
  return (
    <div className="setting">
      <div><div>{label}</div>{desc && <div className="desc">{desc}</div>}</div>
      <div>{children}</div>
    </div>
  );
}
function Toggle({ checked, onChange }: { checked: boolean; onChange: (v: boolean) => void }) {
  return <label className="toggle"><input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} /><span /></label>;
}
function Slider({ label, value, min, max, step, unit, onChange }: { label: string; value: number; min: number; max: number; step: number; unit: string; onChange: (v: number) => void }) {
  return (
    <div className="setting">
      <div>{label}</div>
      <div className="ctrl">
        <input type="range" min={min} max={max} step={step} value={Math.min(max, value)} onChange={(e) => onChange(Number(e.target.value))} aria-label={label} />
        <output>{value}{unit}</output>
      </div>
    </div>
  );
}
