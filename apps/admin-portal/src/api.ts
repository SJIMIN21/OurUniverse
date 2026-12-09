// Thin client for the shared server's Admin API (/v1/admin). The server checks every permission;
// the UI only hides what the signed-in admin cannot do.
export type Provenance = 'live' | 'mock' | 'example' | 'mixed'
export interface ApiErrorBody { code: string; message: string; detail?: unknown }

export class ApiError extends Error {
  constructor(public status: number, public body: ApiErrorBody) { super(body.message) }
}

const TOKEN = 'universe.admin.token'
export const auth = {
  get: () => sessionStorage.getItem(TOKEN),
  set: (t: string | null) => (t ? sessionStorage.setItem(TOKEN, t) : sessionStorage.removeItem(TOKEN)),
}

export async function api<T = any>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers: Record<string, string> = { 'X-Request-ID': crypto.randomUUID() }
  const token = auth.get()
  if (token) headers.Authorization = `Bearer ${token}`
  if (init.json !== undefined) headers['Content-Type'] = 'application/json'
  const res = await fetch(path, { ...init, headers, body: init.json !== undefined ? JSON.stringify(init.json) : init.body })
  if (res.status === 401) { auth.set(null); window.dispatchEvent(new Event('universe:signed-out')) }
  const body = res.headers.get('content-type')?.includes('json') ? await res.json() : null
  if (!res.ok) throw new ApiError(res.status, body ?? { code: 'http_' + res.status, message: res.statusText })
  return body as T
}

export async function blobUrl(path: string): Promise<string> {
  const res = await fetch(path, { headers: { Authorization: `Bearer ${auth.get()}` } })
  if (!res.ok) throw new Error(res.statusText)
  return URL.createObjectURL(await res.blob())
}
