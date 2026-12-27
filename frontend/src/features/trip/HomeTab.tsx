import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight, BellRing, CheckCircle2, Flag, Home, ListTodo, Plane, Ruler, Settings2, Users, Vote, Wallet } from 'lucide-react'
import { Link, Navigate } from 'react-router-dom'

import { api, useAction, useApi } from '../../lib/api'
import { day, plural, today, words, text } from '../../lib/format'
import { Badge, Check, Dialog, Empty, Form, Load, Notice, Problem, Section, Submit, TextArea } from '../../ui'
import { TRIP_STATUS_TRANSITIONS } from '../trips/utils/trip.constants'
import AssumptionsCard from './Assumptions'
import { useTrip } from './TripLayout'
import { AvatarStack, IconChip } from '../../ui/kit'
import type { Action, Person } from './types'

const OPEN = new Set(['draft', 'planning', 'confirmed'])
const ICONS = { vote: Vote, payment: Wallet, travel: Plane, handicap: Ruler, rsvp: CheckCircle2, room: Home } as Record<string, typeof Flag>

function Rsvp() {
  const { access, base, id } = useTrip()
  const answer = useAction((status: string) => api.patch(`${base}/rsvp`, { status }), id)
  const mine = access.rsvp_status
  const choices = [['confirmed', 'I am in'], ['interested', 'Interested'], ['declined', 'Cannot make it']] as const
  return (
    <div className="card space-y-4">
      <h2 className="text-2xl">Are you coming?</h2>
      {mine === 'waitlisted' && <Notice tone="warn">The trip is full, so you are on the waitlist. You will hear as soon as a place opens.</Notice>}
      <div role="group" aria-label="Your answer" className="grid gap-2 sm:grid-cols-3">
        {choices.map(([value, label]) => (
          <button key={value} type="button" aria-pressed={mine === value} disabled={answer.isPending} onClick={() => answer.mutate(value)}
            className={`min-h-12 rounded-md border px-4 font-semibold ${mine === value ? 'border-navy bg-navy text-canvas' : 'border-line-strong hover:border-ink'}`}>{label}</button>
        ))}
      </div>
      <Problem error={answer.error} />
    </div>
  )
}

function Chase() {
  const { base, id, can } = useTrip()
  const group = useApi<{ participant_id: string; name: string; actions: Action[] }[]>(`${base}/actions/group`, id)
  const [picked, setPicked] = useState<string | null>(null)
  const remind = useAction((kind: string) => api.post<{ sent: number }>(`${base}/actions:remind`, {
    kind, participant_ids: group.data?.filter((p) => p.actions.some((a) => a.kind === kind)).map((p) => p.participant_id),
  }), id, () => setPicked(null))
  const kinds: Record<string, string[]> = {}
  group.data?.forEach((p) => new Set(p.actions.map((a) => a.kind)).forEach((k) => (kinds[k] ??= []).push(p.name)))
  const label: Record<string, string> = { rsvp: 'have not said if they are coming', vote: 'still need to vote', travel: 'have no travel details', room: 'have no room', handicap: 'have no handicap', payment: 'have something to pay' }
  return (
    <Section icon={BellRing} title="Waiting on the group" note="Only people with something left to do are listed.">
      <Load query={group}>
        {() => Object.keys(kinds).length === 0 ? <Empty title="Nobody is holding you up" /> : (
          <ul className="card divide-y divide-line !py-0">
            {Object.entries(kinds).map(([kind, names]) => (
              <li key={kind} className="flex flex-wrap items-center justify-between gap-3 py-4">
                <IconChip icon={ICONS[kind] ?? Flag} size="sm" tone="warn" />
                <div className="min-w-0 flex-1 basis-60"><p className="font-semibold">{plural(names.length, 'person', 'people')} {names.length === 1 ? label[kind].replace(/^have/, 'has').replace(/^still need/, 'still needs') : label[kind]}</p><p className="hint">{names.join(', ')}</p><p className="mt-2"><AvatarStack names={names} max={8} /></p></div>
                {kind === 'payment' ? <Link className="btn-quiet" to={`/trips/${id}/money`}>Open money</Link>
                  : can('notification:send') && <button type="button" className="btn-quiet" onClick={() => setPicked(kind)}>Remind them</button>}
              </li>
            ))}
          </ul>
        )}
      </Load>
      {remind.isSuccess && <Notice tone="good">{remind.data.sent ? `${plural(remind.data.sent, 'reminder')} sent.` : 'They were already reminded today.'}</Notice>}
      {picked && (
        <Dialog title="Send a reminder" onClose={() => setPicked(null)}>
          <p>This goes only to the {plural(kinds[picked]?.length ?? 0, 'golfer')} who {label[picked]}:</p>
          <p className="font-semibold">{kinds[picked]?.join(', ')}</p>
          <Problem error={remind.error} />
          <button type="button" className="btn" disabled={remind.isPending} onClick={() => remind.mutate(picked)}>Send reminder</button>
        </Dialog>
      )}
    </Section>
  )
}

