import { useEffect } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { restoreSession } from '../services/session'
import { useAuthStore } from '../store/auth.store'

export default function ProtectedRoute() {
  const status = useAuthStore((s) => s.status)
  const expiresAt = useAuthStore((s) => s.expiresAt)
  const { pathname, search, hash } = useLocation()

  useEffect(() => {
    if (!expiresAt) return
    const timer = window.setTimeout(() => void restoreSession(), Math.max(0, expiresAt - Date.now() - 60_000))
    return () => window.clearTimeout(timer)
  }, [expiresAt])

  useEffect(() => {
    if (status !== 'offline') return
    const retry = () => void restoreSession()
    window.addEventListener('online', retry)
    const timer = window.setInterval(retry, 20_000)
    return () => { window.removeEventListener('online', retry); window.clearInterval(timer) }
  }, [status])

  if (status === 'out') return <Navigate to="/login" replace state={{ from: pathname + search + hash }} />
  return <Outlet />
}
