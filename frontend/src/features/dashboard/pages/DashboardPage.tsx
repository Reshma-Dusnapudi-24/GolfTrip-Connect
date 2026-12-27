import { useEffect, useState } from 'react'
import { ArrowRight, CalendarDays, CheckCircle2, Flag, Home, MapPin, Plane, Ruler, Vote, Wallet } from 'lucide-react'
import { Link } from 'react-router-dom'

import { useAuthStore } from '../../auth/store/auth.store'
import type { Action, ItineraryItem, MyFinance, Round } from '../../trip/types'
import { useApi } from '../../../lib/api'
import { day, money, moment, today } from '../../../lib/format'
import { store } from '../../../lib/store'
import { Badge, Empty, Load } from '../../../ui'
import Today from './Today'
import { Photo } from '../../../ui/Photo'
import { SCENES, coverFor } from '../../../ui/photos'
import { IconChip, Ring } from '../../../ui/kit'
import { TRIP_STATUS_LABELS } from '../../trips/utils/trip.constants'
import type { Trip } from '../../trips/types/trip.types'

const OVER = new Set(['completed', 'closed', 'cancelled'])
const ACTION_ICONS = { vote: Vote, payment: Wallet, travel: Plane, handicap: Ruler, rsvp: CheckCircle2, room: Home } as Record<string, typeof Flag>

function ActionRow({ action }: { action: Action }) {
  return (
    <Link to={action.link} className="group flex min-h-14 items-center gap-4 py-3">
      <IconChip icon={ACTION_ICONS[action.kind] ?? Flag} size="sm" tone={action.urgent ? 'warn' : 'gold'} />
      <span className="min-w-0 flex-1"><span className="font-semibold group-hover:underline">{action.title}</span>{action.due && <span className="hint block">By {day(action.due)}</span>}</span>
      <ArrowRight size={18} aria-hidden className="shrink-0 text-gold transition-transform group-hover:translate-x-1" />
    </Link>
  )
}

function Panel({ title, children, aside }: { title: string; children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <section className="card">
      <div className="mb-2 flex items-center justify-between gap-3"><h2 className="text-2xl">{title}</h2>{aside}</div>
      {children}
    </section>
  )
}

function NextSteps({ trip }: { trip: Trip }) {
  const actions = useApi<Action[]>(`/api/trips/${trip.id}/actions`, trip.id)
  if (!actions.data) return null
  return (
    <Panel title="Your next steps" aside={<span className="eyebrow">{trip.name.length > 28 ? 'Next trip' : trip.name}</span>}>
      {actions.data.length === 0 ? <p className="flex items-center gap-3 rounded-xl bg-good-bg p-4 font-semibold text-good"><CheckCircle2 size={20} aria-hidden /> You are all caught up.</p>
        : <ul className="divide-y divide-line">{actions.data.slice(0, 4).map((a) => <li key={a.title}><ActionRow action={a} /></li>)}</ul>}
    </Panel>
  )
}

/** What is waiting on other trips, so a vote or payment there is not missed behind the highlighted one. */
function Elsewhere({ trip }: { trip: Trip }) {
  const actions = useApi<Action[]>(`/api/trips/${trip.id}/actions`, trip.id)
  if (!actions.data?.length) return null
  return (
    <div>
      <h3 className="text-xl">{trip.name}</h3>
      <ul className="divide-y divide-line">{actions.data.map((a) => <li key={a.title}><ActionRow action={a} /></li>)}</ul>
    </div>
  )
}

/** My own share of the next trip, from the same records the Money tab shows. */
function MyPayments({ trip }: { trip: Trip }) {
  const mine = useApi<MyFinance>(`/api/trips/${trip.id}/finance/me`, trip.id)
  const totals = mine.data?.totals
  if (!totals || Number(totals.owed) <= 0) return null
  return (
    <Panel title="My payments">
      <div className="flex flex-wrap items-center gap-5">
        <Ring value={Number(totals.paid)} max={Number(totals.owed)} caption="paid" />
        <dl className="min-w-0 flex-1 basis-32 space-y-2 text-sm">
          <div><dt className="hint">My share</dt><dd className="money text-lg font-semibold">{money(totals.owed)}</dd></div>
          <div><dt className="hint">Left to pay</dt><dd className="money text-lg font-semibold">{money(totals.balance)}</dd></div>
        </dl>
      </div>
      <Link to={`/trips/${trip.id}/money`} className="link mt-3 inline-flex min-h-11 items-center">Open Money</Link>
    </Panel>
  )
}