const MOVE: Record<string, [string, string]> = {
  planning: ['Start planning', 'Golfers can vote, plan and pay.'],
  confirmed: ['Confirm the trip', 'The destination and dates are set, and the roster is fixed.'],
  in_progress: ['Start the trip', 'Use this on the first day.'],
  completed: ['Mark as completed', 'Rounds, votes and plans become read-only. Payments stay open until you close the books.'],
  cancelled: ['Cancel the trip', 'This cannot be undone. Money records stay open so refunds can be recorded.'],
}

function Manage() {
  const { trip, base, id, can } = useTrip()
  const [target, setTarget] = useState<string | null>(null)
  const move = useAction((body: object) => api.patch(`${base}/status`, body), id, () => setTarget(null))
  const [sure, setSure] = useState(false)
  if (!trip) return null
  const next = TRIP_STATUS_TRANSITIONS[trip.status].filter((s) => s !== 'cancelled' || can('trip:close'))
  return (
    <Section icon={Settings2} title="Run the trip">
      <div className="card flex flex-wrap gap-3">
        {OPEN.has(trip.status) && <Link className="btn-quiet" to={`/trips/${id}/edit`}>Edit details</Link>}
        {next.map((s) => <button key={s} type="button" className={s === 'cancelled' ? 'btn-danger' : 'btn'} onClick={() => { setSure(false); setTarget(s) }}>{MOVE[s][0]}</button>)}
        {trip.status === 'completed' && <Link className="btn" to={`/trips/${id}/money`}>Close the books</Link>}
        {(trip.status === 'closed' || trip.status === 'completed') && <Link className="btn-quiet" to={`/trips/${id}/memories`}>Write the recap</Link>}
      </div>
      {target && (
        <Dialog title={MOVE[target][0]} onClose={() => setTarget(null)}>
          <Form onSubmit={(d) => move.mutate({ status: target, reason: text(d, 'reason') || null })}>
            <p>{MOVE[target][1]}</p>
            <TextArea label="Reason" name="reason" maxLength={1000} required={target === 'cancelled'} hint={target === 'cancelled' ? undefined : 'Optional. Kept in the trip history.'} />
            {target === 'cancelled' && <Check label="Yes, cancel this trip for everyone" checked={sure} onChange={(e) => setSure(e.target.checked)} />}
            <Submit action={move} disabled={target === 'cancelled' && !sure}>{MOVE[target][0]}</Submit>
          </Form>
        </Dialog>
      )}
    </Section>
  )
}

const WHERE: Record<string, string> = { draft: 'Being prepared', open: 'Voting open', closed: 'Waiting for the decision', finalized: 'Decided' }

