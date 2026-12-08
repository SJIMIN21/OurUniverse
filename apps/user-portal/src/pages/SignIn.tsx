import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { useAuth } from "../lib/auth";
import { DemoButton } from "./Join";

export default function SignIn() {
  const { t } = useTranslation();
  const { accept } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try { accept((await api.signIn({ email, password })).data); nav("/me"); } catch (e) { setErr((e as Error).message); }
  };
  return (
    <main className="page">
      <form className="narrow stack" onSubmit={submit}>
        <h1 className="page-title">{t("Sign in")}</h1>
        <div className="field"><label htmlFor="e">{t("Email")}</label>
          <input id="e" className="input" type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></div>
        <div className="field"><label htmlFor="p">{t("Password")}</label>
          <input id="p" className="input" type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></div>
        {err && <p className="error">{err}</p>}
        <button className="btn large">{t("Sign in")}</button>
        <p className="muted" style={{ textAlign: "center" }}>{t("New here?")} <Link to="/join" className="link">{t("Create an account")}</Link></p>
        <DemoButton />
      </form>
    </main>
  );
}
