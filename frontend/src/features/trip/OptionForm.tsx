import { useState } from 'react'

import { api, useAction, useApi } from '../../lib/api'
import { money, optional, text } from '../../lib/format'
import { Badge, Check, Dialog, Form, Input, Load, Notice, Problem, Select, Submit, TextArea } from '../../ui'
import { LateChange } from './LateChange'
import { KINDS, lateFields } from './setup'
import { useTrip } from './TripLayout'
import type { Decision, Option } from './types'
import { Photo } from '../../ui/Photo'
import { coverFor } from '../../ui/photos'

export function OptionForm({ decision, option, onClose }: { decision: Decision; option?: Option; onClose: () => void }) {
  const { base, id, can, trip } = useTrip()
  const [basis, setBasis] = useState(option?.price_basis ?? 'per_person')
  const save = useAction((d: FormData) => {
    const number = (k: string) => (text(d, k) ? Number(text(d, k)) : null)
    const body = {
      title: text(d, 'title'), kind: text(d, 'kind'), source_name: text(d, 'source_name'), source_url: optional(d, 'source_url'),
      price_basis: basis, price_amount: basis === 'unknown' ? null : text(d, 'price_amount'), price_is_estimate: d.has('price_is_estimate'),
      start_date: optional(d, 'start_date'), end_date: optional(d, 'end_date'), golf_rounds: number('golf_rounds'), lodging: optional(d, 'lodging'),
      travel_minutes: text(d, 'travel_hours') ? Math.round(Number(text(d, 'travel_hours')) * 60) : null,
      inclusions: optional(d, 'inclusions'), exclusions: optional(d, 'exclusions'), cancellation: optional(d, 'cancellation'),
      loyalty_benefits: optional(d, 'loyalty_benefits'),
      // A calendar date: noon UTC reads as the same day wherever it is opened.
      expires_at: text(d, 'expires_at') ? `${text(d, 'expires_at')}T12:00:00Z` : null,
      // Editing something else must not drop or rename the files already attached.
      attachments: text(d, 'attachment') === (option?.attachments[0]?.url ?? '') ? (option?.attachments ?? [])
        : text(d, 'attachment') ? [{ label: 'Details', url: text(d, 'attachment') }, ...(option?.attachments.slice(1) ?? [])] : (option?.attachments.slice(1) ?? []), ...lateFields(d),
    }
    return option ? api.post(`/api/decisions/${decision.id}/options/${option.id}:revise`, body)
      : api.post(`${base}/decision-options`, { ...body, decision_id: decision.id })
  }, id, onClose)
  const o = option
  return (
    <Dialog title={o ? `Update ${o.title}` : 'Add an option'} onClose={onClose} wide>
      <Form onSubmit={(d) => save.mutate(d)}>
        <div className="grid gap-5 sm:grid-cols-2">
          <Input label="Name" name="title" maxLength={200} required minLength={2} defaultValue={o?.title} />
          <Select label="Type" name="kind" options={KINDS} defaultValue={o?.kind ?? decision.category} />
          <Input label="Where this came from" name="source_name" maxLength={200} required minLength={2} defaultValue={o?.source_name} placeholder="Resort quote, website, a friend" />
          <Input label="Link" name="source_url" type="url" defaultValue={o?.source_url ?? ''} />
          <Select label="Price is" value={basis} onChange={(e) => setBasis(e.target.value)} options={[['per_person', 'Per person'], ['group', 'For the whole group'], ['unknown', 'Not known yet']]} />
          {basis !== 'unknown' && <Input label={`Price (${trip?.currency ?? 'USD'})`} name="price_amount" type="number" min={0} step="0.01" required inputMode="decimal" defaultValue={o?.price_amount ?? ''} />}
        </div>
        {basis !== 'unknown' && <Check label="This price is an estimate" name="price_is_estimate" defaultChecked={o?.per_person_is_estimate ?? true} />}
        <details className="rounded-lg border border-line p-4" open={Boolean(o)}>
          <summary className="font-semibold">Dates, golf, lodging and terms</summary>
          <p className="hint mt-2">Anything left blank is shown to the group as unknown.</p>
          <div className="mt-4 grid gap-5 sm:grid-cols-2">
            <Input label="First day" name="start_date" type="date" defaultValue={o?.start_date ?? ''} />
            <Input label="Last day" name="end_date" type="date" defaultValue={o?.end_date ?? ''} />
            <Input label="Rounds included" name="golf_rounds" type="number" min={0} max={30} defaultValue={o?.golf_rounds ?? ''} />
            <Input label="Travel time in hours" name="travel_hours" type="number" min={0} step="0.25" defaultValue={o?.travel_minutes ? o.travel_minutes / 60 : ''} />
            <Input label="Lodging" name="lodging" maxLength={300} defaultValue={o?.lodging ?? ''} />
            <Input label="Offer expires" name="expires_at" type="date" defaultValue={o?.expires_at?.slice(0, 10) ?? ''} />
            <TextArea label="Included" name="inclusions" maxLength={2000} defaultValue={o?.inclusions ?? ''} />
            <TextArea label="Not included" name="exclusions" maxLength={2000} defaultValue={o?.exclusions ?? ''} />
            <TextArea label="Cancellation terms" name="cancellation" maxLength={500} defaultValue={o?.cancellation ?? ''} />
            <TextArea label="Loyalty benefits" name="loyalty_benefits" maxLength={500} defaultValue={o?.loyalty_benefits ?? ''} />
            <Input label="Attachment link" name="attachment" type="url" defaultValue={o?.attachments[0]?.url ?? ''} />
          </div>
        </details>
        {decision.status === 'open' && can('decision:create') && <LateChange />}
        <Submit action={save}>{o ? 'Save changes' : 'Add option'}</Submit>
      </Form>
    </Dialog>
  )
}

