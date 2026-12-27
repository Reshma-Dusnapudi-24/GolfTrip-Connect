import { useState } from 'react'
import { ArrowRight, CheckCircle2, Clock, Vote } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'

import { api, useAction, useApi } from '../../lib/api'
import { day, moment, words, optional, text } from '../../lib/format'
import { Badge, Check, Dialog, Empty, Form, Input, Load, Section, Select, Submit, TextArea } from '../../ui'
import { DeadlineFields, useDeadline } from './Deadline'
import { KINDS } from './setup'
import { useTrip } from './TripLayout'
import type { DecisionListItem } from './types'
import { Meter } from '../../ui/kit'
import { Photo } from '../../ui/Photo'
import { coverFor } from '../../ui/photos'

const METHODS = [
  ['ranked', 'Ranked: put options in order'], ['approval', 'Approval: pick all that work'], ['single', 'Single: pick one'],
  ['score', 'Score: rate every option'], ['availability', 'Availability: yes, maybe or no'],
] as const
const ABOUT: Record<string, string> = {
  ranked: 'The lowest option drops out and its votes move to each voter’s next choice until one has a majority. Best for three or more options.',
  approval: 'Everyone ticks each option they would happily accept. The most approvals leads.',
  single: 'Everyone picks exactly one. The most votes leads.',
  score: 'Everyone rates every option. The highest average leads.',
  availability: 'Everyone answers yes, maybe or no for each option. The most yes answers leads. Useful for dates.',
}

function NewDecision({ onClose }: { onClose: () => void }) {
  const { base, id, trip } = useTrip()
  const navigate = useNavigate()
  const [method, setMethod] = useState<string>('ranked')
  const deadline = useDeadline()
  const late = trip?.start_date && trip.status !== 'in_progress' && deadline.local.slice(0, 10) > trip.start_date
    ? `This closes after the trip starts on ${day(trip.start_date)}. That is allowed, but check it is what you mean.` : undefined
  const create = useAction((d: FormData) => api.post<{ id: string }>(`${base}/decisions`, {
    title: text(d, 'title'), description: optional(d, 'description'), category: text(d, 'category'), method,
    deadline: deadline.check(), time_zone: deadline.zone, reveal: d.has('live') ? 'live' : 'after_close', allow_golfer_options: d.has('open_options'),
  }), id, (r) => navigate(`/trips/${id}/decide/${r.id}`))
  return (
    <Dialog title="Start a decision" onClose={onClose}>
      <Form onSubmit={(d) => { if (deadline.check()) create.mutate(d) }}>
        <Input label="What are you deciding?" name="title" maxLength={200} required minLength={3} placeholder="Where should we go?" />
        <Select label="About" name="category" options={KINDS} />
        <Select label="How should people vote?" name="method" value={method} onChange={(e) => setMethod(e.target.value)} options={METHODS} hint={ABOUT[method]} />
        <DeadlineFields state={deadline} label="Voting closes" warning={late} />
        <TextArea label="Background" name="description" maxLength={4000} />
        <Check label="Golfers can add options too" name="open_options" defaultChecked />
        <Check label="Show results while voting is open" name="live" hint="Off by default, so early votes do not sway later ones." />
        <Submit action={create}>Create and add options</Submit>
      </Form>
    </Dialog>
  )
}

export default function DecideTab() {
  const { base, id, can } = useTrip()
  const [creating, setCreating] = useState(false)
  const decisions = useApi<DecisionListItem[]>(`${base}/decisions`, id)
  const state = (d: DecisionListItem) =>
    d.status === 'draft' ? <Badge>Draft</Badge>
      : d.status === 'finalized' ? <Badge tone="good">Decided</Badge>
        : !d.is_open ? <Badge tone="gold">Voting closed</Badge>
          : d.my_status === 'responded' ? <Badge tone="good">You voted</Badge>
            : <Badge tone="warn">{d.my_status === 'needs_review' ? 'Review your vote' : 'Needs your vote'}</Badge>
  return (
    <Section icon={Vote} title="Decisions" action={can('decision:create') && <button type="button" className="btn" onClick={() => setCreating(true)}>Start a decision</button>}>
      <Load query={decisions}>
        {(list) => list.length === 0
          ? <Empty title="Nothing to decide yet">{can('decision:create') ? 'Start with where to go. Add a few real options with prices, then let everyone vote.' : 'You will hear when there is something to vote on.'}</Empty>
          : (
            <ul className="stagger grid gap-5 md:grid-cols-2">
              {list.map((d) => (
                <li key={d.id}>
                  <Link to={`/trips/${id}/decide/${d.id}`} className="group lift flex h-full flex-col overflow-hidden rounded-2xl border border-line bg-paper shadow-card">
                    <span className="relative block h-28 overflow-hidden bg-navy-2">
                      <Photo scene={coverFor(d.id, d.title)} sizes="(min-width: 768px) 600px, 100vw" className="transition-transform duration-700 group-hover:scale-110" />
                      <span className="absolute left-4 top-4">{state(d)}</span>
                    </span>
                    <span className="flex flex-1 flex-col justify-between gap-4 p-5">
                      <span className="block space-y-2"><h3 className="text-2xl group-hover:underline">{d.title}</h3>
                        <span className="hint flex items-center gap-2">{d.status === 'finalized' ? <CheckCircle2 size={15} aria-hidden className="text-good" /> : <Clock size={15} aria-hidden className="text-gold" />}{words(d.method)} vote{d.status === 'open' && `, closes ${moment(d.deadline, d.time_zone)}`}</span></span>
                      <span className="block space-y-2">
                        <Meter value={d.responded} max={d.eligible} />
                        <span className="flex items-center justify-between font-semibold"><span>{d.responded} of {d.eligible} responded</span><ArrowRight size={18} aria-hidden className="text-gold transition-transform group-hover:translate-x-1" /></span>
                      </span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
      </Load>
      {creating && <NewDecision onClose={() => setCreating(false)} />}
    </Section>
  )
}