/** The plan after today. Today's own items are in the summary above. */
function ComingUp({ trip }: { trip: Trip }) {
  const plan = useApi<ItineraryItem[]>(`/api/trips/${trip.id}/itinerary`, trip.id)
  const next = plan.data?.filter((i) => !i.cancelled && i.local_start.slice(0, 10) > today()).slice(0, 4) ?? []
  if (!next.length) return null
  return (
    <Panel title="Coming up">
      <ol className="relative space-y-4 border-l-2 border-gold-light/60 pl-5">
        {next.map((i) => (
          <li key={i.id} className="relative">
            <span aria-hidden className="absolute -left-[1.7rem] top-1.5 size-3 rounded-full border-2 border-paper bg-gold" />
            <p className="font-semibold">{i.title}</p>
            <p className="hint">{moment(i.starts_at, i.time_zone)}{i.location && `, ${i.location}`}</p>
          </li>
        ))}
      </ol>
    </Panel>
  )
}

function TripTile({ trip }: { trip: Trip }) {
  return (
    <Link to={`/trips/${trip.id}`} className="group lift flex h-full flex-col overflow-hidden rounded-2xl border border-line bg-paper shadow-card">
      <span className="relative block h-32 overflow-hidden bg-navy-2">
        <Photo scene={coverFor(trip.id, trip.destination)} sizes="(min-width: 640px) 360px, 100vw" className="transition-transform duration-700 group-hover:scale-110" />
        <span className="absolute right-3 top-3"><Badge tone="gold">{TRIP_STATUS_LABELS[trip.status]}</Badge></span>
      </span>
      <span className="block space-y-1.5 p-4">
        <span className="block font-display text-xl group-hover:underline">{trip.name}</span>
        <span className="hint flex items-center gap-2"><MapPin size={14} aria-hidden className="text-gold" />{trip.destination ?? 'Destination not decided'}</span>
        {trip.start_date && <span className="hint flex items-center gap-2"><CalendarDays size={14} aria-hidden className="text-gold" />{day(trip.start_date)}</span>}
      </span>
    </Link>
  )
}

function SavedRounds({ userId }: { userId: string }) {
  const [rounds, setRounds] = useState<Round[] | null>(null)
  useEffect(() => { void store.rounds<Round>(userId).then(setRounds, () => setRounds([])) }, [userId])
  return (
    <main className="mx-auto max-w-2xl space-y-6 px-4 py-12">
      <h1 className="text-4xl">You are offline</h1>
      <p>You can keep scoring any round saved on this device. Everything else comes back with your connection.</p>
      {rounds?.length ? (
        <ul className="card divide-y divide-line !py-0">{rounds.map((r) => (
          <li key={r.id}><Link to={`/trips/${r.trip_id}/play/${r.id}`} className="group flex items-center justify-between gap-4 py-4"><span><span className="font-semibold group-hover:underline">{r.name}</span><span className="hint block">{r.course.name}, {day(r.play_date)}</span></span><ArrowRight size={18} aria-hidden className="text-gold" /></Link></li>
        ))}</ul>
      ) : rounds && <Empty title="No rounds saved on this device" />}
    </main>
  )
}

function Watching() {
  const list = useApi<{ trip_id: string; trip_name: string }[]>('/api/spectating', 'trips')
  if (!list.data?.length) return null
  return (
    <Panel title="Leaderboards you follow">
      <ul className="divide-y divide-line">{list.data.map((t) => (
        <li key={t.trip_id}><Link to={`/trips/${t.trip_id}/play`} className="group flex items-center justify-between gap-4 py-4"><span className="font-semibold group-hover:underline">{t.trip_name}</span><ArrowRight size={18} aria-hidden className="text-gold" /></Link></li>
      ))}</ul>
    </Panel>
  )
}

