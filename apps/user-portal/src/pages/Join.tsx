import { useEffect, useMemo, useRef, useState } from "react";
import { SimulatedWorkerNotice } from "../components/Provenance";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import type { PairingCode, Worker } from "../api/types";
import { DEFAULT_SETTINGS } from "../api/types";
import { api, ApiError } from "../api/client";
import { useAuth } from "../lib/auth";
import { detectOs, OS_LABEL } from "../lib/format";

type Step = 0 | 1 | 2 | 3;

export default function Join() {
  const { user } = useAuth();
  const [step, setStep] = useState<Step>(user ? 1 : 0);
  const [worker, setWorker] = useState<Worker | null>(null);
  useEffect(() => { if (user && step === 0) setStep(1); }, [user, step]);

  return (
    <main className="page">
      <div className="narrow">
        <div className="steps" aria-hidden>
          {[0, 1, 2, 3].map((i) => <i key={i} className={i <= step ? "done" : ""} />)}
        </div>
        {step === 0 && <AccountStep />}
        {step === 1 && <InstallStep onNext={() => setStep(2)} />}
        {step === 2 && <ConnectStep onConnected={(w) => { setWorker(w); setStep(3); }} />}
        {step === 3 && worker && <StartStep worker={worker} />}
      </div>
    </main>
  );
}

function AccountStep() {
  const { t } = useTranslation();
  const { accept } = useAuth();
  const [form, setForm] = useState({ display_name: "", email: "", password: "" });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr(null);
    try { accept((await api.signUp(form)).data); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <form className="stack" onSubmit={submit}>
      <h1 className="page-title">{t("Create your account")}</h1>
      <p className="muted">{t("It takes a minute. No wallet or payment details needed.")}</p>
      <div className="field"><label htmlFor="n">{t("Name")}</label>
        <input id="n" className="input" autoComplete="nickname" value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} /></div>
      <div className="field"><label htmlFor="e">{t("Email")}</label>
        <input id="e" className="input" type="email" required autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
      <div className="field"><label htmlFor="p">{t("Password")}</label>
        <input id="p" className="input" type="password" required minLength={8} autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></div>
      {err && <p className="error">{err}</p>}
      <button className="btn large" disabled={busy}>{t("Continue")}</button>
      <p className="muted" style={{ textAlign: "center" }}>
        {t("Already have an account?")} <Link to="/signin" className="link">{t("Sign in")}</Link>
      </p>
      <DemoButton />
    </form>
  );
}

export function DemoButton() {
  const { t } = useTranslation();
  const { accept } = useAuth();
  const nav = useNavigate();
  const [err, setErr] = useState<string | null>(null);
  return (
    <div className="devnote">
      <button type="button" className="link" onClick={async () => {
        try { accept((await api.signInDemo()).data); nav("/me"); } catch (e) { setErr((e as Error).message); }
      }}>{t("Development: explore with a demo account")}</button>
      {err && <p className="error">{err}</p>}
    </div>
  );
}

function InstallStep({ onNext }: { onNext: () => void }) {
  const { t } = useTranslation();
  const os = useMemo(detectOs, []);
  const mobile = os === "ios" || os === "android";
  return (
    <div className="stack">
      <h1 className="page-title">{t("Install the UNIVERSE app")}</h1>
      {mobile ? (
        <div className="panel stack">
          <p>{t("Phones and tablets can't compute for UNIVERSE yet.")}</p>
          <p className="muted">{t("Open this page on a Windows, Mac or Linux computer to connect it. You can still follow the project and explore the universe here.")}</p>
          <Link to="/explore" className="btn secondary">{t("Explore the universe")}</Link>
        </div>
      ) : (
        <>
          <p className="muted">
            {t("The app runs quietly in the background and only computes when you allow it.")}
          </p>
          <div className="panel stack">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <div>
                <b>UNIVERSE for {os === "other" ? t("your computer") : OS_LABEL[os]}</b>
                <div className="faint" style={{ fontSize: 13 }}>{t("Not released yet")}</div>
              </div>
              <button className="btn small" disabled>{t("Download")}</button>
            </div>
            <p className="muted" style={{ fontSize: 14 }}>
              {t("The desktop app is still in development. Until it is released, developers can connect a test computer with the mock worker:")}
            </p>
            <pre className="cmd">pnpm --filter user-portal mock-worker --code &lt;code from the next step&gt;</pre>
            <p className="faint" style={{ fontSize: 12 }}>{t("The mock worker follows the real connection, permission and settings rules but does not compute any physics.")}</p>
          </div>
        </>
      )}
      {!mobile && <button className="btn large" onClick={onNext}>{t("Next: connect this computer")}</button>}
    </div>
  );
}

