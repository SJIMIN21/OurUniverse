import { useState } from 'react'
import { api } from '../api'
import { ErrorLine } from '../components/ui'

export default function Login({ onSignedIn }: { onSignedIn: (token: string) => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<unknown>(null)
  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      const r = await api<{ token: string }>('/v1/admin/auth/signin', { method: 'POST', json: { email, password } })
      onSignedIn(r.token)
    } catch (err) { setError(err) }
  }
  return (
    <form className="login panel" onSubmit={submit} style={{ padding: 20 }}>
      <h1>UNIVERSE Admin</h1>
      <p className="muted">Admin accounts are separate from participant accounts. Create one with <code>python -m dev_server.manage create-admin</code>.</p>
      <label>Email<input value={email} onChange={(e) => setEmail(e.target.value)} autoFocus /></label>
      <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
      <ErrorLine error={error} />
      <button className="primary" type="submit">Sign in</button>
    </form>
  )
}