interface Offer { ref: string; title: string; price_amount: string; golf_rounds: number; lodging: string; inclusions: string; exclusions: string; cancellation: string; loyalty_benefits: string | null }

export function Offers({ decision, onClose }: { decision: Decision; onClose: () => void }) {
  const { base, id, can } = useTrip()
  const offers = useApi<{ source: string; is_mock: boolean; offers: Offer[] }>(`${base}/golftrip-offers`, id)
  const [picked, setPicked] = useState<Offer | null>(null)
  // Once people can vote, adding a package needs the same choice about their votes as any other new option.
  const voting = decision.status === 'open'
  const mayAdd = decision.status === 'draft' ? decision.can.add_option : voting && can('decision:create')
  const add = useAction(({ ref, extra }: { ref: string; extra?: object }) => api.post(`${base}/golftrip-offers/${ref}:add`, { decision_id: decision.id, ...extra }), id, onClose)
  const added = new Set(decision.options.filter((x) => !x.withdrawn_reason).map((x) => x.title))
  const interest = useAction((ref: string) => api.post(`${base}/golftrip-offers/${ref}:interested`), id)
  return (
    <Dialog title="Golf Packages" onClose={onClose} wide>
      <Load query={offers}>
        {(data) => (
          <>
            {data.is_mock && <Notice tone="warn" title="Sample data">These packages are made up to show how golf packages will work. This is a mock integration, not a live supplier. None can be booked.</Notice>}
            <p className="hint">Photographs are illustrations of golf scenery, not of the places offered.</p>
            <ul className="stagger grid gap-5 md:grid-cols-2">
              {data.offers.map((o) => (
                <li key={o.ref} className="group lift flex flex-col overflow-hidden rounded-2xl border border-line bg-paper shadow-card">
                  <div className="relative h-32 overflow-hidden bg-navy-2">
                    <Photo scene={coverFor(o.ref, `${o.title} ${o.lodging ?? ''}`)} sizes="(min-width: 768px) 360px, 100vw" className="transition-transform duration-700 group-hover:scale-110" />
                    <span className="absolute left-3 top-3"><Badge tone="warn">Sample package</Badge></span>
                  </div>
                  <div className="flex flex-1 flex-col gap-3 p-4">
                    <h3 className="text-xl">{o.title}</h3>
                    <p className="money rounded-xl bg-canvas px-3 py-2 font-display text-2xl">{money(o.price_amount)} <span className="hint font-sans">per person</span></p>
                  <dl className="space-y-1 text-sm">
                    {([['Golf', `${o.golf_rounds} rounds`], ['Lodging', o.lodging], ['Included', o.inclusions], ['Not included', o.exclusions], ['Cancellation', o.cancellation], ['Loyalty', o.loyalty_benefits]] as const)
                      .filter(([, v]) => v).map(([k, v]) => <div key={k} className="grid grid-cols-[7rem_1fr] gap-2"><dt className="text-ink-3">{k}</dt><dd>{v}</dd></div>)}
                  </dl>
                  <div className="mt-auto flex flex-wrap gap-3 pt-1">
                    {mayAdd && (added.has(o.title) ? <Badge tone="good">Added to this vote</Badge>
                      : <button type="button" className="btn-quiet" disabled={add.isPending} onClick={() => (voting ? setPicked(o) : add.mutate({ ref: o.ref }))}>Add to this vote</button>)}
                    <button type="button" className="btn-quiet" disabled={interest.isPending} onClick={() => interest.mutate(o.ref)}>I am interested</button>
                  </div>
                  </div>
                </li>
              ))}
            </ul>
            {picked && (
              <Form onSubmit={(d) => add.mutate({ ref: picked.ref, extra: lateFields(d) })}>
                <h3 className="text-xl">Add {picked.title}</h3>
                <LateChange />
                <Submit action={add}>Add package and notify the group</Submit>
              </Form>
            )}
            <Problem error={interest.error ?? (picked ? null : add.error)} />
            {interest.isSuccess && <Notice tone="good">GolfTrip Connect can see that you are interested. Withdraw this any time in your preferences.</Notice>}
          </>
        )}
      </Load>
    </Dialog>
  )
}
