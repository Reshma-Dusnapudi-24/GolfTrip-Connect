import { useState } from 'react'

import { api, useAction, useApi } from '../../lib/api'
import { day, money, optional } from '../../lib/format'
import { Badge, Dialog, Form, Input, Load, Problem, Section, Submit } from '../../ui'

export interface Assumptions {
  budget_per_person: string | null; trip_character: string | null; destination: string | null; start_date: string | null; end_date: string | null
  proposed_origins: string | null; currency: string; states: Record<'destination' | 'dates' | 'budget' | 'character' | 'origins', 'undecided' | 'proposed' | 'confirmed'>
  my_origin: string | null; origins: { origin: string; count: number }[] | null; missing: string[]; can_edit: boolean
}

/** Suggestions only: any wording is accepted. */
const CHARACTERS = ['Social and recreational', 'Competitive', 'Luxury and premium', 'Budget-friendly', 'Mixed social and competitive']

export function CharacterInput({ defaultValue, value, onChange }: { defaultValue?: string; value?: string; onChange?: (v: string) => void }) {
  return (
    <>
      <Input label="Trip character" name="character" maxLength={200} list="trip-characters" defaultValue={defaultValue} value={value}
        onChange={onChange && ((e) => onChange(e.target.value))} placeholder="Choose one or describe your own" />
      <datalist id="trip-characters">{CHARACTERS.map((c) => <option key={c} value={c} />)}</datalist>
    </>
  )
}

const TONE = { undecided: 'warn', proposed: 'plain', confirmed: 'good' } as const

/** What the trip is assumed to be, and what is still undecided. */
export default function AssumptionsCard({ tripId }: { tripId: string }) {
  const base = `/api/trips/${tripId}`
  const query = useApi<Assumptions>(`${base}/assumptions`, tripId)
  const [editing, setEditing] = useState(false)
  const save = useAction((d: FormData) => api.put(`${base}/assumptions`, {
    budget_per_person: optional(d, 'budget'), trip_character: optional(d, 'character'), proposed_origins: optional(d, 'origins'),
  }), tripId, () => setEditing(false))
  const [moving, setMoving] = useState(false)
  const origin = useAction((d: FormData) => api.put(`${base}/origin/me`, { origin: optional(d, 'origin') }), tripId, () => setMoving(false))
  return (
    <Load query={query}>
      {(a) => (
        <Section title="Trip assumptions" note="Proposals to plan around. A budget here is not a cost and nobody owes it."
          action={a.can_edit && <button type="button" className="btn-quiet" onClick={() => setEditing(true)}>Edit assumptions</button>}>
          <div className="card space-y-5">
            <dl className="grid gap-4 sm:grid-cols-2">
              {([['Destination', a.destination, a.states.destination],
                ['Dates', a.start_date && a.end_date && `${day(a.start_date)} to ${day(a.end_date)}`, a.states.dates],
                ['Proposed budget per golfer', a.budget_per_person && money(a.budget_per_person, a.currency), a.states.budget],
                ['Trip character', a.trip_character, a.states.character],
                ['Expected starting cities', a.proposed_origins, a.states.origins]] as const).map(([label, value, state]) => (
                <div key={label}><dt className="hint">{label}</dt>
                  <dd className="flex flex-wrap items-center gap-2 break-words font-semibold">{value && <span>{value}</span>}<Badge tone={TONE[state]}>{state === 'undecided' ? 'Undecided' : state === 'confirmed' ? 'Confirmed' : 'Proposed'}</Badge></dd></div>))}
            </dl>
            {a.origins && a.origins.length > 0 && <p className="text-sm"><span className="font-semibold">Golfers travelling from:</span> {a.origins.map((o) => `${o.origin} (${o.count})`).join(', ')}</p>}
            {a.missing.length > 0 && <p className="text-sm text-warn"><span className="font-semibold">Still missing:</span> {a.missing.join(', ')}</p>}
            {a.my_origin && !moving ? (
              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p><span className="hint block">Where I will travel from</span><span className="break-words font-semibold">{a.my_origin}</span></p>
                  <button type="button" className="btn-quiet" onClick={() => { origin.reset(); setMoving(true) }}>Change starting city</button>
                </div>
                {origin.isSuccess && <p role="status" className="text-sm text-good">Starting point saved.</p>}
              </div>
            ) : (
              <Form onSubmit={(d) => origin.mutate(d)}>
                <div className="flex flex-wrap items-end gap-3">
                  <div className="min-w-0 flex-1 basis-56"><Input label="Where I will travel from" name="origin" maxLength={120} autoFocus={moving} defaultValue={a.my_origin ?? ''} hint="Only you and the organizers see your name against it." /></div>
                  <button type="submit" className="btn-quiet" disabled={origin.isPending}>Save</button>
                  {moving && <button type="button" className="btn-quiet" disabled={origin.isPending} onClick={() => { origin.reset(); setMoving(false) }}>Cancel</button>}
                </div>
                <Problem error={origin.error} />
              </Form>
            )}
          </div>
          {editing && <Dialog title="Trip assumptions" onClose={() => setEditing(false)}><Form onSubmit={(d) => save.mutate(d)}>
            <Input label={`Proposed budget per golfer (${a.currency})`} name="budget" type="number" min={0} max={1000000} step="0.01" inputMode="decimal" defaultValue={a.budget_per_person ?? ''} />
            <CharacterInput defaultValue={a.trip_character ?? ''} />
            <Input label="Expected starting cities" name="origins" maxLength={300} defaultValue={a.proposed_origins ?? ''} placeholder="Hyderabad, Bangalore, Mumbai" />
            <p className="hint">Leave anything blank to keep it undecided.</p>
            <Submit action={save}>Save assumptions</Submit>
          </Form></Dialog>}
        </Section>
      )}
    </Load>
  )
}
