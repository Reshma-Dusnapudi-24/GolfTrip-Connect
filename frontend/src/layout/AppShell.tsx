import { Suspense, useEffect, useRef, useState } from 'react'
import { Bell, ChevronDown, Flag, Users, WifiOff } from 'lucide-react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'

import { signOut } from '../features/auth/services/session'
import { useScoreSender } from '../features/trip/useScoreSender'
import { useAuthStore } from '../features/auth/store/auth.store'
import { store } from '../lib/store'
import { api, useAction, useApi } from '../lib/api'
import { moment, plural } from '../lib/format'
import { Loading } from '../ui'
import Brand from '../ui/Brand'
import { Avatar } from '../ui/kit'

interface Notification { id: string; title: string; body: string; link: string | null; created_at: string; read_at: string | null }

function useMenu() {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const away = (e: Event) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') { setOpen(false); box.current?.querySelector('button')?.focus() } }
    document.addEventListener('pointerdown', away)
    document.addEventListener('focusin', away)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('pointerdown', away); document.removeEventListener('focusin', away); document.removeEventListener('keydown', esc) }
  }, [open])
  return { open, setOpen, box }
}

const PANEL = 'absolute right-0 top-full z-40 mt-2 rounded-xl border border-line bg-paper text-ink shadow-xl'

