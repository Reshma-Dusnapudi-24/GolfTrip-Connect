import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Armchair, CheckCircle2, Flag, History as HistoryIcon, Mail, UserPlus, Users } from 'lucide-react'

import { api, useAction, useApi } from '../../lib/api'
import { money, moment, plural, text, words } from '../../lib/format'
import { Badge, Dialog, Empty, Form, Input, Load, Notice, Problem, Section, Select, Stat, Submit, TextArea } from '../../ui'
import { TRIP_ROLE_LABELS } from '../trips/utils/trip.constants'
import type { TripRole } from '../trips/types/trip.types'
import { useTrip } from './TripLayout'
import { Avatar, Meter } from '../../ui/kit'
import type { Action, FinanceOverview, Person } from './types'

interface Member { user_id: string; display_name?: string; first_name?: string; last_name?: string; is_active?: boolean }
interface Invitation { id: string; role: string; expires_at: string; viewed_at: string | null; redeemed_at: string | null; revoked_at: string | null; created_at: string }
interface Seat { id: string; user_id: string; is_active: boolean }
interface Chase { participant_id: string; name: string; actions: Action[] }

const RSVP = ['invited', 'viewed', 'interested', 'confirmed', 'declined', 'waitlisted'] as const
const rsvpTone = (s: string) => (s === 'confirmed' ? 'good' : s === 'declined' ? 'danger' : s === 'waitlisted' ? 'warn' : 'plain')
const roleLabel = (role: string) => TRIP_ROLE_LABELS[role as TripRole] ?? words(role)
const TODO: Record<string, string> = { rsvp: 'RSVP', vote: 'Vote', travel: 'Travel details', room: 'Room preference', handicap: 'Handicap', payment: 'Payment' }

/** What each role can actually do, matching the server's permission table. */
const ROLE_ABOUT: [string, string][] = [
  ['organizer', 'Runs the trip: roster and roles, decisions and the final call, plans, costs, scoring and history.'],
  ['co_organizer', 'Manages trip details, the roster, decision options, plans, rooms and rounds. Cannot finalize decisions, change roles or see other golfers’ money.'],
  ['financial_coordinator', 'A golfer who also manages costs, splits, payments and closing the books.'],
  ['captain', 'A golfer. In this version captains have the same access as players.'],
  ['player', 'Votes, plans their travel, pays their own share and scores.'],
  ['guest', 'Can answer the invitation and see rounds and results. No votes, itinerary, travel or money.'],
  ['spectator', 'Sees results only, without player names.'],
]

function EditPerson({ person, onClose }: { person: Person; onClose: () => void }) {
  const { base, id, can } = useTrip()
  const [removing, setRemoving] = useState(false)
  const finance = useApi<FinanceOverview>(removing && can('finance:view_all') ? `${base}/finance` : null, id)
  const role = useAction((d: FormData) => api.patch(`${base}/participants/${person.participant_id}/role`, { role: text(d, 'role'), reason: text(d, 'reason') || null }), id, onClose)
  const remove = useAction(() => api.del(`${base}/participants/${person.participant_id}`), id, onClose)
  const [chosen, setChosen] = useState(person.role)
  const owes = finance.data?.people.find((p) => p.participant_id === person.participant_id)
  return (
    <Dialog title={removing ? `Remove ${person.name}?` : person.name} onClose={onClose}>
      {!removing && can('trip:manage_roles') && (
        <Form onSubmit={(d) => role.mutate(d)}>
          <Select label="Trip role" name="role" value={chosen} onChange={(e) => setChosen(e.target.value)} options={Object.entries(TRIP_ROLE_LABELS) as [string, string][]}
            hint={ROLE_ABOUT.find(([r]) => r === chosen)?.[1]} />
          <TextArea label="Reason" name="reason" maxLength={1000} hint="Optional. Kept in the trip history." />
          <Submit action={role}>Save role</Submit>
        </Form>
      )}
      {!removing ? (
        <div className="space-y-3 border-t border-line pt-5">
          <button type="button" className="btn-danger" onClick={() => setRemoving(true)}>Remove from trip</button>
        </div>
      ) : (
        <div className="space-y-4">
          <p>{person.name} will lose access to this trip. Their history, votes, obligations and payment records are kept.</p>
          {can('finance:view_all') ? (
            <Load query={finance}>
              {() => !owes || owes.obligations.length === 0 ? <Notice>No costs are assigned to them.</Notice> : (
                <Notice tone="warn" title="They have costs on this trip">
                  <p>Owed {money(owes.owed)}, paid {money(owes.paid)}, still to pay {money(owes.balance)}.</p>
                  <ul className="mt-1 list-disc pl-5">{owes.obligations.map((o) => <li key={o.id}>{o.description} ({o.component}): {money(o.owed)}</li>)}</ul>
                  <p className="mt-2">Removing them changes none of these amounts. Each new split is previewed and needs approval under <Link className="link" to={`/trips/${id}/money`}>Money</Link>.</p>
                </Notice>
              )}
            </Load>
          ) : <Notice>Removing someone changes no one’s costs. If they have any, the organizer or financial coordinator reviews them under Money.</Notice>}
          <Problem error={remove.error} />
          <div className="flex flex-wrap gap-3">
            <button type="button" className="btn-danger" disabled={remove.isPending} onClick={() => remove.mutate()}>Yes, remove {person.name}</button>
            <button type="button" className="btn-quiet" onClick={() => setRemoving(false)}>Keep them</button>
          </div>
        </div>
      )}
    </Dialog>
  )
}

