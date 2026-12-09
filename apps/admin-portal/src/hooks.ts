import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError, blobUrl } from './api'

// Polls the server. Real-time push (WebSocket /v1/admin/stream) replaces this once the scheduler emits events.
export function useApi<T = any>(path: string | null, intervalMs = 5000) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<ApiError | Error | null>(null)
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null)
  const alive = useRef(true)
  const load = useCallback(async () => {
    if (!path) return
    try {
      const d = await api<T>(path)
      if (alive.current) { setData(d); setError(null); setUpdatedAt(new Date()) }
    } catch (e) { if (alive.current) setError(e as Error) }
  }, [path])
  useEffect(() => {
    alive.current = true
    load()
    const t = intervalMs ? setInterval(load, intervalMs) : undefined
    return () => { alive.current = false; if (t) clearInterval(t) }
  }, [load, intervalMs])
  return { data, error, reload: load, updatedAt }
}

export function useBlob(path: string | null) {
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    let u: string | null = null
    if (path) blobUrl(path).then((x) => { u = x; setUrl(x) }).catch(() => setUrl(null))
    return () => { if (u) URL.revokeObjectURL(u) }
  }, [path])
  return url
}