/** What the group is deciding and where each decision stands. */
function DecisionStatus() {
  const { base, id } = useTrip()
  // Its own cache entry: the Decide tab must not be handed the copy Home saved a few seconds earlier.
  const decisions = useQuery({ queryKey: [id, 'home-decisions'], queryFn: () => api.get<{ id: string; title: string; status: string; is_open: boolean; responded: number; eligible: number }[]>(`${base}/decisions`) })
  if (!decisions.data?.length) return null
  return (
    <Section icon={Vote} title="Decisions" action={<Link className="link" to={`/trips/${id}/decide`}>Open Decide</Link>}>
      <ul aria-label="Decision status" className="card divide-y divide-line !py-0">
        {decisions.data.map((d) => (
          <li key={d.id}>
            <Link to={`/trips/${id}/decide/${d.id}`} className="flex min-h-14 flex-wrap items-center justify-between gap-3 py-3">
              <span className="font-semibold">{d.title}</span>
              <span className="flex items-center gap-3 text-sm">{d.status === 'open' && <span className="hint">{d.responded} of {d.eligible} voted</span>}{d.status === 'open' && d.eligible > 0 && <span aria-hidden className="hidden h-1.5 w-24 overflow-hidden rounded-full bg-stone sm:block"><span className="bar block h-full rounded-full bg-gold" style={{ width: `${(100 * d.responded) / d.eligible}%` }} /></span>}<Badge tone={d.status === 'finalized' ? 'good' : d.status === 'draft' ? 'plain' : 'warn'}>{d.status === 'open' && !d.is_open ? 'Voting closed' : WHERE[d.status] ?? d.status}</Badge></span>
            </Link>
          </li>
        ))}
      </ul>
    </Section>
  )
}

export default function HomeTab() {
  const { trip, base, id, can } = useTrip()
  const actions = useApi<Action[]>(can('trip:view') ? `${base}/actions` : null, id)
  const roster = useApi<Person[]>(can('trip:view') ? `${base}/roster` : null, id)
  if (!can('trip:view')) return <Navigate to={`/trips/${id}/play`} replace />
  return (
    <div className="grid gap-10 lg:grid-cols-[1.4fr_1fr]">
      <div className="space-y-10">
        <Section icon={ListTodo} title="Your next steps">
          <Load query={actions}>
            {(list) => list.length === 0 ? <Notice tone="good">You are all caught up.</Notice> : (
              <ul className="card divide-y divide-line !py-0">
                {list.map((a) => (
                  <li key={a.title}>
                    <Link to={a.link} className="group flex min-h-16 items-center gap-4 py-3">
                      <IconChip icon={ICONS[a.kind] ?? Flag} size="sm" tone={a.urgent ? 'warn' : 'gold'} />
                      <span className="min-w-0 flex-1"><span className="font-semibold group-hover:underline">{a.title}</span>{a.due && <span className="hint block">By {day(a.due)}</span>}</span>
                      <span className="flex items-center gap-3">{a.due && a.due.slice(0, 10) < today() ? <Badge tone="danger">Overdue</Badge> : a.urgent && <Badge tone="warn">Soon</Badge>}<ArrowRight size={18} aria-hidden className="text-gold" /></span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Load>
        </Section>
        {can('decision:view') && <DecisionStatus />}
        {can('itinerary:view') && <AssumptionsCard tripId={id} />}
        {can('trip:manage_participants') && <Chase />}
      </div>
      <div className="space-y-10">
        {(trip?.status === 'draft' || trip?.status === 'planning') && can('trip:rsvp') && <Rsvp />}
        <Section icon={Users} title="Who is coming" action={<Link className="link" to={`/trips/${id}/people`}>See everyone</Link>}>
          <Load query={roster}>
            {(people) => (
              <dl className="card stagger grid grid-cols-2 gap-4">
                {['confirmed', 'interested', 'waitlisted', 'declined'].map((k) => (
                  <div key={k}><dt className="hint">{words(k)}</dt><dd className="font-display text-3xl">{people.filter((p) => p.role !== 'spectator' && p.rsvp_status === k).length}</dd></div>
                ))}
              </dl>
            )}
          </Load>
        </Section>
        {trip?.description && <Section title="About this trip"><p className="whitespace-pre-line text-ink-2">{trip.description}</p></Section>}
        {can('trip:update') && <Manage />}
      </div>
    </div>
  )
}