function InviteLink({ token }: { token: string }) {
  const url = `${window.location.origin}/join#token=${token}`
  return (
    <div className="space-y-3">
      <Notice tone="good" title="Send them this link">It works once and expires in three days. It is not shown again.</Notice>
      <Input label="Invitation link" readOnly value={url} onFocus={(e) => e.target.select()} />
      <button type="button" className="btn-quiet" onClick={() => void navigator.clipboard.writeText(url)}>Copy link</button>
    </div>
  )
}

interface Added { added: string[]; restored: string[]; already_on_trip: string[] }
const memberName = (m: Member) => m.display_name || `${m.first_name} ${m.last_name}`

function AddPeople({ people, onAdded, onClose }: { people: Person[]; onAdded: (message: string) => void; onClose: () => void }) {
  const { base, id, trip, access } = useTrip()
  const group = useApi<{ items: Member[] }>(trip ? `/api/groups/${trip.group_id}/members` : null, 'groups')
  const seats = useApi<Seat[]>(access.role === 'organizer' ? `${base}/participants?include_inactive=true` : null, id)
  const [picked, setPicked] = useState<string[]>([])
  const members = (group.data?.items ?? []).filter((m) => m.is_active !== false)
  const here = new Map(people.map((p) => [p.user_id, p]))
  const available = members.filter((m) => !here.has(m.user_id))
  const joined = members.filter((m) => here.has(m.user_id))
  const chosen = available.filter((m) => picked.includes(m.user_id)).map((m) => m.user_id)
  const removed = (member: Member) => seats.data?.some((s) => !s.is_active && s.user_id === member.user_id)
  const add = useAction((user_ids: string[]) => api.post<Added>(`${base}/participants:bulk`, { user_ids }), id, (result) => {
    const names = [...result.added, ...result.restored].map((uid) => memberName(members.find((m) => m.user_id === uid)!))
    onAdded(names.length
      ? `Added to the trip: ${names.join(', ')}. They show as Invited until they reply.`
      : 'Nobody new was added: they are already on this trip.')
    onClose()
  })
  const invite = useAction((d: FormData) => api.post<{ invitation_token: string }>(`${base}/invitations`, { invited_email: text(d, 'email'), role: text(d, 'role') }), id)
  return (
    <Dialog title="Add people" onClose={onClose}>
      <h3 className="text-xl">From your group</h3>
      <Load query={group}>
        {() => (
          <>
            {available.length === 0 ? <p className="hint">Everyone in the group is already on this trip.</p> : (
              <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); add.mutate(chosen) }}>
                <p className="hint">Choose who to add. They are invited, not confirmed, and take no place until they say they are coming.</p>
                <label className="flex min-h-11 items-center gap-3 border-b border-line font-semibold">
                  <input type="checkbox" checked={chosen.length === available.length} onChange={(e) => setPicked(e.target.checked ? available.map((m) => m.user_id) : [])} />
                  Select all ({available.length})
                </label>
                <ul aria-label="Available to add" className="divide-y divide-line">
                  {available.map((m) => (
                    <li key={m.user_id}>
                      <label className="flex min-h-11 items-center gap-3 py-2">
                        <input type="checkbox" checked={picked.includes(m.user_id)} onChange={(e) => setPicked(e.target.checked ? [...picked, m.user_id] : picked.filter((u) => u !== m.user_id))} />
                        <span>{memberName(m)}{removed(m) && <span className="hint block">Removed from this trip earlier</span>}</span>
                      </label>
                    </li>
                  ))}
                </ul>
                <Problem error={add.error} />
                <button type="submit" className="btn w-full sm:w-auto" disabled={!chosen.length || add.isPending}>
                  {add.isPending ? 'Adding…' : chosen.length ? `Add ${plural(chosen.length, 'person', 'people')}` : 'Add selected'}
                </button>
              </form>
            )}
            {joined.length > 0 && (
              <div>
                <h4 className="font-semibold">Already on this trip ({joined.length})</h4>
                <ul aria-label="Already on this trip" className="mt-1 text-sm">
                  {joined.map((m) => <li key={m.user_id} className="flex justify-between gap-3 py-1"><span>{memberName(m)}</span><span className="hint">{words(here.get(m.user_id)!.rsvp_status)}</span></li>)}
                </ul>
              </div>
            )}
          </>
        )}
      </Load>
      <div className="border-t border-line pt-5">
        <h3 className="mb-4 text-xl">Someone new</h3>
        <Form onSubmit={(d) => invite.mutate(d)}>
          <Input label="Email" name="email" type="email" required hint="Only an account with this email can use the link." />
          <Select label="Join as" name="role" options={[['player', 'Player'], ['guest', 'Guest'], ['spectator', 'Spectator']]} />
          <Submit action={invite}>Create invitation link</Submit>
        </Form>
        {invite.data && <div className="mt-4"><InviteLink token={invite.data.invitation_token} /></div>}
      </div>
    </Dialog>
  )
}

