import { Link } from 'react-router-dom'
import { CalendarClock, Hourglass, Vote, Wallet } from 'lucide-react'

import { useApi } from '../../../lib/api'
import { day, moment, money, plural, today } from '../../../lib/format'
import { Stat } from '../../../ui'
import type { DecisionListItem, ItineraryItem, MyFinance } from '../../trip/types'
import type { Trip } from '../../trips/types/trip.types'

const daysUntil = (date: string) => Math.round((Date.parse(date) - Date.parse(today())) / 86_400_000)

/** The countdown, what is due, today's plan and open decisions for the next trip. Parts a person may not see stay hidden. */
export default function Today({ trip }: { trip: Trip }) {
  const money_ = useApi<MyFinance>(`/api/trips/${trip.id}/finance/me`, trip.id)
  const plan = useApi<ItineraryItem[]>(`/api/trips/${trip.id}/itinerary`, trip.id)
  const decisions = useApi<DecisionListItem[]>(`/api/trips/${trip.id}/decisions`, trip.id)

  const left = trip.start_date ? daysUntil(trip.start_date) : null
  const due = money_.data?.obligations.filter((o) => Number(o.balance) > 0 && o.due_date).sort((a, b) => a.due_date!.localeCompare(b.due_date!))[0]
  const todays = plan.data?.filter((i) => !i.cancelled && i.local_start.slice(0, 10) === today()) ?? []
  const open = decisions.data?.filter((d) => d.status === 'open') ?? []

  return (
    <section aria-label={`At a glance: ${trip.name}`}>
      <dl className="stagger grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <Stat icon={Hourglass} label="Countdown" value={left === null ? 'Dates not set' : left > 0 ? `${plural(left, 'day')} to go` : 'Under way'} />
        {money_.data && <Stat icon={Wallet} label="Next amount due" tone={Number(money_.data.totals.overdue) > 0 ? 'danger' : undefined}
          value={due ? <>{money(due.balance)}<span className="hint block font-sans">{due.description}, by {day(due.due_date)}</span></> : 'Nothing due'} />}
        {plan.data && <Stat icon={CalendarClock} label="Today" value={todays.length === 0 ? 'Nothing planned' : <span className="block space-y-1 font-sans text-base">{todays.map((i) => <span key={i.id} className="block font-semibold">{i.title}<span className="hint block font-normal">{moment(i.starts_at, i.time_zone)}</span></span>)}</span>} />}
        {decisions.data && <Stat icon={Vote} label="Decisions on this trip" value={open.length === 0 ? 'None open' : <span className="block space-y-1 font-sans text-base">{open.map((d) => <Link key={d.id} className="link block" to={`/trips/${trip.id}/decide/${d.id}`}>{d.title}<span className="hint block">{d.responded} of {d.eligible} have voted</span></Link>)}</span>} />}
      </dl>
    </section>
  )
}
