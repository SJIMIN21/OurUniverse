import { useCallback, useEffect, useRef, useState } from "react";
import type { Provenance } from "../api/types";

/** Load data, optionally polling. Keeps last good data while refreshing. */
export function useApi<T>(fn: () => Promise<{ data: T; provenance: Provenance }>, deps: unknown[] = [], pollMs?: number) {
  const [data, setData] = useState<T | null>(null);
  const [provenance, setProvenance] = useState<Provenance | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(true);
  const fnRef = useRef(fn);
  fnRef.current = fn;

  const reload = useCallback(async () => {
    try {
      const r = await fnRef.current();
      setData(r.data);
      setProvenance(r.provenance);
      setError(null);
    } catch (e) {
      setError(e as Error);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setLoading(true);
    reload();
    if (!pollMs) return;
    const t = setInterval(() => { if (!document.hidden) reload(); }, pollMs);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, pollMs]);

  return { data, provenance, error, loading, reload, setData };
}
