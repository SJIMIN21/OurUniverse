import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import type { AuthSession, User } from "../api/types";
import { api, getToken, setToken } from "../api/client";

interface AuthCtx {
  user: User | null;
  ready: boolean;
  accept: (s: AuthSession) => void;
  signOut: () => Promise<void>;
}
const Ctx = createContext<AuthCtx>(null!);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (!getToken()) { setReady(true); return; }
    api.me().then((r) => setUser(r.data)).catch(() => setToken(null)).finally(() => setReady(true));
  }, []);
  const accept = useCallback((s: AuthSession) => { setToken(s.token); setUser(s.user); }, []);
  const signOut = useCallback(async () => { await api.signOut().catch(() => {}); setToken(null); setUser(null); }, []);
  return <Ctx.Provider value={{ user, ready, accept, signOut }}>{children}</Ctx.Provider>;
}
export const useAuth = () => useContext(Ctx);