function Notifications() {
  const { open, setOpen, box } = useMenu()
  const query = useApi<{ items: Notification[]; unread: number }>('/api/notifications', 'notifications')
  const readAll = useAction(() => api.post('/api/notifications/read-all'), 'notifications')
  const read = useAction((id: string) => api.post(`/api/notifications/${id}/read`), 'notifications')
  const navigate = useNavigate()
  const { refetch } = query
  useEffect(() => {
    const timer = window.setInterval(() => void refetch(), 30_000)
    return () => window.clearInterval(timer)
  }, [refetch])
  const unread = query.data?.unread ?? 0
  return (
    <div ref={box} className="relative">
      <button type="button" aria-expanded={open}
        onClick={() => setOpen(!open)} className="relative grid size-11 place-items-center rounded-md hover:bg-navy-2">
        <Bell size={20} aria-hidden /><span className="sr-only">Notifications{unread > 0 && ', unread:'}</span>
        {unread > 0 && <span className="absolute right-1 top-1 grid min-w-5 place-items-center rounded-full bg-gold-light px-1 text-xs font-bold text-navy">{unread > 9 ? '9+' : unread}</span>}
      </button>
      {open && (
        <div className={`${PANEL} fixed inset-x-3 top-20 max-h-[70dvh] overflow-y-auto sm:absolute sm:inset-x-auto sm:right-0 sm:top-full sm:w-96`}>
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <h2 className="text-xl">Notifications</h2>
            {unread > 0 && <button type="button" className="link text-sm" onClick={() => readAll.mutate()}>Mark all read</button>}
          </div>
          {!query.data?.items.length && <p className="hint p-6 text-center">Nothing yet.</p>}
          <ul>
            {query.data?.items.map((n) => (
              <li key={n.id} className="border-b border-line last:border-0">
                <button type="button" className={`block w-full px-4 py-3 text-left hover:bg-stone ${n.read_at ? '' : 'bg-canvas'}`}
                  onClick={() => { if (!n.read_at) read.mutate(n.id); setOpen(false); if (n.link) navigate(n.link) }}>
                  <span className="flex items-start gap-2 text-sm font-semibold">
                    {!n.read_at && <span className="mt-1.5 size-2 shrink-0 rounded-full bg-gold"><span className="sr-only">Unread</span></span>}
                    {n.title}
                  </span>
                  <span className="hint mt-0.5 line-clamp-2">{n.body}</span>
                  <span className="mt-1 block text-xs text-ink-3">{moment(n.created_at)}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

function Profile() {
  const { open, setOpen, box } = useMenu()
  const user = useAuthStore((s) => s.user)
  const client = useQueryClient()
  const navigate = useNavigate()
  async function leave() {
    const waiting = user ? (await store.queue(user.id)).length : 0
    if (waiting && !window.confirm(`${plural(waiting, 'score')} on this device not sent yet. They stay here until you sign in again on this device. Sign out?`)) return
    await signOut()
    client.clear()
    navigate('/login', { replace: true })
  }
  const item = 'flex min-h-11 w-full items-center px-4 py-2 text-left hover:bg-stone'
  return (
    <div ref={box} className="relative">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex min-h-11 items-center gap-1.5 rounded-md px-2 font-semibold hover:bg-navy-2">
        <Avatar name={`${user?.first_name ?? ''} ${user?.last_name ?? ''}`} size="sm" className="!bg-gold-light !text-navy" />
        <span className="sr-only max-w-28 truncate sm:not-sr-only">{user?.first_name}</span><ChevronDown size={16} aria-hidden className="hidden min-[360px]:block" /><span className="sr-only">account menu</span>
      </button>
      {open && (
        <div className={`${PANEL} w-60 overflow-hidden py-1`}>
          <Link className={item} to="/preferences" onClick={() => setOpen(false)}>My golf preferences</Link>
          <Link className={item} to="/settings" onClick={() => setOpen(false)}>Settings</Link>
          <Link className={item} to="/status" onClick={() => setOpen(false)}>System status</Link>
          <button type="button" className={`${item} border-t border-line`} onClick={() => void leave()}>Sign out</button>
        </div>
      )}
    </div>
  )
}

export default function AppShell() {
  const status = useAuthStore((s) => s.status)
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])
  // Each page names itself, so tabs and screen readers can tell them apart (WCAG 2.4.2).
  useEffect(() => {
    const parts = pathname.split('/').filter((p) => p && !/^[0-9a-f-]{36}$/.test(p)).map((p) => p.replaceAll('-', ' '))
    const name = parts.join(': ') || 'Home'
    document.title = `${name.charAt(0).toUpperCase()}${name.slice(1)} · GolfTrip Connect`
  }, [pathname])
  useScoreSender()
  const tab = ({ isActive }: { isActive: boolean }) =>
    `flex min-h-11 items-center gap-2 rounded-full px-2.5 font-semibold transition-colors sm:px-4 ${isActive ? 'bg-canvas/10 text-gold-light ring-1 ring-gold-light/50' : 'text-canvas/85 hover:bg-canvas/10 hover:text-canvas'}`
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#content" className="sr-only z-50 rounded-md bg-paper px-4 py-3 text-ink focus:not-sr-only focus:fixed focus:left-4 focus:top-4">Skip to content</a>
      <header className="on-navy sticky top-0 z-30 border-b border-gold-light/30 bg-gradient-to-r from-navy to-navy-2 text-canvas shadow-lg">
        <div className="mx-auto flex h-16 max-w-[1280px] items-center gap-2 px-3 min-[360px]:gap-4 min-[360px]:px-4 sm:h-[4.5rem] sm:gap-8 sm:px-8">
          <Link to="/dashboard" className="flex shrink-0 items-center gap-3 rounded-md">
            <Brand compact />
          </Link>
          <nav aria-label="Main" className="flex gap-1 min-[360px]:gap-2">
            <NavLink to="/trips" className={tab}><Flag size={16} aria-hidden className="hidden sm:block" />Trips</NavLink>
            <NavLink to="/groups" className={tab}><Users size={16} aria-hidden className="hidden sm:block" />Groups</NavLink>
          </nav>
          <div className="ml-auto flex items-center min-[360px]:gap-1">
            {status === 'in' && <Notifications />}
            <Profile />
          </div>
        </div>
      </header>
      {status === 'offline' && (
        <div role="status" className="flex items-center justify-center gap-2 bg-warn-bg px-4 py-2 text-center text-sm font-semibold text-warn">
          <WifiOff size={16} aria-hidden className="shrink-0" /> No connection. Rounds you opened before still work, and scores are saved on this device.
        </div>
      )}
      <div id="content" tabIndex={-1} className="flex-1 outline-none">
        {/* Keyed by section, so moving between a trip's tabs keeps the trip itself in place. */}
        <div key={pathname.split('/').slice(1, 3).join('/')} className="page-in">
          <Suspense fallback={<Loading />}><Outlet /></Suspense>
        </div>
      </div>
      <footer className="on-navy mt-16 border-t-2 border-gold-light/50 bg-gradient-to-br from-navy-2 to-navy px-4 py-10 text-sm text-mist sm:px-8">
        <div className="mx-auto flex max-w-[1280px] flex-wrap items-center justify-between gap-6">
          <Brand />
          <div className="space-y-1 sm:text-right">
            <p className="font-display text-lg text-gold-light">Decide. Commit. Play. Remember.</p>
            <p>GolfTrip Connect never holds or moves trip money.</p>
          </div>
        </div>
      </footer>
    </div>
  )
}