/** The server never returns invited addresses; to replace a link, invite the same email again under Add people. */
function Invitations() {
  const { base, id } = useTrip()
  const invitations = useApi<Invitation[]>(`${base}/invitations`, id)
  const revoke = useAction((iid: string) => api.del(`${base}/invitations/${iid}`), id)
  const status = (i: Invitation) => i.redeemed_at ? (['Accepted', 'good'] as const) : i.revoked_at ? (['Cancelled', 'plain'] as const)
    : new Date(i.expires_at) <= new Date() ? (['Expired', 'danger'] as const) : ([i.viewed_at ? 'Opened' : 'Waiting', 'warn'] as const)
  if (!invitations.data?.length) return null
  return (
    <Section icon={UserPlus} title="Invitations" note="Links are never shown again. Inviting the same email again replaces the earlier link. Addresses are not listed, to keep them private.">
      <ul aria-label="Invitations" className="card divide-y divide-line !py-0">
        {invitations.data.map((i) => {
          const [label, tone] = status(i)
          const pending = !i.redeemed_at && !i.revoked_at && new Date(i.expires_at) > new Date()
          return (
            <li key={i.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div><p className="font-semibold">{roleLabel(i.role)} invitation</p>
                <p className="hint">Created {moment(i.created_at)}. {i.redeemed_at ? `Accepted ${moment(i.redeemed_at)}` : `Expires ${moment(i.expires_at)}`}</p></div>
              <div className="flex items-center gap-3">
                <Badge tone={tone}>{label}</Badge>
                {pending && <button type="button" className="btn-quiet" disabled={revoke.isPending} onClick={() => revoke.mutate(i.id)}>Cancel<span className="sr-only"> {roleLabel(i.role)} invitation created {moment(i.created_at)}</span></button>}
              </div>
            </li>
          )
        })}
      </ul>
      <Problem error={revoke.error} />
    </Section>
  )
}

interface Event { id: number; action: string; reason: string | null; at: string; by: string; subject?: string | null; change?: { from?: string; to?: string; role?: string } }

function History() {
  const { base, id } = useTrip()
  const log = useApi<{ verified: boolean; events: Event[] }>(`${base}/audit`, id)
  return (
    <Section icon={HistoryIcon} title="Trip history" note="The latest important changes, newest first. It cannot be edited.">
      <Load query={log}>
        {({ verified, events }) => (
          <div className="card">
            <Badge tone={verified ? 'good' : 'danger'}>{verified ? 'Record is intact' : 'Record has been altered'}</Badge>
            <ol className="mt-4 max-h-96 divide-y divide-line overflow-y-auto" tabIndex={0} aria-label="Trip history entries">
              {events.map((e) => (
                <li key={e.id} className="py-3 text-sm">
                  <p><span className="font-semibold">{words(e.action.replaceAll('.', ' '))}</span>{e.subject && `: ${e.subject}`} by {e.by}</p>
                  {e.change?.from && e.change.to && <p>{roleLabel(e.change.from)} to {roleLabel(e.change.to)}</p>}
                  <p className="hint">{moment(e.at)}{e.reason && `. ${e.reason}`}</p>
                </li>
              ))}
            </ol>
          </div>
        )}
      </Load>
    </Section>
  )
}

export default function PeopleTab() {
  const { base, id, can, trip } = useTrip()
  const manager = can('trip:manage_participants')
  const roster = useApi<Person[]>(`${base}/roster`, id)
  const chase = useApi<Chase[]>(manager ? `${base}/actions/group` : null, id)
  const mine = useApi<Action[]>(!manager ? `${base}/actions` : null, id)
  const editable = manager && (trip?.status === 'draft' || trip?.status === 'planning')
  const [adding, setAdding] = useState(false)
  const [added, setAdded] = useState('')
  const [editing, setEditing] = useState<Person | null>(null)
  const [search, setSearch] = useState('')
  const [role, setRole] = useState('')
  const [rsvp, setRsvp] = useState('')
  const remind = useAction(({ kind, person }: { kind: string; person: Person }) =>
    api.post<{ sent: number }>(`${base}/actions:remind`, { kind, participant_ids: [person.participant_id] })
      .then((r) => ({ ...r, name: person.name, kind })), id)
  const todo = (p: Person) => (manager ? chase.data?.find((c) => c.participant_id === p.participant_id)?.actions : p.is_me ? mine.data : undefined) ?? []

  return (
    <div className="space-y-10">
      <Section icon={Users} title="People" action={editable && <button type="button" className="btn" onClick={() => { setAdded(''); setAdding(true) }}>Add people</button>}
        note={manager && !editable ? 'The roster can change while the trip is a draft or in planning.' : undefined}>
        <Load query={roster}>
          {(people) => {
            const count = (status: string) => people.filter((p) => p.rsvp_status === status).length
            const seated = people.filter((p) => p.rsvp_status === 'confirmed' && p.role !== 'spectator').length
            const shown = people.filter((p) => p.name.toLowerCase().includes(search.trim().toLowerCase())
              && (!role || p.role === role) && (!rsvp || p.rsvp_status === rsvp))
            return (
              <>
                <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                  <Stat icon={Users} label="People on the trip" value={people.length} hint="Everyone added, whatever their reply" />
                  <Stat icon={Flag} label="Total capacity" value={trip?.capacity ?? 'No limit'} hint="Golfer places on this trip" />
                  <Stat icon={CheckCircle2} label="Confirmed golfers" value={seated} hint="Said they are coming; spectators not counted" />
                  <Stat icon={Armchair} label="Available places" tone={trip?.capacity && seated >= trip.capacity ? 'warn' : undefined} value={trip?.capacity ? Math.max(trip.capacity - seated, 0) : 'No limit'} hint="Capacity less confirmed golfers" />
                </dl>
                {Boolean(trip?.capacity) && <Meter value={seated} max={trip!.capacity!} tone={seated >= trip!.capacity! ? 'good' : 'gold'} />}
                {added && <Notice tone="good">{added}</Notice>}
                <dl aria-label="Replies" className="flex flex-wrap gap-2 text-sm">
                  {RSVP.map((s) => <div key={s} className="flex gap-2 rounded-full bg-stone px-4 py-2"><dt>{words(s)}</dt><dd className="font-semibold">{count(s)}</dd></div>)}
                </dl>
                <div className="grid gap-4 sm:grid-cols-[1fr_14rem_14rem_auto] sm:items-end">
                  <Input label="Search by name" type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
                  <Select label="Role" value={role} onChange={(e) => setRole(e.target.value)} options={[['', 'All roles'], ...(Object.entries(TRIP_ROLE_LABELS) as [string, string][])]} />
                  <Select label="Reply" value={rsvp} onChange={(e) => setRsvp(e.target.value)} options={[['', 'All replies'], ...RSVP.map((s) => [s, words(s)] as const)]} />
                  <button type="button" className="btn-quiet" disabled={!search && !role && !rsvp} onClick={() => { setSearch(''); setRole(''); setRsvp('') }}>Clear filters</button>
                </div>
                {remind.isSuccess && <Notice tone="good">{remind.data.sent ? `Reminder sent to ${remind.data.name} (${TODO[remind.data.kind]}).` : `${remind.data.name} was already reminded about this today.`}</Notice>}
                <Problem error={remind.error} />
                {shown.length === 0 ? <Empty title="Nobody matches these filters" /> : (
                  <ul aria-label="People on the trip" className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                    {shown.map((p) => (
                      <li key={p.participant_id} className={`card flex flex-col justify-between gap-4 !p-5 transition-shadow hover:shadow-lift ${p.is_me ? '!border-2 !border-gold' : ''}`}>
                        <div className="min-w-0">
                          <div className="flex items-start gap-3">
                            <Avatar name={p.name} size="lg" />
                            <div className="min-w-0">
                              <p className="break-words font-display text-xl">{p.name}{p.is_me && ' (you)'}</p>
                              <p className="mt-1"><span className="rounded-md bg-navy px-2 py-0.5 text-xs font-semibold text-gold-light">{roleLabel(p.role)}</span></p>
                              {p.email && <p className="hint mt-1 flex items-center gap-1.5 break-all"><Mail size={13} aria-hidden className="shrink-0 text-gold" />{p.email}</p>}
                            </div>
                          </div>
                          {todo(p).length > 0 && (
                            <ul aria-label={`Still to do for ${p.name}`} className="mt-2 flex flex-wrap items-center gap-2">
                              {[...new Set(todo(p).map((a) => a.kind))].map((kind) => (
                                <li key={kind} className="flex items-center gap-2">
                                  <Badge tone="warn">{TODO[kind] ?? words(kind)}</Badge>
                                  {can('notification:send') && !p.is_me && kind !== 'payment' && <button type="button" className="link min-h-11 text-sm" disabled={remind.isPending} onClick={() => remind.mutate({ kind, person: p })}>Remind<span className="sr-only"> {p.name}: {TODO[kind]}</span></button>}
                                </li>
                              ))}
                            </ul>
                          )}
                        </div>
                        <div className="flex items-center justify-between gap-3 border-t border-line pt-3">
                          <Badge tone={rsvpTone(p.rsvp_status)}>{words(p.rsvp_status)}</Badge>
                          {editable && !p.is_me && <button type="button" className="btn-quiet" onClick={() => setEditing(p)}>Change<span className="sr-only"> {p.name}</span></button>}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
                {shown.length !== people.length && <p className="hint">Showing {shown.length} of {plural(people.length, 'person', 'people')}.</p>}
                {adding && <AddPeople people={people} onAdded={setAdded} onClose={() => setAdding(false)} />}
              </>
            )
          }}
        </Load>
        <details className="rounded-lg border border-line p-4">
          <summary className="font-semibold">What each role can do</summary>
          <dl className="mt-3 space-y-2 text-sm">
            {ROLE_ABOUT.map(([r, about]) => <div key={r} className="grid gap-1 sm:grid-cols-[12rem_1fr]"><dt className="font-semibold">{roleLabel(r)}</dt><dd>{about}</dd></div>)}
          </dl>
          <p className="hint mt-3">Platform operations is a support account, not a trip role. It sees system health, never names, notes, travel or amounts.</p>
        </details>
      </Section>
      {manager && <Invitations />}
      {can('audit:view') && <History />}
      {editing && <EditPerson person={editing} onClose={() => setEditing(null)} />}
    </div>
  )
}
