import { useRef, useState } from 'react'
import { BedDouble, CalendarDays, Car, Clock, Flag, MapPin, Plane, PlaneLanding, PlaneTakeoff, Sparkles, UtensilsCrossed, Users } from 'lucide-react'

import { api, useAction, useApi } from '../../lib/api'
import { moment, myZone, plural, words, zonedToIso, optional, text } from '../../lib/format'
import { Badge, Check, Dialog, Empty, Form, Input, Load, Notice, Problem, Section, Select, Submit, TextArea } from '../../ui'
import Documents from './Documents'
import SavedPreferences from '../account/SavedPreferences'
import ResourceForm from './ResourceForm'
import { useTrip } from './TripLayout'
import { Avatar, IconChip, Meter } from '../../ui/kit'
import type { ItineraryItem, Leg, Person, Resource, Travel } from './types'

const ITEM_KINDS = [['round', 'Golf round'], ['lodging', 'Lodging'], ['meal', 'Meal'], ['travel', 'Travel'], ['activity', 'Activity'], ['other', 'Other']] as const
const ICONS: Record<string, typeof Flag> = { round: Flag, lodging: BedDouble, meal: UtensilsCrossed, travel: Plane, activity: Sparkles }
const DOTS: Record<string, string> = { round: 'bg-good text-canvas', lodging: 'bg-navy text-gold-light', meal: 'bg-gold text-canvas', travel: 'bg-navy-2 text-canvas', activity: 'bg-gold-light text-navy' }
const calendar = (date: string, part: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('en-US', { ...part, timeZone: 'UTC' }).format(new Date(date))
const ZONES = Intl.supportedValuesOf('timeZone')
const TRAVELLERS = new Set(['guest', 'spectator'])

const localIn = (iso: string, zone: string) => new Date(iso).toLocaleString('sv-SE', { timeZone: zone }).replace(' ', 'T').slice(0, 16)

function PeoplePicker({ people, picked, onChange }: { people: Person[]; picked: Set<string>; onChange: (next: Set<string>) => void }) {
  return (
    <div className="grid sm:grid-cols-2">
      {people.map((p) => <Check key={p.participant_id} label={p.name} checked={picked.has(p.participant_id)} onChange={() => { const next = new Set(picked); if (!next.delete(p.participant_id)) next.add(p.participant_id); onChange(next) }} />)}
    </div>
  )
}

function ItemForm({ item, people, onClose }: { item?: ItineraryItem; people: Person[]; onClose: () => void }) {
  const { base, id } = useTrip()
  const [some, setSome] = useState(Boolean(item?.participant_ids.length))
  const [picked, setPicked] = useState(new Set(item?.participant_ids))
  const save = useAction((d: FormData) => {
    const zone = text(d, 'time_zone')
    const body = {
      kind: text(d, 'kind'), title: text(d, 'title'), location: optional(d, 'location'), time_zone: zone, notes: optional(d, 'notes'),
      starts_at: zonedToIso(text(d, 'starts_at'), zone), ends_at: text(d, 'ends_at') ? zonedToIso(text(d, 'ends_at'), zone) : null,
      participant_ids: some ? [...picked] : [],
    }
    return item ? api.put(`/api/itinerary/${item.id}`, { ...body, version: item.version }) : api.post(`${base}/itinerary`, body)
  }, id, onClose)
  const cancel = useAction((d: FormData) => api.post(`/api/itinerary/${item?.id}:cancel`, { reason: text(d, 'reason') }), id, onClose)
  return (
    <Dialog title={item ? 'Change the plan' : 'Add to the plan'} onClose={onClose}>
      <Form onSubmit={(d) => save.mutate(d)}>
        <Select label="Type" name="kind" options={ITEM_KINDS} defaultValue={item?.kind} />
        <Input label="Title" name="title" maxLength={200} required minLength={2} defaultValue={item?.title} />
        <Input label="Place" name="location" maxLength={300} defaultValue={item?.location ?? ''} />
        <div className="grid gap-5 sm:grid-cols-2">
          <Input label="Starts" name="starts_at" type="datetime-local" required defaultValue={item?.local_start} />
          <Input label="Ends" name="ends_at" type="datetime-local" defaultValue={item?.local_end ?? ''} />
        </div>
        <Select label="Local time zone" name="time_zone" defaultValue={item?.time_zone ?? myZone} options={ZONES.map((z) => [z, z.replaceAll('_', ' ')] as const)} />
        <TextArea label="Notes" name="notes" maxLength={2000} defaultValue={item?.notes ?? ''} />
        <Check label="Only for some golfers" checked={some} onChange={(e) => setSome(e.target.checked)} />
        {some && <PeoplePicker people={people} picked={picked} onChange={setPicked} />}
        <Submit action={save} disabled={some && picked.size === 0}>{item ? 'Save and notify' : 'Add and notify'}</Submit>
      </Form>
      {item && <div className="border-t border-line pt-5"><Form onSubmit={(d) => cancel.mutate(d)}><Input label="Cancel this item because" name="reason" maxLength={500} required minLength={3} /><Problem error={cancel.error} /><button className="btn-danger" disabled={cancel.isPending}>Cancel item</button></Form></div>}
    </Dialog>
  )
}

function ItemHistory({ item, onClose }: { item: ItineraryItem; onClose: () => void }) {
  const { id } = useTrip()
  const history = useApi<{ version: number; by: string; at: string; changes: Record<string, { from: string | null; to: string | null } | boolean> }[]>(`/api/itinerary/${item.id}/history`, id)
  return (
    <Dialog title={`Changes to ${item.title}`} onClose={onClose}>
      <Load query={history}>
        {(rows) => <ol className="space-y-4">{rows.map((r) => (
          <li key={r.version} className="border-l-2 border-gold pl-4 text-sm"><p className="font-semibold">{r.by}, {moment(r.at)}</p>
            {Object.entries(r.changes).map(([field, c]) => <p key={field}>{typeof c === 'boolean' ? 'Added to the plan' : field === 'cancelled' ? 'Cancelled' : field === 'participant_ids' ? 'Changed who it is for' : `${words(field)}: ${c.from ?? 'empty'} to ${c.to ?? 'empty'}`}</p>)}</li>
        ))}</ol>}
      </Load>
    </Dialog>
  )
}

function Itinerary({ people }: { people: Person[] }) {
  const { base, id, can } = useTrip()
  const items = useApi<ItineraryItem[]>(`${base}/itinerary`, id)
  const [open, setOpen] = useState<null | 'new' | { edit: ItineraryItem } | { history: ItineraryItem }>(null)
  const manage = can('itinerary:manage')
  return (
    <Section icon={CalendarDays} title="Itinerary" note="Times are local to each place." action={manage && <button type="button" className="btn" onClick={() => setOpen('new')}>Add to the plan</button>}>
      <Load query={items}>
        {(list) => {
          if (!list.length) return <Empty title="No plans yet">Tee times, dinners and check-in will show here.</Empty>
          const days = Map.groupBy(list, (i) => i.local_start.slice(0, 10))
          return (
            <div className="space-y-8">
              {[...days].map(([date, rows]) => (
                <div key={date} className="grid gap-3 md:grid-cols-[9rem_1fr] md:gap-6">
                  <div className="flex items-center gap-3 md:flex-col md:items-stretch md:gap-0 md:self-start md:overflow-hidden md:rounded-2xl md:border md:border-line md:bg-paper md:text-center md:shadow-card">
                    <p aria-hidden className="rounded-lg bg-navy px-3 py-1 text-xs font-semibold uppercase tracking-[0.12em] text-gold-light md:rounded-none md:py-2">{calendar(date, { month: 'short' })}</p>
                    <p aria-hidden className="font-display text-3xl md:pt-2 md:text-5xl">{calendar(date, { day: 'numeric' })}</p>
                    <h3 className="text-base md:px-2 md:pb-3 md:text-sm"><span className="font-sans font-semibold text-ink-3">{calendar(date, { weekday: 'long', month: 'short', day: 'numeric' })}</span></h3>
                  </div>
                  <ol className="relative space-y-4 before:absolute before:bottom-4 before:left-[1.35rem] before:top-4 before:w-0.5 before:bg-gradient-to-b before:from-gold-light before:to-line">
                    {rows.map((i) => {
                      const Icon = ICONS[i.kind] ?? CalendarDays
                      return (
                        <li key={i.id} className="relative flex gap-4">
                          <span aria-hidden className={`relative z-10 mt-3 grid size-11 shrink-0 place-items-center rounded-full ring-4 ring-canvas ${DOTS[i.kind] ?? 'bg-stone text-ink'}`}><Icon size={19} /></span>
                          <div className={`card min-w-0 flex-1 !p-4 transition-shadow hover:shadow-lift ${i.cancelled ? 'opacity-70' : ''}`}>
                            <p className={`font-display text-xl ${i.cancelled ? 'line-through' : ''}`}>{i.title} {i.cancelled && <Badge tone="danger">Cancelled</Badge>}</p>
                            <p className="hint mt-1 flex flex-wrap gap-x-4 gap-y-1">
                              <span className="flex items-center gap-1.5 font-semibold text-ink"><Clock size={14} aria-hidden className="text-gold" />{moment(i.starts_at, i.time_zone).split(', ').slice(-1)}</span>
                              {i.location && <span className="flex items-center gap-1.5"><MapPin size={14} aria-hidden className="text-gold" />{i.location}</span>}
                              {i.participant_ids.length > 0 && <span className="flex items-center gap-1.5"><Users size={14} aria-hidden className="text-gold" />For {plural(i.participant_ids.length, 'golfer')}</span>}
                            </p>
                            {i.notes && <p className="mt-2 whitespace-pre-line text-sm">{i.notes}</p>}
                            <div className="flex gap-4 text-sm">
                              {i.version > 1 && <button type="button" className="link min-h-11" onClick={() => setOpen({ history: i })}>See changes<span className="sr-only"> to {i.title}</span></button>}
                              {manage && !i.cancelled && <button type="button" className="link min-h-11" onClick={() => setOpen({ edit: i })}>Change<span className="sr-only"> {i.title}</span></button>}
                            </div>
                          </div>
                        </li>
                      )
                    })}
                  </ol>
                </div>
              ))}
            </div>
          )
        }}
      </Load>
      {open === 'new' && <ItemForm people={people} onClose={() => setOpen(null)} />}
      {open !== null && typeof open === 'object' && ('edit' in open ? <ItemForm item={open.edit} people={people} onClose={() => setOpen(null)} /> : <ItemHistory item={open.history} onClose={() => setOpen(null)} />)}
    </Section>
  )
}

function AssignDialog({ resource, people, onClose }: { resource: Resource; people: Person[]; onClose: () => void }) {
  const { id } = useTrip()
  const [picked, setPicked] = useState(new Set(resource.people?.map((p) => p.participant_id)))
  const [nights, setNights] = useState<Record<string, string>>(Object.fromEntries(resource.people?.map((p) => [p.participant_id, p.nights ? String(p.nights) : '']) ?? []))
  const save = useAction(() => api.put(`/api/resources/${resource.id}/assignments`, { assignments: [...picked].map((participant_id) => ({ participant_id, nights: Number(nights[participant_id]) || null })) }), id, onClose)
  const remove = useAction(() => api.del(`/api/resources/${resource.id}`), id, onClose)
  return (
    <Dialog title={`${resource.name}, ${resource.place}`} onClose={onClose}>
      <Form onSubmit={() => save.mutate()}>
        <p className={picked.size > resource.capacity ? 'font-semibold text-danger' : 'hint'}>{picked.size} of {plural(resource.capacity, 'place')} taken</p>
        <PeoplePicker people={people.filter((p) => p.rsvp_status !== 'declined')} picked={picked} onChange={setPicked} />
        {resource.kind === 'room' && picked.size > 0 && <details><summary className="font-semibold">Someone staying fewer nights?</summary><div className="mt-3 grid gap-3 sm:grid-cols-2">{people.filter((p) => picked.has(p.participant_id)).map((p) => <Input key={p.participant_id} label={`${p.name}, nights`} type="number" min={1} max={60} placeholder="Whole trip" value={nights[p.participant_id] ?? ''} onChange={(e) => setNights({ ...nights, [p.participant_id]: e.target.value })} />)}</div></details>}
        <Submit action={save} disabled={picked.size > resource.capacity}>Save</Submit>
      </Form>
      {picked.size === 0 && resource.occupied === 0 && <><Problem error={remove.error} /><button type="button" className="btn-danger" onClick={() => remove.mutate()}>Remove this {resource.kind}</button></>}
    </Dialog>
  )
}

function Rooms({ people }: { people: Person[] }) {
  const { base, id, can } = useTrip()
  const resources = useApi<Resource[]>(`${base}/resources`, id)
  const [open, setOpen] = useState<null | 'room' | 'ride' | Resource>(null)
  const [fixing, setFixing] = useState<Resource | null>(null)
  const manage = can('room_assignment:manage')
  return (
    <Section icon={BedDouble} title="Rooms and rides" action={manage && <div className="flex gap-3"><button type="button" className="btn-quiet" onClick={() => setOpen('room')}>Add a room</button><button type="button" className="btn-quiet" onClick={() => setOpen('ride')}>Add a ride</button></div>}>
      <Load query={resources}>
        {(list) => list.length === 0 ? <Empty title="No rooms or rides yet" /> : (
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {list.map((r) => (
              <li key={r.id} className={`card flex flex-col gap-4 transition-shadow hover:shadow-lift ${r.mine ? '!border-2 !border-gold' : ''}`}>
                <div className="flex items-start gap-3"><IconChip icon={r.kind === 'room' ? BedDouble : Car} tone={r.kind === 'room' ? 'navy' : 'gold'} />
                  <div className="min-w-0"><h3 className="text-xl">{r.name}</h3><p className="hint">{[r.place, r.room_type && words(r.room_type), r.beds, r.departs_at && moment(r.departs_at)].filter(Boolean).join(', ')}</p></div></div>
                {r.needs_correction && <p><Badge tone="warn">Room number needs correcting</Badge></p>}
                <Meter value={r.occupied} max={r.capacity} tone={r.occupied >= r.capacity ? 'good' : 'gold'} />
                {r.people?.length ? (
                  <ul aria-hidden className="flex flex-wrap gap-2">{r.people.map((p) => <li key={p.participant_id} className="flex items-center rounded-full bg-canvas p-1"><Avatar name={p.name} size="sm" /></li>)}</ul>
                ) : null}
                <p className="text-sm">{r.people ? r.people.map((p) => p.name).join(', ') || 'Empty' : `${r.occupied} of ${r.capacity} taken`}</p>
                <div className="mt-auto flex items-center justify-between gap-2 border-t border-line pt-3">{r.mine ? <Badge tone="gold">Yours</Badge> : <span className="hint">{r.capacity - r.occupied} free</span>}
                  {manage && <span className="flex gap-2">
                    {r.kind === 'room' && <button type="button" className="btn-quiet" onClick={() => setFixing(r)}>Edit<span className="sr-only"> {r.name}</span></button>}
                    <button type="button" className="btn-quiet" onClick={() => setOpen(r)}>Assign<span className="sr-only"> {r.name}</span></button></span>}</div>
              </li>
            ))}
          </ul>
        )}
      </Load>
      {(open === 'room' || open === 'ride') && <ResourceForm kind={open} others={resources.data ?? []} onClose={() => setOpen(null)} />}
      {fixing && <ResourceForm kind="room" room={fixing} others={resources.data ?? []} onClose={() => setFixing(null)} />}
      {open !== null && typeof open === 'object' && <AssignDialog resource={open} people={people} onClose={() => setOpen(null)} />}
    </Section>
  )
}

/** Read first: once something is saved, the form opens only when the golfer asks to change it. */
function MyTravel({ saved }: { saved: Travel }) {
  const [editing, setEditing] = useState(false)
  const [done, setDone] = useState(false)
  if (saved.updated_at && !editing) {
    return <TravelSummary saved={saved} done={done} onEdit={() => { setDone(false); setEditing(true) }} />
  }
  return <TravelForm saved={saved} onCancel={editing ? () => setEditing(false) : undefined} onSaved={() => { setDone(true); setEditing(false) }} />
}

function TravelSummary({ saved, done, onEdit }: { saved: Travel; done: boolean; onEdit: () => void }) {
  const journey = (title: string, l: Leg | null) => (
    <div className="rounded-xl border border-dashed border-line-strong bg-canvas p-4">
      <h3 className="flex items-center gap-2 text-xl">{title === 'Arriving' ? <PlaneLanding size={19} aria-hidden className="text-gold" /> : <PlaneTakeoff size={19} aria-hidden className="text-gold" />}{title}</h3>
      {l ? (
        <dl className="mt-2 space-y-2">
          {([['When, in your time zone', moment(l.at, myZone)], ['How', words(l.mode)], ['Airport or place', l.place], ['Flight number or detail', l.detail || 'None']] as const)
            .map(([k, v]) => <div key={k}><dt className="hint">{k}</dt><dd className="break-words font-semibold">{v}</dd></div>)}
        </dl>
      ) : <p className="hint mt-2">Not added</p>}
    </div>
  )
  return (
    <section className="card space-y-5" aria-label="My saved travel">
      {done && <Notice tone="good">Travel details saved.</Notice>}
      <div className="grid gap-6 sm:grid-cols-2">{journey('Arriving', saved.arrival)}{journey('Leaving', saved.departure)}</div>
      <dl className="grid gap-4 border-t border-line pt-4 sm:grid-cols-2">
        {([['Room request', saved.room_request], ['Ride request', saved.ride_request]] as const)
          .map(([k, v]) => <div key={k}><dt className="hint">{k}</dt><dd className="whitespace-pre-wrap break-words font-semibold">{v || 'None'}</dd></div>)}
      </dl>
      <button type="button" className="btn-quiet" autoFocus={done} onClick={onEdit}>Edit travel details</button>
    </section>
  )
}

function TravelForm({ saved, onCancel, onSaved }: { saved: Travel; onCancel?: () => void; onSaved: () => void }) {
  const room = useRef<HTMLDivElement>(null)
  const { base, id } = useTrip()
  const leg = (d: FormData, k: string) => text(d, `${k}-at`) && { mode: text(d, `${k}-mode`), at: zonedToIso(text(d, `${k}-at`), myZone), place: text(d, `${k}-place`), detail: optional(d, `${k}-detail`) }
  const save = useAction((d: FormData) => api.put(`${base}/travel/me`, { arrival: leg(d, 'a') || null, departure: leg(d, 'd') || null, room_request: optional(d, 'room'), ride_request: optional(d, 'ride') }), id, onSaved)
  const fields = (k: string, title: string, l: Leg | null) => (
    <fieldset className="grid gap-4 sm:grid-cols-2">
      <legend className="mb-2 font-semibold">{title}</legend>
      <Select label="How" name={`${k}-mode`} defaultValue={l?.mode ?? 'flight'} options={[['flight', 'Flight'], ['drive', 'Drive'], ['train', 'Train'], ['other', 'Other']]} />
      <Input label="When, in your time zone" name={`${k}-at`} type="datetime-local" defaultValue={l ? localIn(l.at, myZone) : ''} />
      <Input label="Airport or place" name={`${k}-place`} maxLength={200} defaultValue={l?.place ?? ''} />
      <Input label="Flight number or detail" name={`${k}-detail`} maxLength={200} defaultValue={l?.detail ?? ''} />
    </fieldset>
  )
  return (
    <div className="card">
      <Form onSubmit={(d) => save.mutate(d)}>
        {fields('a', 'Arriving', saved.arrival)}
        {fields('d', 'Leaving', saved.departure)}
        <SavedPreferences only={['room', 'travel', 'home_airport', 'other']} onUse={(line) => {
          const field = room.current?.querySelector<HTMLTextAreaElement>(`[name=${line.startsWith('Room') ? 'room' : 'ride'}]`)
          if (field && !field.value.includes(line)) field.value += (field.value && '\n') + line
        }} />
        <div ref={room} className="grid gap-4 sm:grid-cols-2"><TextArea label="Room request" name="room" maxLength={500} defaultValue={saved.room_request ?? ''} /><TextArea label="Ride request" name="ride" maxLength={500} defaultValue={saved.ride_request ?? ''} /></div>
        <div className="flex flex-wrap items-end gap-3">
          <Submit action={save}>Save my travel</Submit>
          {onCancel && <button type="button" className="btn-quiet" disabled={save.isPending} onClick={onCancel}>Cancel</button>}
        </div>
      </Form>
    </div>
  )
}

function EveryonesTravel() {
  const { base, id } = useTrip()
  const all = useApi<(Travel & { participant_id: string; name: string })[]>(`${base}/travel`, id)
  const show = (l: Leg | null) => (l ? `${moment(l.at)}, ${l.place}${l.detail ? ` (${l.detail})` : ''}` : 'Not added')
  return (
    <Section icon={Users} title="Everyone's travel" note="Only organizers see this.">
      <Load query={all}>
        {(rows) => (
          <div className="card overflow-x-auto !p-0" tabIndex={0} role="region" aria-label="Everyone's travel">
            <table className="w-full min-w-[44rem] text-left text-sm">
              <thead className="border-b border-line text-ink-3"><tr>{['Golfer', 'Arriving', 'Leaving', 'Requests'].map((h) => <th key={h} scope="col" className="px-5 py-3 font-semibold">{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-line">{rows.map((r) => <tr key={r.participant_id}><th scope="row" className="px-5 py-3 font-semibold"><span className="flex items-center gap-3"><Avatar name={r.name} size="sm" />{r.name}</span></th><td className="px-5 py-3">{show(r.arrival)}</td><td className="px-5 py-3">{show(r.departure)}</td><td className="px-5 py-3">{[r.room_request, r.ride_request].filter(Boolean).join('; ')}</td></tr>)}</tbody>
            </table>
          </div>
        )}
      </Load>
    </Section>
  )
}

export default function PlanTab() {
  const { base, id, can } = useTrip()
  const roster = useApi<Person[]>(`${base}/roster`, id)
  const travel = useApi<Travel>(`${base}/travel/me`, id)
  const people = (roster.data ?? []).filter((p) => !TRAVELLERS.has(p.role))
  return (
    <div className="space-y-12">
      <Itinerary people={people} />
      <Rooms people={people} />
      <Documents />
      <Section icon={Plane} title="My travel" note="Only you and the organizers can see this."><Load query={travel}>{(t) => <MyTravel key={id} saved={t} />}</Load></Section>
      {can('itinerary:manage') && <EveryonesTravel />}
    </div>
  )
}
