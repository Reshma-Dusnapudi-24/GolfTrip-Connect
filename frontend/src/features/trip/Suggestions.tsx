import { useState } from 'react'

import { api, useAction } from '../../lib/api'
import { money, myZone, optional, text } from '../../lib/format'
import { Badge, Dialog, Form, Input, Section, Submit, TextArea } from '../../ui'
import { LateChange } from './LateChange'
import { lateFields } from './setup'
import { useTrip } from './TripLayout'
import type { Decision, Suggestion } from './types'

/** While voting is open a golfer can propose an option; it joins the ballot only when a planner approves it. */
export default function Suggestions({ decision }: { decision: Decision }) {
  const { id, can } = useTrip()
  const [dialog, setDialog] = useState<null | 'new' | { approve: Suggestion } | { decline: Suggestion }>(null)
  const close = () => setDialog(null)
  const send = useAction((d: FormData) => api.post(`/api/decisions/${decision.id}/suggestions`, {
    title: text(d, 'title'), kind: decision.category, source_name: text(d, 'source_name'), source_url: optional(d, 'source_url'),
    price_amount: optional(d, 'price_amount'), price_basis: text(d, 'price_amount') ? 'per_person' : 'unknown',
    inclusions: optional(d, 'inclusions'),
  }), id, close)
  const approve = useAction(({ sid, form }: { sid: string; form: FormData }) => api.post(`/api/option-suggestions/${sid}:approve`, lateFields(form)), id, close)
  const decline = useAction(({ sid, reason }: { sid: string; reason: string }) => api.post(`/api/option-suggestions/${sid}:decline`, { reason }), id, close)
  const planner = decision.can.manage
  const rows = decision.suggestions ?? []
  if (!decision.can.suggest && rows.length === 0) return null
  return (
    <Section title={planner ? 'Suggestions from golfers' : 'Your suggestions'} note="A suggestion is not on the ballot until an organizer approves it."
      action={decision.can.suggest && <button type="button" className="btn-quiet" onClick={() => setDialog('new')}>Suggest an option</button>}>
      {rows.length > 0 && (
        <ul aria-label="Suggestions" className="card divide-y divide-line !py-0">
          {rows.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div><p className="font-semibold">{s.title}</p>
                <p className="hint">{planner ? `From ${s.by}. ` : ''}{s.source_name}{s.price_amount && `, ${money(s.price_amount)} per person`}{s.reason && `. ${s.reason}`}</p></div>
              <div className="flex items-center gap-2">
                <Badge tone={s.status === 'approved' ? 'good' : s.status === 'declined' ? 'plain' : 'warn'}>{s.status === 'pending' ? 'Waiting' : s.status === 'approved' ? 'Approved' : 'Declined'}</Badge>
                {s.status === 'pending' && planner && can('decision:create') && <>
                  <button type="button" className="btn-quiet" onClick={() => setDialog({ approve: s })}>Approve<span className="sr-only"> {s.title}</span></button>
                  <button type="button" className="btn-quiet" onClick={() => setDialog({ decline: s })}>Decline<span className="sr-only"> {s.title}</span></button></>}
              </div>
            </li>
          ))}
        </ul>
      )}
      {dialog === 'new' && (
        <Dialog title="Suggest an option" onClose={close}>
          <Form onSubmit={(d) => send.mutate(d)}>
            <Input label="What are you suggesting?" name="title" required minLength={2} maxLength={200} />
            <Input label="Where did you find it?" name="source_name" required minLength={2} maxLength={200} />
            <Input label="Link" name="source_url" type="url" />
            <Input label="Price per golfer (USD), if known" name="price_amount" type="number" min={0} step="0.01" inputMode="decimal" />
            <TextArea label="What is included" name="inclusions" maxLength={2000} />
            <Submit action={send}>Send to the organizer</Submit>
          </Form>
        </Dialog>
      )}
      {dialog !== null && typeof dialog === 'object' && 'approve' in dialog && (
        <Dialog title={`Add ${dialog.approve.title} to the vote`} onClose={close}>
          <Form onSubmit={(form) => approve.mutate({ sid: dialog.approve.id, form })}>
            {decision.status !== 'draft' && <LateChange />}
            <p className="hint">Your time zone: {myZone}.</p>
            <Submit action={approve}>Approve and notify the group</Submit>
          </Form>
        </Dialog>
      )}
      {dialog !== null && typeof dialog === 'object' && 'decline' in dialog && (
        <Dialog title={`Decline ${dialog.decline.title}?`} onClose={close}>
          <Form onSubmit={(d) => decline.mutate({ sid: dialog.decline.id, reason: text(d, 'reason') })}>
            <TextArea label="Tell them why" name="reason" required minLength={10} maxLength={2000} />
            <Submit action={decline}>Decline suggestion</Submit>
          </Form>
        </Dialog>
      )}
    </Section>
  )
}
