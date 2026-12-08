import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import type { Provenance } from "../api/types";
import { onProvenance } from "../api/client";
import { useAuth } from "../lib/auth";
import { ProvenanceBadge } from "./Provenance";

export default function Layout() {
  const { t } = useTranslation();
  const { user, signOut } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [prov, setProv] = useState<Provenance | null>(null);
  // Once any fixture data has been shown in this session, keep the badge visible.
  useEffect(() => onProvenance((p) => { if (p !== "live") setProv("mock"); }), []);
  useEffect(() => { window.scrollTo(0, 0); }, [loc.pathname]);

  const links: { to: string; label: string; short?: string; end?: boolean }[] = [
    { to: "/", label: t("Home"), end: true },
    { to: user ? "/me" : "/join", label: t("My Contribution"), short: t("Contribution") },
    { to: "/explore", label: t("Explore") },
    { to: "/community", label: t("Community") },
    { to: "/settings", label: t("Settings") },
  ];

  return (
    <>
      <header className="nav">
        <NavLink to="/" className="brand">UNIVERSE</NavLink>
        <nav className="nav-links">
          {links.map((l) => (
            <NavLink key={l.label} to={l.to} end={l.end} className={({ isActive }: { isActive: boolean }) => (isActive ? "active" : "")}>
              {l.label}
            </NavLink>
          ))}
        </nav>
        <div className="nav-right">
          <ProvenanceBadge p={prov} />
          {user ? (
            <button className="btn ghost small" onClick={async () => { await signOut(); nav("/"); }} title={user.email}>
              {t("Sign out")}
            </button>
          ) : (
            <NavLink to="/signin" className="btn ghost small">{t("Sign in")}</NavLink>
          )}
        </div>
      </header>
      <Outlet />
      <nav className="tabbar">
        {links.map((l) => (
          <NavLink key={l.label} to={l.to} end={l.end} className={({ isActive }: { isActive: boolean }) => (isActive ? "active" : "")}>
            {l.short ?? l.label}
          </NavLink>
        ))}
      </nav>
    </>
  );
}