export default function DashboardPage() {
  const user = useAuthStore((s) => s.user)
  const status = useAuthStore((s) => s.status)
  const trips = useApi<{ items: Trip[] }>('/api/trips?limit=100', 'trips')
  if (status === 'offline') {
    return user && <SavedRounds userId={user.id} />
  }
  return (
    <main className="mx-auto max-w-[1280px] px-4 py-6 sm:px-8 sm:py-8">
      <Load query={trips}>
        {({ items }) => {
          const active = items.filter((t) => !OVER.has(t.status))
            .sort((a, b) => (a.start_date ?? '9999').localeCompare(b.start_date ?? '9999'))
          const [next, ...others] = active
          const past = items.filter((t) => OVER.has(t.status))
          return (
            <div className="space-y-6">
              <section className="on-navy grid overflow-hidden rounded-3xl bg-gradient-to-br from-navy-2 to-navy text-canvas shadow-lift md:grid-cols-[1.15fr_1fr]">
                <div className="rise p-5 sm:p-9">
                  <p className="text-xs font-semibold uppercase tracking-[0.14em] text-gold-light">{next ? 'Your next golf trip' : 'Welcome to GolfTrip Connect'}</p>
                  <h1 className="mt-2 text-2xl text-mist">Hello, {user?.first_name}</h1>
                  {next ? (
                    <>
                      <h2 className="mt-3 text-4xl sm:text-5xl"><Link to={`/trips/${next.id}`} className="hover:text-gold-light">{next.name}</Link></h2>
                      <p className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-mist">
                        <span className="flex items-center gap-2"><MapPin size={16} aria-hidden className="text-gold-light" />{next.destination ?? 'Destination not decided'}</span>
                        {next.start_date && <span className="flex items-center gap-2"><CalendarDays size={16} aria-hidden className="text-gold-light" />{day(next.start_date)} to {day(next.end_date)}</span>}
                      </p>
                      <div className="mt-6 flex flex-wrap gap-3">
                        <Link to={`/trips/${next.id}`} className="btn">Open trip</Link>
                        <Link to="/trips/create" className="btn-quiet !border-canvas/40 !bg-transparent !text-canvas hover:!border-gold-light">Start another trip</Link>
                      </div>
                    </>
                  ) : (
                    <>
                      <h2 className="mt-3 text-4xl sm:text-5xl">Where are you playing next?</h2>
                      <div className="mt-6 flex flex-wrap gap-3">
                        <Link to="/trips/create" className="btn">Start a trip</Link>
                        <Link to="/groups/create" className="btn-quiet">Create a group first</Link>
                      </div>
                    </>
                  )}
                </div>
                <div className="relative hidden min-h-44 overflow-hidden md:block">
                  <Photo scene={next ? coverFor(next.id, next.destination) : SCENES.coast} eager later sizes="(min-width: 768px) 560px, 100vw" className="kenburns" />
                  <div aria-hidden className="absolute inset-0 bg-gradient-to-r from-navy via-navy/15 to-transparent" />
                </div>
              </section>
              {next && <Today trip={next} />}
              <div className="grid items-start gap-6 lg:grid-cols-[1.75fr_1fr]">
                <div className="space-y-6">
                  {next && <NextSteps trip={next} />}
                  {others.length > 0 && (
                    <section aria-label="Waiting on your other trips" className="card space-y-4 has-[h3]:block hidden">
                      <h2 className="text-2xl">Also waiting for you</h2>
                      {others.slice(0, 6).map((t) => <Elsewhere key={t.id} trip={t} />)}
                    </section>
                  )}
                  <section>
                    <h2 className="mb-4 text-2xl">Also coming up</h2>
                    {others.length
                      ? <ul className="stagger grid gap-4 sm:grid-cols-2">{others.slice(0, 4).map((t) => <li key={t.id}><TripTile trip={t} /></li>)}</ul>
                      : <Empty title="Nothing here yet" />}
                  </section>
                </div>
                <div className="space-y-6">
                  {next && <MyPayments trip={next} />}
                  {next && <ComingUp trip={next} />}
                  <Panel title="Past trips">
                    {past.length === 0 ? <p className="hint">Finished trips will be kept here.</p> : (
                      <ul className="divide-y divide-line">
                        {past.slice(0, 6).map((t) => (
                          <li key={t.id}>
                            <Link to={`/trips/${t.id}`} className="group flex items-center gap-4 py-3">
                              <span className="relative size-16 shrink-0 overflow-hidden rounded-xl bg-navy-2"><Photo scene={coverFor(t.id, t.destination)} sizes="64px" className="transition-transform duration-500 group-hover:scale-110" /></span>
                              <span className="min-w-0 flex-1"><span className="font-semibold group-hover:underline">{t.name}</span><span className="hint block">{t.destination ?? 'Destination not decided'}{t.start_date && `, ${day(t.start_date)}`}</span></span>
                              <Badge>{TRIP_STATUS_LABELS[t.status]}</Badge>
                            </Link>
                          </li>
                        ))}
                      </ul>
                    )}
                  </Panel>
                  <Watching />
                </div>
              </div>
            </div>
          )
        }}
      </Load>
    </main>
  )
}
