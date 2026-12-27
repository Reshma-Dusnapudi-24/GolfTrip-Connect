import { useEffect, useRef } from 'react'
import { Link, NavLink, Outlet, useLocation, useOutletContext, useParams } from 'react-router-dom'
import { CalendarDays, ChevronRight, Flag, House, Images, MapPin, Users, Vote, Wallet } from 'lucide-react'

import { useApi } from '../../lib/api'
import { day, plural, words } from '../../lib/format'
import { Badge, Load } from '../../ui'
import { AvatarStack } from '../../ui/kit'
import { Hero } from '../../ui/Photo'
import { coverFor } from '../../ui/photos'
import type { Trip } from '../trips/types/trip.types'
import type { Access, Person } from './types'

export interface TripContext { access: Access; trip: Trip | undefined; can: (permission: string) => boolean; base: string; id: string }

// eslint-disable-next-line react-refresh/only-export-components
export const useTrip = () => useOutletContext<TripContext>()

const TABS = [
  ['', 'Home', 'trip:view', House], ['decide', 'Decide', 'decision:view', Vote], ['plan', 'Plan', 'itinerary:view', CalendarDays], ['money', 'Money', 'finance:view_own', Wallet],
  ['play', 'Play', 'score:view', Flag], ['memories', 'Memories', 'memory:view', Images], ['people', 'People', 'trip:view', Users],
] as const

/** The tabs float over the foot of the banner and stay in reach while the page scrolls. */
function Tabs({ allowed }: { allowed: (p: string) => boolean }) {
  const { tripId } = useParams()
  const { pathname } = useLocation()
  const box = useRef<HTMLUListElement>(null)
  useEffect(() => {
    const current = box.current?.querySelector<HTMLElement>('[aria-current="page"]')
    if (current && box.current) box.current.scrollLeft = current.offsetLeft - 24
  }, [pathname])
  return (
    <nav aria-label="Trip" className="sticky top-16 z-20 -mt-7 px-3 sm:top-[4.5rem] sm:px-8">
      <ul ref={box} className="relative mx-auto flex w-fit max-w-full gap-1 overflow-x-auto rounded-2xl border border-line bg-paper p-1.5 shadow-lift">
        {TABS.filter(([, , p]) => allowed(p)).map(([path, label, , Icon]) => (
          <li key={label}>
            <NavLink end={path === ''} to={`/trips/${tripId}${path && `/${path}`}`}
              className={({ isActive }) => `flex min-h-11 items-center gap-2 whitespace-nowrap rounded-xl px-4 font-semibold transition-colors duration-200 ${isActive ? 'bg-navy text-canvas' : 'text-ink-3 hover:bg-stone hover:text-ink'}`}>
              <Icon size={17} aria-hidden className="hidden text-gold-light sm:block" />{label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}

export default function TripLayout() {
  const { tripId = '' } = useParams()
  const base = `/api/trips/${tripId}`
  const access = useApi<Access>(`${base}/access`, tripId)
  const allowed = (p: string) => access.data?.permissions.includes(p) ?? false
  const trip = useApi<Trip>(allowed('trip:view') ? base : null, tripId)
  const roster = useApi<Person[]>(allowed('trip:view') ? `${base}/roster` : null, tripId)
  const coming = (roster.data ?? []).filter((p) => p.rsvp_status === 'confirmed' && p.role !== 'spectator')
  const { pathname } = useLocation()
  const chip = 'flex items-center gap-2 text-sm sm:min-h-8 sm:rounded-full sm:border sm:border-canvas/20 sm:bg-navy/50 sm:px-3.5 sm:py-1'
  return (
    <>
      {access.data && (
        <>
          <Hero scene={coverFor(tripId, trip.data?.destination)}>
            <div className="mx-auto max-w-[1280px] px-4 pb-11 pt-4 sm:px-8 sm:pb-14 sm:pt-8">
              <p className="flex items-center gap-1.5 text-sm text-canvas/80"><Link to="/trips" className="hover:text-gold-light">My trips</Link><ChevronRight size={14} aria-hidden /><span className="text-gold-light">Trip workspace</span></p>
              <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 sm:mt-3">
                <h1 className="text-2xl sm:text-5xl">{access.data.trip_name}</h1>
                <Badge tone="gold">{words(access.data.status)}</Badge>
              </div>
              {trip.data && (
                <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 sm:mt-4 sm:gap-2">
                  <p className={chip}><MapPin size={15} aria-hidden className="text-gold-light" />{trip.data.destination ?? 'Destination not decided'}</p>
                  {trip.data.start_date && <p className={chip}><CalendarDays size={15} aria-hidden className="text-gold-light" />{day(trip.data.start_date)} to {day(trip.data.end_date)}</p>}
                  {coming.length > 0 && <p className={`${chip} max-sm:hidden`}><AvatarStack names={coming.map((p) => p.name)} /><span aria-hidden>{plural(coming.length, 'golfer')} in</span></p>}
                </div>
              )}
            </div>
          </Hero>
          <Tabs allowed={allowed} />
        </>
      )}
      <main className="mx-auto max-w-[1280px] px-4 py-8 sm:px-8">
        <Load query={access}>
          {(data) => <div key={pathname} className="page-in"><Outlet context={{ access: data, trip: trip.data, can: allowed, base, id: tripId } satisfies TripContext} /></div>}
        </Load>
      </main>
    </>
  )
}