function ConnectStep({ onConnected }: { onConnected: (w: Worker) => void }) {
  const { t } = useTranslation();
  const [code, setCode] = useState<PairingCode | null>(null);
  const [codeProv, setCodeProv] = useState<import("../api/types").Provenance | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [left, setLeft] = useState(0);
  const known = useRef<Set<string> | null>(null);
  const cb = useRef(onConnected);
  cb.current = onConnected;

  const newCode = async () => {
    setErr(null);
    try { const r = await api.pairingCode(); setCode(r.data); setCodeProv(r.provenance); } catch (e) { setErr((e as Error).message); }
  };
  useEffect(() => { newCode(); }, []);

  // Wait for a new computer to appear on the account.
  useEffect(() => {
    let stop = false;
    const tick = async () => {
      try {
        const ws = (await api.workers()).data;
        if (!known.current) { known.current = new Set(ws.map((w) => w.worker_id)); return; }
        const fresh = ws.find((w) => !known.current!.has(w.worker_id));
        if (fresh && !stop) { stop = true; cb.current(fresh); }
      } catch (e) { if (e instanceof ApiError && e.status === 0) setErr(e.message); }
    };
    tick();
    const i = setInterval(tick, 2000);
    return () => { stop = true; clearInterval(i); };
  }, []);

  useEffect(() => {
    if (!code) return;
    const i = setInterval(() => setLeft(Math.max(0, Math.round((Date.parse(code.expires_at) - Date.now()) / 1000))), 1000);
    return () => clearInterval(i);
  }, [code]);

  return (
    <div className="stack">
      <h1 className="page-title">{t("Connect this computer")}</h1>
      <p className="muted">{t("Open the UNIVERSE app and enter this code. This page will continue on its own.")}</p>
      <SimulatedWorkerNotice p={codeProv} compact />
      <div className="code num" aria-live="polite">{code ? code.code : "···-···"}</div>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <span className="row muted" style={{ gap: 10 }}><span className="spinner" /> {t("Waiting for your computer…")}</span>
        {code && (left > 0
          ? <span className="faint num">{t("Expires in")} {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}</span>
          : <button className="link" onClick={newCode}>{t("Get a new code")}</button>)}
      </div>
      {code && <a className="btn secondary" href={`universe://pair?code=${code.code}`}>{t("Open the UNIVERSE app")}</a>}
      {code && <pre className="cmd">cd apps/admin-portal && python -m dev_server.dev_worker --code {code.code}</pre>}
      {err && <p className="error">{err}</p>}
    </div>
  );
}

function StartStep({ worker }: { worker: Worker }) {
  const { t } = useTranslation();
  const nav = useNavigate();
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const s = DEFAULT_SETTINGS;
  const start = async () => {
    setBusy(true); setErr(null);
    try {
      await api.setConsent(worker.worker_id, true);
      await api.command(worker.worker_id, "start");
      nav("/me");
    } catch (e) { setErr((e as Error).message); setBusy(false); }
  };
  return (
    <div className="stack">
      <h1 className="page-title">{t("Connected")}</h1>
      <div className="panel row" style={{ justifyContent: "space-between" }}>
        <div>
          <b>{worker.name}</b>
          <div className="faint" style={{ fontSize: 13 }}>
            {worker.hardware ? `${OS_LABEL[worker.hardware.os]} · ${worker.hardware.cpu_cores} ${t("CPU cores")} · ${worker.hardware.memory_gb} GB` : t("Hardware not reported")}
          </div>
        </div>
        <span className="row" style={{ gap: 8 }}><span className="dot on" /> {t("Online")}</span>
      </div>
      <div className="panel stack">
        <b>{t("UNIVERSE will use this computer only like this:")}</b>
        <ul className="muted" style={{ margin: 0, paddingLeft: 18 }}>
          <li>{t("Up to")} {s.cpu_limit_pct}% {t("of the processor, at most")} {s.memory_limit_gb} GB {t("of memory")}</li>
          <li>{s.idle_only ? t("Only while you're not using the computer") : t("Also while you use the computer")}</li>
          <li>{t("Pauses on battery power and when the computer gets hot")}</li>
          <li>{t("Graphics card not used")}</li>
        </ul>
        <p className="faint" style={{ fontSize: 13 }}>{t("You can change these limits or stop at any time in Settings.")}</p>
        <label className="check">
          <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
          <span>{t("I allow UNIVERSE to use this computer for scientific computing within these limits.")}</span>
        </label>
      </div>
      {err && <p className="error">{err}</p>}
      <button className="btn large" disabled={!agree || busy} onClick={start}>{t("Start Computing")}</button>
      <button className="btn ghost" onClick={() => nav("/me")}>{t("Not now")}</button>
    </div>
  );
}
