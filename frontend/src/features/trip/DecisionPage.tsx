import { useState } from 'react'
import { ArrowLeft, BarChart3, Check as Tick, Clock, ExternalLink, ListChecks, Scale, ShieldCheck, Trophy, Users, X } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'

import { api, useAction, useApi } from '../../lib/api'
import { day, moment, money, plural, words, text } from '../../lib/format'
import { Badge, Check, Dialog, Empty, Form, Load, Notice, Problem, Section, Select, Submit, TextArea } from '../../ui'
import Ballot from './Ballot'
import { DeadlineFields, useDeadline } from './Deadline'
import Suggestions from './Suggestions'
import VoteSummary from './VoteSummary'
import { Offers, OptionForm } from './OptionForm'
import { useTrip } from './TripLayout'
import type { Decision, Option } from './types'
import { Avatar, Ring } from '../../ui/kit'
import { Photo } from '../../ui/Photo'
import { coverFor } from '../../ui/photos'

function OptionCard({ option, leading, decided, actions, budget }: { option: Option; leading?: boolean; decided?: boolean; actions?: React.ReactNode; budget?: string | null }) {
  const o = option
  const rows: [string, React.ReactNode][] = [
    ['Dates', o.start_date && o.end_date && `${day(o.start_date)} to ${day(o.end_date)}`],
    ['Golf', o.golf_rounds !== null && plural(o.golf_rounds, 'round')],
    ['Lodging', o.lodging], ['Travel', o.travel_minutes !== null && `${+(o.travel_minutes / 60).toFixed(1)} hours`],
    ['Included', o.inclusions], ['Not included', o.exclusions], ['Cancellation', o.cancellation], ['Loyalty', o.loyalty_benefits],
  ]
  return (
    <article className={`group flex h-full flex-col overflow-hidden rounded-2xl border bg-paper shadow-card transition-shadow hover:shadow-lift ${leading ? 'border-2 border-gold' : 'border-line'} ${o.withdrawn_reason ? 'opacity-70' : ''}`}>
      <div className="relative h-40 overflow-hidden bg-navy-2">
        <Photo scene={coverFor(o.id, `${o.title} ${o.lodging ?? ''}`)} sizes="(min-width: 1280px) 400px, (min-width: 768px) 50vw, 100vw" className="transition-transform duration-700 group-hover:scale-105" />
        <div aria-hidden className="absolute inset-0 bg-gradient-to-t from-navy/85 via-navy/10 to-transparent" />
        <span className="absolute right-3 top-3">{o.withdrawn_reason ? <Badge tone="danger">Withdrawn</Badge> : o.expired ? <Badge tone="danger">Expired</Badge> : leading && <Badge tone="gold">{decided && <Trophy size={12} aria-hidden />}{decided ? 'Chosen' : 'Leading'}</Badge>}</span>
        <h3 className="absolute inset-x-4 bottom-3 text-2xl text-canvas">{o.title}</h3>
      </div>
      <div className="flex flex-1 flex-col gap-4 p-5">
        <div className="rounded-xl bg-canvas p-4">
          <p className="money font-display text-4xl">{o.per_person ? money(o.per_person, o.currency) : 'Price unknown'}</p>
          <p className="hint">{o.per_person && `per person, ${o.per_person_is_estimate ? 'estimate' : 'confirmed price'}`}{o.per_person_note && `. ${o.per_person_note}`}</p>
          {budget && <p className="mt-2 flex items-start gap-2 text-sm font-semibold"><Scale size={15} aria-hidden className="mt-0.5 shrink-0 text-gold" /><span>{budgetNote(o, budget)}</span></p>}
          {o.added_late && <p className="mt-2"><Badge tone="warn">Added after voting opened</Badge></p>}
        </div>
        <dl className="space-y-2 text-sm">
          {rows.filter(([, v]) => v).map(([k, v]) => (
            <div key={k} className="grid grid-cols-[7.5rem_1fr] gap-2">
              <dt className="flex items-start gap-1.5 text-ink-3">{k === 'Included' ? <Tick size={15} aria-hidden className="mt-0.5 shrink-0 text-good" /> : k === 'Not included' ? <X size={15} aria-hidden className="mt-0.5 shrink-0 text-danger" /> : <span aria-hidden className="mx-1 mt-2 size-1.5 shrink-0 rounded-full bg-gold-light" />}{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
        {o.unknowns.length > 0 && <p className="rounded-lg bg-warn-bg px-3 py-2 text-sm text-warn"><span className="font-semibold">Still unknown:</span> {o.unknowns.join(', ')}</p>}
        {o.warnings.map((w) => <Notice key={w} tone="warn">{w}</Notice>)}
        {o.late_justification && <Notice tone="warn" title="Changed during voting">{o.late_justification}</Notice>}
        {o.withdrawn_reason && <p className="text-sm">{o.withdrawn_reason}</p>}
        <div className="mt-auto space-y-2 border-t border-line pt-3 text-xs text-ink-3">
          <p>
            From {o.source_url ? <a className="link" href={o.source_url} target="_blank" rel="noreferrer">{o.source_name} <ExternalLink size={13} className="inline" aria-label="opens in a new tab" /></a> : o.source_name},
            {' '}version {o.version}, checked {o.checked_days_ago === 0 ? 'today' : `${plural(o.checked_days_ago, 'day')} ago`}{o.expires_at && `. Expires ${day(o.expires_at)}`}. Added by {o.added_by} on {day(o.added_at)}.
            {o.attachments.map((a) => <a key={a.url} className="link ml-1" href={a.url} target="_blank" rel="noreferrer">{a.label}</a>)}
          </p>
          {actions}
        </div>
      </div>
    </article>
  )
}

/** Never calls an option affordable while something that costs money is left out or unknown. */
function budgetNote(o: Option, budget: string) {
  if (!o.per_person) return 'Cannot be compared with the budget: price unknown.'
  const gap = Number(o.per_person) - Number(budget)
  if (gap > 0) return `${money(gap, o.currency)} over the proposed budget.`
  return o.exclusions || o.unknowns.includes('exclusions') ? 'Within the proposed budget before extras that are not included or not known.' : 'Within the proposed budget.'
}

function Comparison({ options }: { options: Option[] }) {
  const rows: [string, (o: Option) => React.ReactNode][] = [
    ['Price per person', (o) => o.per_person ? `${money(o.per_person, o.currency)}${o.per_person_is_estimate ? ' (estimate)' : ''}${o.per_person_note ? `. ${o.per_person_note}` : ''}` : null],
    ['Price as quoted', (o) => o.price_amount ? `${money(o.price_amount, o.currency)} ${o.price_basis === 'group' ? 'for the group' : 'each'}` : null],
    ['Dates', (o) => o.start_date && o.end_date && `${day(o.start_date)} to ${day(o.end_date)}`],
    ['Golf rounds', (o) => o.golf_rounds], ['Travel time', (o) => o.travel_minutes !== null && `${+(o.travel_minutes / 60).toFixed(1)} hours`],
    ['Lodging', (o) => o.lodging], ['Included', (o) => o.inclusions], ['Not included', (o) => o.exclusions],
    ['Cancellation', (o) => o.cancellation], ['Loyalty', (o) => o.loyalty_benefits],
    ['Offer expires', (o) => o.expires_at && `${day(o.expires_at)}${o.expired ? ' (expired)' : ''}`],
  ]
  return (
    <details className="card !p-0">
      <summary className="flex min-h-14 items-center gap-2 px-5 font-semibold"><ListChecks size={18} aria-hidden className="text-gold" />Compare side by side</summary>
      <div className="overflow-x-auto border-t border-line" tabIndex={0} role="region" aria-label="Option comparison">
        <table className="w-full min-w-[32rem] text-left text-sm">
          <thead className="bg-navy text-canvas"><tr><td />{options.map((o) => <th key={o.id} scope="col" className="p-3 align-bottom font-display text-lg font-normal">{o.title}</th>)}</tr></thead>
          <tbody>{rows.map(([label, value], n) => (
            <tr key={label} className={`border-t border-line align-top ${n === 0 ? 'text-base font-semibold' : 'odd:bg-canvas'}`}><th scope="row" className="p-3 font-normal text-ink-3">{label}</th>
              {options.map((o) => { const v = value(o); return <td key={o.id} className="p-3">{v === null || v === undefined || v === false || v === '' ? <span className="text-warn">Unknown</span> : v}</td> })}</tr>))}</tbody>
        </table>
      </div>
    </details>
  )
}

const COHORTS = [['', 'Everyone'], ['player', 'Players'], ['captain', 'Captains'], ['co_organizer', 'Co-organizers'], ['organizer', 'Organizer'], ['financial_coordinator', 'Financial coordinators'], ['blocked', 'Golfers with a limit']] as const

/** Why people voted as they did, kept apart from the count. Small groups are hidden so nobody can be singled out. */
function Reasons({ decision }: { decision: Decision }) {
  const { id } = useTrip()
  const [option, setOption] = useState('')
  const [cohort, setCohort] = useState('')
  const filter = new URLSearchParams({ ...(option && { option_id: option }), ...(cohort && { cohort }) })
  const query = useApi<{ suppressed: boolean; reasons: { code: string; count: number }[] }>(`/api/decisions/${decision.id}/reasons?${filter}`, id)
  return (
    <div className="space-y-4 border-t border-line pt-5">
      <h3 className="text-xl">What mattered</h3>
      <div className="grid gap-4 sm:grid-cols-2">
        <Select label="About" value={option} onChange={(e) => setOption(e.target.value)} options={[['', 'All reasons'], ...decision.options.map((o) => [o.id, o.title] as const)]} />
        <Select label="From" value={cohort} onChange={(e) => setCohort(e.target.value)} options={COHORTS} />
      </div>
      <Load query={query}>
        {(r) => r.suppressed ? <p className="hint">Too few people to show without revealing who said what.</p>
          : r.reasons.length === 0 ? <p className="hint">No reasons match.</p>
            : <ul aria-label="Reasons" className="flex flex-wrap gap-2 text-sm">{r.reasons.map((x) => <li key={x.code} className="rounded-full bg-stone px-4 py-2"><span className="font-semibold">{words(x.code)}</span> {x.count}</li>)}</ul>}
      </Load>
    </div>
  )
}

function ResultsView({ decision }: { decision: Decision }) {
  const r = decision.results
  if (!r) return null
  const name = (o: string) => decision.options.find((x) => x.id === o)?.title ?? 'Option'
  const top = Math.max(1, ...r.rows.map((x) => x.value))
  const unit = { approval: 'approvals', single: 'votes', ranked: 'first choices', score: 'average', availability: 'can go' }[decision.method]
  return (
    <Section icon={BarChart3} title="Results" note={decision.method_explained}>
      <div className="card space-y-5">
        <p className="rounded-xl bg-canvas px-4 py-3 font-display text-xl">{r.outcome === 'no_votes' ? 'No votes yet.' : r.outcome === 'no_support' ? 'People voted, but no option got a yes.' : r.outcome === 'tie' ? `Tied: ${r.leaders.map(name).join(' and ')}. The organizer decides and explains.` : `${name(r.leaders[0])} leads.`}</p>
        <ul className="space-y-4">
          {r.rows.map((x) => (
            <li key={x.option_id}>
              <div className="flex justify-between gap-4"><span className="font-semibold">{name(x.option_id)}</span>
                <span className="money">{+x.value.toFixed(2)} {unit}{x.maybe !== undefined && `, ${x.maybe} maybe, ${x.no} no`}</span></div>
              <div className="mt-2 h-4 overflow-hidden rounded-full bg-stone"><div className={`bar h-full rounded-full ${r.leaders.includes(x.option_id) ? 'bg-gradient-to-r from-gold to-gold-light' : 'bg-field'}`} style={{ width: `${(100 * x.value) / top}%` }} /></div>
              {Boolean(x.not_seen_by) && <p className="hint mt-1">{plural(x.not_seen_by!, 'golfer')} voted before this option changed.</p>}
            </li>
          ))}
        </ul>
        {r.rounds.length > 1 && (
          <details><summary className="font-semibold">How the ranked vote was counted</summary>
            <ol className="mt-3 list-decimal space-y-1 pl-5 text-sm">{r.rounds.map((x, i) => <li key={i}>{x.eliminated ? `${name(x.eliminated)} was eliminated and its votes moved on.` : 'A majority was reached.'}</li>)}</ol></details>
        )}
        {Boolean(decision.reasons?.length) && <Reasons decision={decision} />}
        {decision.group_notes.map((n, i) => <blockquote key={i} className="border-l-2 border-gold pl-4 text-sm">{n.note}<footer className="text-ink-3">{n.name}</footer></blockquote>)}
      </div>
    </Section>
  )
}

function Outcome({ decision }: { decision: Decision }) {
  const r = decision.record
  if (!r) return null
  return (
    <section className="on-navy relative isolate space-y-4 overflow-hidden rounded-3xl bg-navy p-6 text-canvas shadow-lift sm:p-9" aria-label="Final decision">
      <Photo scene={coverFor(r.outcome_option_id, r.outcome_title)} sizes="1216px" later className="-z-20" />
      <div aria-hidden className="shade absolute inset-0 -z-10" />
      <p className="flex items-center gap-3 text-gold-light"><span aria-hidden className="grid size-12 place-items-center rounded-full border border-gold-light bg-navy/60"><Trophy size={22} /></span>Decided {day(r.decided_at)}</p>
      <h2 className="text-4xl sm:text-5xl">{r.outcome_title}</h2>
      <p className="max-w-3xl whitespace-pre-line">{r.rationale}</p>
      <dl className="grid gap-4 border-t border-ink-3 pt-4 text-sm sm:grid-cols-3">
        <div><dt className="text-mist">Participation</dt><dd>{r.participation.responded} of {r.participation.eligible} ({r.participation.percent}%){r.low_participation_reason && `. ${r.low_participation_reason}`}</dd></div>
        <div><dt className="text-mist">Strongest reasons</dt><dd>{r.strongest_reasons.map((x) => words(x.code)).join(', ') || 'None given'}</dd></div>
        <div><dt className="text-mist">Limits</dt><dd>{Object.entries(r.unresolved_blockers).map(([k, n]) => `${n} open (${k})`).join(', ') || (r.resolved_blockers ? 'All worked out' : 'None raised')}</dd></div>
      </dl>
      {r.trade_offs.length > 0 && <div className="text-sm"><p className="text-mist">Trade-offs</p><ul className="list-disc pl-5">{r.trade_offs.map((t) => <li key={t}>{t}</li>)}</ul></div>}
      {r.overrode_result && <p className="rounded-md border border-gold-light p-3 text-sm">This differs from the vote result. The organizer's reason is above.</p>}
      {r.organizer_detail && (
        <details className="text-sm">
          <summary className="min-h-11 py-2 font-semibold">Organizer record: limits and objections</summary>
          <ul className="list-disc pl-5">
            {r.organizer_detail.constraints.map((c, i) => <li key={`c${i}`}>{c.name}, {c.kind}: {c.detail}{c.resolution ? ` (worked out: ${c.resolution})` : ' (still open)'}</li>)}
            {r.organizer_detail.objections.map((o, i) => <li key={`o${i}`}>{o.name} accepts the choice {o.acceptable_if && `if ${o.acceptable_if}`}{o.max_price && ` up to ${money(o.max_price)}`}</li>)}
          </ul>
          <p className="mt-2">{plural(r.organizer_detail.private_note_count, 'private note')} kept with the votes.</p>
        </details>
      )}
    </section>
  )
}

function Finalize({ decision, onClose }: { decision: Decision; onClose: () => void }) {
  const { id } = useTrip()
  const live = decision.options.filter((o) => !o.withdrawn_reason)
  const [choice, setChoice] = useState(decision.results?.leaders[0] ?? live[0]?.id ?? '')
  const low = decision.participation.percent < decision.participation.target_percent
  const save = useAction((d: FormData) => api.post(`/api/decisions/${decision.id}:finalize`, {
    outcome_option_id: choice, rationale: text(d, 'rationale'), low_participation_reason: low ? text(d, 'low') : null, apply_to_trip: d.has('apply'),
  }), id, onClose)
  const against = decision.results && decision.results.leaders.length > 0 && !decision.results.leaders.includes(choice)
  const open = decision.organizer?.constraints.filter((c) => !c.resolved) ?? []
  const conditions = decision.organizer?.conditions.filter((c) => c.option_id === choice) ?? []
  return (
    <Dialog title="Make the decision" onClose={onClose}>
      <Form onSubmit={(d) => save.mutate(d)}>
        <Select label="Outcome" value={choice} onChange={(e) => setChoice(e.target.value)} options={live.map((o) => [o.id, o.title] as const)} />
        {against && <Notice tone="warn">The group's vote did not favor this. Your reason will be shown next to the result.</Notice>}
        {open.length > 0 && <Notice tone="warn" title={`${plural(open.length, 'limit')} still open`}><ul className="list-disc pl-5">{open.map((c) => <li key={c.id}>{c.name}, {c.kind}: {c.detail}</li>)}</ul><p className="mt-2">Deciding now records them as unresolved. It does not resolve them.</p></Notice>}
        {conditions.length > 0 && <Notice title="Conditions on this option"><ul className="list-disc pl-5">{conditions.map((c, i) => <li key={i}>{c.name}: {c.acceptable_if}{c.max_price && ` up to ${money(c.max_price)}`}</li>)}</ul></Notice>}
        <TextArea label="Why this option?" name="rationale" maxLength={2000} required minLength={10} hint="Everyone on the trip sees this." />
        {low && <TextArea label={`Only ${decision.participation.percent}% responded. Why not wait?`} name="low" maxLength={2000} required minLength={10} />}
        <Check label="Use this destination and these dates for the trip" name="apply" defaultChecked={decision.category === 'destination' || decision.category === 'package'} />
        <Submit action={save}>Finalize decision</Submit>
      </Form>
    </Dialog>
  )
}

function OrganizerPanel({ decision }: { decision: Decision }) {
  const { id } = useTrip()
  const [dialog, setDialog] = useState<null | 'extend' | 'reopen' | 'finalize' | { resolve: string }>(null)
  const act = useAction((path: string) => api.post(`/api/decisions/${decision.id}${path}`), id)
  const change = useAction(({ path, body }: { path: string; body: object }) => api.post(`/api/decisions/${decision.id}${path}`, body), id, () => setDialog(null))
  const o = decision.organizer
  const deadline = useDeadline(dialog === 'extend' ? decision.deadline : undefined)
  const remind = useAction(() => api.post<{ reminded: number }>(`/api/decisions/${decision.id}:remind`), id)
  const usable = decision.options.filter((x) => !x.withdrawn_reason).length
  const blocked = usable < 2 ? `Add at least two options before opening the vote. There ${usable === 1 ? 'is one' : 'are none'} so far.`
    : Date.parse(decision.deadline) <= Date.now() ? 'The closing time has passed, so voting cannot open. Start a new decision with a later time.' : ''
  const name = (oid: string) => decision.options.find((x) => x.id === oid)?.title
  const button = (path: string, label: string, primary?: boolean) => <button type="button" className={primary ? 'btn' : 'btn-quiet'} disabled={act.isPending} onClick={() => act.mutate(path)}>{label}</button>
  return (
    <Section icon={ShieldCheck} title="Organizer">
      <div className="card space-y-5">
        <div className="flex flex-wrap gap-3">
          {decision.status === 'draft' && <button type="button" className="btn" disabled={act.isPending || Boolean(blocked)} aria-describedby={blocked ? 'cannot-open' : undefined} onClick={() => act.mutate(':open')}>Open voting</button>}
          {decision.status === 'open' && <>
            {decision.can.finalize && <button type="button" className="btn" onClick={() => setDialog('finalize')}>Decide now</button>}
            {decision.is_open && <button type="button" className="btn-quiet" disabled={remind.isPending} onClick={() => remind.mutate()}>Remind those who have not voted</button>}
            <button type="button" className="btn-quiet" onClick={() => setDialog('extend')}>Change deadline</button>
            {decision.is_open && button(':close', 'Close voting')}
          </>}
          {decision.status === 'closed' && decision.can.finalize && <button type="button" className="btn" onClick={() => setDialog('finalize')}>Make the decision</button>}
          {(decision.status === 'closed' || decision.status === 'finalized') && decision.can.finalize && <button type="button" className="btn-quiet" onClick={() => setDialog('reopen')}>Reopen voting</button>}
        </div>
        {decision.status === 'draft' && blocked && <p id="cannot-open" className="text-sm font-semibold text-warn">{blocked}</p>}
        {remind.isSuccess && <Notice tone="good">{remind.data.reminded ? `Reminder sent to ${plural(remind.data.reminded, 'golfer')} who had not voted.` : 'No new reminder: everyone has voted or was already reminded today.'}</Notice>}
        <Problem error={act.error ?? remind.error} />
        {o && o.constraints.length > 0 && (
          <div><h3 className="mb-2 text-xl">Limits golfers raised</h3>
            <ul className="divide-y divide-line">{o.constraints.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
                <p><span className="font-semibold">{c.name}</span>, {c.kind}: {c.detail}{c.resolution && <span className="hint block">Worked out: {c.resolution}</span>}</p>
                {!c.resolved && <button type="button" className="btn-quiet" onClick={() => setDialog({ resolve: c.id })}>Mark as worked out</button>}
              </li>))}</ul></div>
        )}
        {o && o.conditions.length > 0 && <div className="text-sm"><h3 className="mb-2 text-xl">Conditions</h3><ul className="space-y-1">{o.conditions.map((c, i) => <li key={i}><span className="font-semibold">{c.name}</span> accepts {name(c.option_id)}{c.acceptable_if && ` if ${c.acceptable_if}`}{c.max_price && ` up to ${money(c.max_price)}`}</li>)}</ul></div>}
        {o && o.private_notes.length > 0 && <div className="text-sm"><h3 className="mb-2 text-xl">Private notes</h3><ul className="space-y-2">{o.private_notes.map((n, i) => <li key={i} className="border-l-2 border-gold pl-3">{n.note}<span className="hint block">{n.name}, only organizers see this</span></li>)}</ul></div>}
      </div>
      {dialog === 'finalize' && <Finalize decision={decision} onClose={() => setDialog(null)} />}
      {(dialog === 'extend' || dialog === 'reopen') && (
        <Dialog title={dialog === 'extend' ? 'Change the deadline' : 'Reopen voting'} onClose={() => setDialog(null)}>
          <Form onSubmit={(d) => { const at = deadline.check(); if (at) change.mutate({ path: `:${dialog}`, body: { deadline: at, reason: text(d, 'reason') } }) }}>
            <DeadlineFields state={deadline} label="New deadline" />
            <TextArea label="Tell the group why" name="reason" maxLength={2000} required minLength={10} />
            <Submit action={change}>Save and notify the group</Submit>
          </Form>
        </Dialog>
      )}
      {dialog !== null && typeof dialog === 'object' && (
        <Dialog title="How was this worked out?" onClose={() => setDialog(null)}>
          <Form onSubmit={(d) => change.mutate({ path: `/constraints/${dialog.resolve}:resolve`, body: { reason: text(d, 'reason') } })}>
            <TextArea label="Resolution" name="reason" maxLength={2000} required minLength={10} /><Submit action={change}>Save</Submit>
          </Form>
        </Dialog>
      )}
    </Section>
  )
}

export default function DecisionPage() {
  const { decisionId } = useParams()
  const { id, can } = useTrip()
  const query = useApi<Decision>(`/api/decisions/${decisionId}`, id)
  const [dialog, setDialog] = useState<null | 'add' | 'offers' | Option>(null)
  const [withdraw, setWithdraw] = useState<Option | null>(null)
  const [saved, setSaved] = useState('')
  const [editing, setEditing] = useState(false)
  const assumptions = useApi<{ budget_per_person: string | null }>(can('itinerary:view') ? `/api/trips/${id}/assumptions` : null, id)
  const budget = assumptions.data?.budget_per_person
  const drop = useAction((d: FormData) => api.post(`/api/decisions/${decisionId}/options/${withdraw?.id}:withdraw`, { reason: text(d, 'reason') }), id, () => setWithdraw(null))
  return (
    <Load query={query}>
      {(d) => {
        const waiting = d.participation.people.filter((p) => p.status === 'not_responded' || p.status === 'needs_review')
        const editable = d.status === 'draft' || d.status === 'open'
        return (
          <div className="space-y-10">
            <div className="card !p-6 sm:!p-8">
              <Link to={`/trips/${id}/decide`} className="link inline-flex min-h-11 items-center gap-2 text-sm"><ArrowLeft size={16} aria-hidden /> All decisions</Link>
              <div className="flex flex-wrap items-center justify-between gap-6">
                <div className="min-w-0 flex-1 basis-80">
                  <h2 className="mt-1 text-4xl">{d.title}</h2>
                  {d.description && <p className="mt-3 max-w-3xl whitespace-pre-line text-ink-2">{d.description}</p>}
                  {d.status === 'open' && <p className="mt-4 inline-flex items-center gap-2 rounded-full bg-warn-bg px-4 py-2 text-sm font-semibold text-warn"><Clock size={16} aria-hidden />{d.is_open ? 'Voting closes' : 'Voting closed'} {moment(d.deadline, d.time_zone)}</p>}
                  {d.status === 'draft' && <p className="mt-3"><Badge>Draft</Badge> <span className="hint">Voting has not opened yet.</span></p>}
                </div>
                {d.status !== 'draft' && <Ring value={d.participation.responded} max={d.participation.eligible} caption="have voted" />}
              </div>
              <ol aria-label="Progress of this decision" className="mt-6 grid grid-cols-4 gap-2 text-center text-xs font-semibold">
                {(['Options', 'Voting', 'Closed', 'Decided'] as const).map((step, n) => {
                  const at = { draft: 0, open: d.is_open ? 1 : 2, closed: 2, finalized: 3 }[d.status] ?? 0
                  return <li key={step} aria-current={n === at ? 'step' : undefined} className={n <= at ? 'text-ink' : 'text-ink-3'}><span aria-hidden className={`mb-2 block h-1.5 rounded-full ${n <= at ? 'bg-gradient-to-r from-gold to-gold-light' : 'bg-stone'}`} />{step}</li>
                })}
              </ol>
            </div>
            <Outcome decision={d} />
            {saved && <Notice tone="good">{saved} You can change it until voting closes.</Notice>}
            {d.my_response?.needs_review && d.can.vote && <Notice tone="warn" title="The options changed">Check your vote and submit it again.</Notice>}
            <Section icon={ListChecks} title="Options" action={editable && d.can.add_option && (
              <div className="flex flex-wrap gap-3">
                {can('commerce:view') && <button type="button" className="btn-quiet" onClick={() => setDialog('offers')}>Golf Packages</button>}
                <button type="button" className="btn-quiet" onClick={() => setDialog('add')}>Add an option</button>
              </div>)}>
              {d.options.length === 0 ? <Empty title="No options yet">Add at least two so the group has something to compare.</Empty> : (
                <div className="space-y-5">
                {d.options.length > 1 && <Comparison options={d.options.filter((o) => !o.withdrawn_reason)} />}
                <div className="stagger grid gap-6 md:grid-cols-2 xl:grid-cols-3">
                  {d.options.map((o) => <OptionCard key={o.id} budget={budget} option={o} decided={Boolean(d.record)} leading={d.record ? d.record.outcome_option_id === o.id : d.results?.leaders.includes(o.id)}
                    actions={d.can.manage && editable && !o.withdrawn_reason && <div className="flex gap-4"><button type="button" className="link min-h-11" onClick={() => setDialog(o)}>Update<span className="sr-only"> {o.title}</span></button><button type="button" className="link min-h-11" onClick={() => setWithdraw(o)}>Withdraw<span className="sr-only"> {o.title}</span></button></div>} />)}
                </div>
                </div>
              )}
            </Section>
            <Suggestions decision={d} />
            <div className="grid gap-10 lg:grid-cols-[1.4fr_1fr]">
              <div className="space-y-10">
                {d.can.vote && (!d.my_response || editing) ? (
                  <div className="card"><Ballot key={`${d.options_version}-${d.my_response?.revision}`} decision={d}
                    onCancel={d.my_response ? () => setEditing(false) : undefined}
                    onDone={() => { setSaved(d.my_response ? 'Your vote has been successfully updated.' : 'Your vote has been successfully submitted.'); setEditing(false); window.scrollTo({ top: 0 }) }} /></div>
                ) : d.my_response ? <VoteSummary decision={d} onEdit={d.can.vote ? () => { setSaved(''); setEditing(true) } : undefined} />
                  : d.status !== 'draft' && !d.is_open && <Notice>Voting is closed. You did not vote on this decision.</Notice>}
                <ResultsView decision={d} />
              </div>
              <div className="space-y-10">
                <Section icon={Users} title="Who has responded" note="Golfers who can vote on this trip.">
                  <div className="card space-y-4">
                    <div role="img" aria-label={`${d.participation.percent}% responded`} className="relative h-3 rounded-full bg-stone">
                      <div className="bar h-full rounded-full bg-gold" style={{ width: `${d.participation.percent}%` }} />
                      <div className="absolute -inset-y-1 w-0.5 bg-ink" style={{ left: `${d.participation.target_percent}%` }} />
                    </div>
                    <dl className="grid grid-cols-3 gap-3 text-sm">
                      <div><dt className="hint">Responded</dt><dd className="font-semibold">{d.participation.responded} of {d.participation.eligible}</dd></div>
                      <div><dt className="hint">Participation</dt><dd className="font-semibold">{d.participation.percent}% (aim {d.participation.target_percent}%)</dd></div>
                      <div><dt className="hint">Still needed</dt><dd className="font-semibold">{Math.max(0, Math.ceil((d.participation.target_percent * d.participation.eligible) / 100) - d.participation.responded)}</dd></div>
                    </dl>
                    {waiting.length > 0 && <div aria-hidden className="flex flex-wrap gap-1.5">{waiting.map((p) => <Avatar key={p.user_id} name={p.name} size="sm" className="opacity-80" />)}</div>}
                    {waiting.length > 0 && <p className="text-sm"><span className="font-semibold">Waiting for:</span> {waiting.map((p) => p.name).join(', ')}</p>}
                    {Object.keys(d.blockers).length > 0 && <p className="text-sm text-warn"><span className="font-semibold">Limits still open:</span> {Object.entries(d.blockers).map(([k, n]) => `${words(k)} (${n})`).join(', ')}</p>}
                  </div>
                </Section>
                {d.can.manage && <OrganizerPanel decision={d} />}
              </div>
            </div>
            {dialog === 'add' && <OptionForm decision={d} onClose={() => setDialog(null)} />}
            {dialog === 'offers' && <Offers decision={d} onClose={() => setDialog(null)} />}
            {dialog !== null && typeof dialog === 'object' && <OptionForm decision={d} option={dialog} onClose={() => setDialog(null)} />}
            {withdraw && <Dialog title={`Withdraw ${withdraw.title}?`} onClose={() => setWithdraw(null)}><Form onSubmit={(f) => drop.mutate(f)}><TextArea label="Tell the group why" name="reason" maxLength={2000} required minLength={10} /><Submit action={drop}>Withdraw option</Submit></Form></Dialog>}
          </div>
        )
      }}
    </Load>
  )
}
