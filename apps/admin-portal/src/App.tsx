import { useEffect, useState } from 'react'
import { NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { api, auth } from './api'
import { useApi } from './hooks'
import Login from './pages/Login'
import Overview from './pages/Overview'
import Simulations from './pages/Simulations'
import SimulationDetail from './pages/SimulationDetail'
import Workers from './pages/Workers'
import WorkerDetail from './pages/WorkerDetail'
import Scheduler from './pages/Scheduler'
import WorkUnitDetail from './pages/WorkUnitDetail'
import Verification from './pages/Verification'
import VerificationDetail from './pages/VerificationDetail'
import Ledger from './pages/Ledger'
import Science from './pages/Science'
import Audit from './pages/Audit'
import Distributed from './pages/Distributed'

const NAV = [
  ['/', 'Network Overview'], ['/simulations', 'Simulations'], ['/workers', 'Workers'], ['/scheduler', 'Scheduler'],
  ['/distributed', 'Distributed PM'],
  ['/verification', 'Verification'], ['/ledger', 'Credit Ledger'], ['/science', 'Scientific Analysis'], ['/audit', 'Audit Trail'],
]

export default function App() {
  const [token, setToken] = useState(auth.get())
  useEffect(() => {
    const out = () => setToken(null)
    window.addEventListener('universe:signed-out', out)
    return () => window.removeEventListener('universe:signed-out', out)
  }, [])
  if (!token) return <Login onSignedIn={(t) => { auth.set(t); setToken(t) }} />
  return <Shell onSignOut={async () => { await api('/v1/admin/auth/signout', { method: 'POST' }).catch(() => {}); auth.set(null); setToken(null) }} />
}

function Shell({ onSignOut }: { onSignOut: () => void }) {
  const me = useApi('/v1/admin/me', 0).data
  return (
    <div className="shell">
      <nav className="side">
        <div className="brand">UNIVERSE<span>Admin Control Center</span></div>
        {NAV.map(([to, label]) => <NavLink key={to} to={to} end={to === '/'}>{label}</NavLink>)}
        <div className="foot">
          {me && <><div>{me.email}</div><div className="mono">{me.roles.join(', ')}</div></>}
          <button style={{ marginTop: 8 }} onClick={onSignOut}>Sign out</button>
        </div>
      </nav>
      <main>
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/simulations" element={<Simulations />} />
          <Route path="/simulations/:id" element={<SimulationDetail me={me} />} />
          <Route path="/workers" element={<Workers />} />
          <Route path="/workers/:id" element={<WorkerDetail me={me} />} />
          <Route path="/scheduler" element={<Scheduler />} />
          <Route path="/work-units/:id" element={<WorkUnitDetail me={me} />} />
          <Route path="/verification" element={<Verification />} />
          <Route path="/verification/:id" element={<VerificationDetail me={me} />} />
          <Route path="/ledger" element={<Ledger me={me} />} />
          <Route path="/science" element={<Science />} />
          <Route path="/distributed" element={<Distributed />} />
          <Route path="/audit" element={<Audit />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </main>
    </div>
  )
}

