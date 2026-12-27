import { useState } from 'react'
import { AlarmClock, BedDouble, Car, CircleDollarSign, Flag, HandCoins, PiggyBank, Receipt, Scale, ShieldAlert, Tag, Ticket, UtensilsCrossed, Users, Wallet } from 'lucide-react'

import { api, useAction, useApi } from '../../lib/api'
import { cents, day, dollars, money, plural, today, withDates, words, optional, text } from '../../lib/format'
import { Badge, Check, Dialog, Empty, Form, Input, Load, Notice, Problem, Section, Select, Stat, Submit, TextArea } from '../../ui'
import { DownloadButton, HistoryDialog, PaymentForm, PaymentRow, Status } from './MoneyTab'
import { useTrip } from './TripLayout'
import { Avatar, Donut, IconChip, Meter, Ring } from '../../ui/kit'
import type { Allocation, Commitment, Effect, FinanceOverview, FinancePerson, Obligation, Payment, PendingChange, Person, Reconciliation } from './types'

const CATEGORIES = [['lodging', 'Lodging'], ['golf', 'Golf'], ['transport', 'Transport'], ['meal', 'Meals'], ['activity', 'Activity'], ['other', 'Other']] as const
const METHODS = [
  ['equal', 'Equally'], ['selected', 'Equally between chosen golfers'], ['exact', 'Exact amounts'], ['percentage', 'By percentage'],
  ['shares', 'By shares'], ['room_type', 'By room type'], ['nights', 'By nights stayed'], ['rounds', 'By rounds played'],
] as const

const CATEGORY_ICONS: Record<string, typeof Flag> = { lodging: BedDouble, golf: Flag, transport: Car, meal: UtensilsCrossed, activity: Ticket, other: Tag }

function CommitmentForm({ people, onClose }: { people: Person[]; onClose: () => void }) {
  const { base, id } = useTrip()
  const who = people.map((p) => [p.user_id, p.name] as const)
  const save = useAction((d: FormData) => api.post(`${base}/cost-commitments`, {
    vendor: text(d, 'vendor'), description: text(d, 'description'), category: text(d, 'category'), amount: text(d, 'amount'),
    status: d.has('estimated') ? 'estimated' : 'committed', deposit_amount: text(d, 'deposit_amount') || '0', deposit_due: optional(d, 'deposit_due'),
    balance_due: optional(d, 'balance_due'), nonrefundable_after: optional(d, 'nonrefundable_after'), cancellation_terms: optional(d, 'cancellation_terms'),
    responsible_user_id: optional(d, 'responsible_user_id'), recipient_user_id: optional(d, 'recipient_user_id'),
  }), id, onClose)
  return (
    <Dialog title="Add a cost" onClose={onClose} wide>
      <Form onSubmit={(d) => save.mutate(d)}>
        <div className="grid gap-5 sm:grid-cols-2">
          <Input label="What is it?" name="description" maxLength={300} required minLength={2} placeholder="Three nights at Pine Lodge" />
          <Input label="Vendor" name="vendor" maxLength={200} required minLength={2} />
          <Select label="Category" name="category" options={CATEGORIES} />
          <Input label="Total for the group" name="amount" type="number" inputMode="decimal" min={0.01} step="0.01" required />
          <Input label="Deposit" name="deposit_amount" type="number" inputMode="decimal" min={0} step="0.01" />
          <Input label="Deposit due" name="deposit_due" type="date" />
          <Input label="Balance due" name="balance_due" type="date" hint="Needed for a booked cost unless the deposit is the whole amount." />
          <Input label="Non-refundable after" name="nonrefundable_after" type="date" />
          <Select label="Who holds the booking" name="responsible_user_id" options={[['', 'Me'], ...who]} />
          <Select label="Golfers pay" name="recipient_user_id" options={[['', 'The vendor directly'], ...who]} />
        </div>
        <TextArea label="Cancellation terms" name="cancellation_terms" maxLength={2000} />
        <Check label="This is only an estimate" name="estimated" hint="Nobody can pay toward an estimate." />
        <Submit action={save}>Add cost</Submit>
      </Form>
    </Dialog>
  )
}

function EffectTable({ rows }: { rows: Effect['rows'] }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-line" tabIndex={0} role="region" aria-label="Effect on each golfer">
      <table className="w-full min-w-[30rem] text-sm">
        <thead className="border-b border-line text-ink-3"><tr><th scope="col" className="px-3 py-2 text-left">Golfer</th>{['Now', 'New share', 'Change', 'Balance after'].map((h) => <th key={h} scope="col" className="px-3 py-2 text-right">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-line">{rows.map((r) => <tr key={r.participant_id}><th scope="row" className="px-3 py-2 text-left font-semibold">{r.name}</th>{[r.before, r.after, r.change, r.balance_after].map((v, i) => <td key={i} className={`money px-3 py-2 text-right ${i === 2 && Number(v) ? 'font-semibold' : ''}`}>{money(v)}</td>)}</tr>)}</tbody>
      </table>
    </div>
  )
}

function AllocateDialog({ commitment, people, onClose }: { commitment: Commitment; people: FinancePerson[]; onClose: () => void }) {
  const { id } = useTrip()
  const was = commitment.allocation
  const [method, setMethod] = useState(was?.method ?? 'equal')
  const [chosen, setChosen] = useState(Boolean(was?.participant_ids))
  const [picked, setPicked] = useState(new Set(was?.participant_ids ?? people.filter((p) => p.confirmed && !p.exemption).map((p) => p.participant_id)))
  const [values, setValues] = useState<Record<string, string>>(was?.values ?? {})
  const [weights, setWeights] = useState<Record<string, string>>({ shared: '1', private: '1.5', suite: '2', ...was?.room_weights })
  const [effect, setEffect] = useState<Effect | null>(null)
  const typed = ['exact', 'percentage', 'shares'].includes(method)
  const choose = chosen || typed || method === 'selected'
  const spec = {
    method, participant_ids: choose ? [...picked] : null, values: typed ? Object.fromEntries([...picked].map((p) => [p, values[p] || '0'])) : null,
    room_weights: method === 'room_type' ? weights : {},
  }
  const preview = useAction(() => api.post<Effect>(`/api/commitments/${commitment.id}:allocate`, { ...spec, dry_run: true }), 'none', setEffect)
  const apply = useAction((d: FormData) => api.post(`/api/commitments/${commitment.id}:allocate`, { ...spec, dry_run: false, effect_id: effect?.effect_id, reason: optional(d, 'reason') }), id, onClose)
  const edit = (change: () => void) => { change(); setEffect(null) } // a preview only counts for the exact inputs it was made from
  const sum = [...picked].reduce((n, p) => n + Number(values[p] || 0), 0)
  return (
    <Dialog title={`Split ${commitment.description}`} onClose={onClose} wide>
      <p>{money(commitment.to_allocate)} to split.</p>
      <Select label="Split" options={METHODS} value={method} onChange={(e) => edit(() => setMethod(e.target.value))} />
      {!typed && method !== 'selected' && <Check label="Only some golfers" checked={chosen} hint="Otherwise everyone confirmed is included, and you are told when that changes." onChange={(e) => edit(() => setChosen(e.target.checked))} />}
      {method === 'room_type' && <div className="grid gap-4 sm:grid-cols-3">{['shared', 'private', 'suite'].map((t) => <Input key={t} label={`${words(t)} weight`} type="number" min={0.01} step="0.01" value={weights[t]} onChange={(e) => edit(() => setWeights({ ...weights, [t]: e.target.value }))} />)}</div>}
      {choose && (
        <ul className="divide-y divide-line rounded-lg border border-line px-4">
          {people.filter((p) => p.confirmed || picked.has(p.participant_id)).map((p) => (
            <li key={p.participant_id} className="flex items-center justify-between gap-4 py-1">
              <Check label={p.name} checked={picked.has(p.participant_id)} onChange={() => edit(() => { const next = new Set(picked); if (!next.delete(p.participant_id)) next.add(p.participant_id); setPicked(next) })} />
              {typed && picked.has(p.participant_id) && <input aria-label={`${words(method)} for ${p.name}`} className="field !w-32 text-right" type="number" min={0} step="0.01" inputMode="decimal" value={values[p.participant_id] ?? ''} onChange={(e) => edit(() => setValues({ ...values, [p.participant_id]: e.target.value }))} />}
            </li>
          ))}
        </ul>
      )}
      {typed && <p className="hint">Entered so far: {method === 'exact' ? `${money(sum)} of ${money(commitment.to_allocate)}` : method === 'percentage' ? `${+sum.toFixed(2)}% of 100%` : `${+sum.toFixed(2)} shares`}</p>}
      <Problem error={preview.error} />
      {!effect && <button type="button" className="btn" disabled={preview.isPending || (choose && picked.size === 0)} onClick={() => preview.mutate()}>Preview the split</button>}
      {effect && (
        <>
          <EffectTable rows={effect.rows} />
          <p className="font-semibold">Total {money(effect.total)}, every cent accounted for.</p>
          <Form onSubmit={(d) => apply.mutate(d)}>
            {effect.changes_existing && <Notice tone="warn">This changes what people already owe. They will be told, with your reason.</Notice>}
            {effect.needs_reason && <TextArea label="Reason" name="reason" maxLength={1000} required minLength={5} />}
            <Submit action={apply}>Approve this split</Submit>
          </Form>
        </>
      )}
    </Dialog>
  )
}

type Command = 'vendor' | 'entry' | 'cancel' | 'dates'

function CommandDialog({ command, commitment: c, onClose }: { command: Command; commitment: Commitment; onClose: () => void }) {
  const { id } = useTrip()
  // One id per opened form: a repeated or retried send is applied once.
  const [request_id] = useState(() => crypto.randomUUID())
  const save = useAction((d: FormData) => {
    const path = `/api/commitments/${c.id}`
    if (command === 'vendor') return api.post(`${path}/vendor-payments`, { request_id, amount: text(d, 'amount'), paid_on: text(d, 'paid_on'), reference: optional(d, 'reference') })
    if (command === 'dates') return api.put(`${path}/due-dates`, { deposit_due: optional(d, 'deposit_due'), balance_due: optional(d, 'balance_due'), reason: text(d, 'reason') })
    if (command === 'cancel') return api.post(`${path}:cancel`, { retained_amount: text(d, 'amount'), reason: text(d, 'reason') })
    return api.post(`${path}/entries`, { request_id, kind: text(d, 'kind'), amount: text(d, 'amount'), reason: text(d, 'reason') })
  }, id, onClose)
  const title = { vendor: `Record what was paid to ${c.vendor}`, entry: `Change ${c.description}`, cancel: `Cancel ${c.description}`, dates: `When is ${c.description} due?` }[command]
  return (
    <Dialog title={title} onClose={onClose}>
      {command === 'dates' ? (
        <Form onSubmit={(d) => save.mutate(d)}>
          <Input label="Deposit due" name="deposit_due" type="date" defaultValue={c.deposit_due ?? ''} />
          <Input label="Balance due" name="balance_due" type="date" defaultValue={c.balance_due ?? ''} />
          <TextArea label="Reason" name="reason" maxLength={1000} required minLength={5} />
          <Submit action={save}>Save dates</Submit>
        </Form>
      ) : (
      <Form onSubmit={(d) => save.mutate(d)}>
        {command === 'entry' && <Select label="Change" name="kind" options={[['cost', 'The price went up or down'], ['organizer_funded', 'Paid by the organizer'], ['sponsorship', 'Sponsorship'], ['benefit', 'Loyalty or package benefit'], ['approved_unallocated', 'Approved to leave unsplit']]} />}
        <Input label={command === 'cancel' ? 'Amount the vendor keeps' : 'Amount in US dollars'} name="amount" type="number" inputMode="decimal" step="0.01" min={command === 'entry' ? undefined : command === 'cancel' ? 0 : 0.01} required hint={command === 'entry' ? 'Use a minus sign to lower the amount.' : undefined} />
        {command === 'vendor' ? <><Input label="Date paid" name="paid_on" type="date" required max={today()} defaultValue={today()} /><Input label="Reference" name="reference" maxLength={200} hint="Never a card or account number." /></>
          : <TextArea label="Reason" name="reason" maxLength={1000} required minLength={5} />}
        <Submit action={save}>{command === 'cancel' ? 'Cancel this cost' : 'Save'}</Submit>
      </Form>
      )}
    </Dialog>
  )
}

function CommitmentCard({ c, people }: { c: Commitment; people: FinancePerson[] }) {
  const { id, can } = useTrip()
  const [open, setOpen] = useState<null | 'split' | Command>(null)
  const [reversing, setReversing] = useState<string | null>(null)
  const confirm = useAction(() => api.post(`/api/commitments/${c.id}:confirm`), id)
  const reverse = useAction((d: FormData) => api.post(`/api/vendor-payments/${reversing}:reverse`, { reason: text(d, 'reason') }), id, () => setReversing(null))
  const undone = new Set(c.vendor_payments.map((v) => v.corrects_id))
  const funding = Object.entries(c.funding).filter(([, v]) => Number(v))
  const live = c.status !== 'cancelled'
  return (
    <li className="card space-y-4">
      <div className="flex items-start gap-3"><IconChip icon={CATEGORY_ICONS[c.category] ?? Tag} tone="navy" /><div className="min-w-0 flex-1"><h3 className="text-xl">{c.description}</h3><p className="hint">{c.vendor}. Held by {c.responsible}, paid to {c.recipient}</p></div><Badge tone={c.status === 'committed' ? 'good' : c.status === 'cancelled' ? 'danger' : 'plain'}>{words(c.status)}</Badge></div>
      {c.risk && <Notice tone="danger" title="At risk">{withDates(c.risk)}{c.unpaid_deposit_by.length > 0 && <span className="block">Deposit not yet confirmed from {c.unpaid_deposit_by.join(', ')}.</span>}</Notice>}
      {live && <Meter value={Number(c.collected)} max={Number(c.cost)} />}
      <dl className="grid grid-cols-2 gap-x-3 gap-y-4 rounded-xl bg-canvas p-4 text-sm sm:grid-cols-4">
        {([['Cost', c.cost], ['Split', c.allocated], ['Collected', c.collected], ['Exposed', c.exposed], ['Paid to vendor', c.vendor_paid], ['Still owed', c.vendor_owed], ['Fronted', c.fronted], ['Not split', c.unallocated]] as const)
          .map(([k, v]) => <div key={k}><dt className="text-ink-3">{k}</dt><dd className={`money font-semibold ${(k === 'Not split' || k === 'Exposed') && Number(v) ? 'text-warn' : ''}`}>{money(v)}</dd></div>)}
      </dl>
      {funding.length > 0 && <p className="text-sm">{funding.map(([k, v]) => `${words(k)} ${money(v)}`).join(', ')}</p>}
      <p className="text-sm text-ink-3">{[Number(c.deposit_amount) && `Deposit ${money(c.deposit_amount)} due ${day(c.deposit_due)}`, c.balance_due && `Balance due ${day(c.balance_due)}`, c.nonrefundable_after && `Non-refundable after ${day(c.nonrefundable_after)}`].filter(Boolean).join('. ')}</p>
      {c.vendor_payments.length > 0 && <details className="text-sm"><summary className="min-h-11 py-2 font-semibold">{plural(c.vendor_payments.length, 'vendor payment record')}</summary><ul className="divide-y divide-line">{c.vendor_payments.map((v) => <li key={v.id} className="flex items-center justify-between gap-3 py-1"><span className="money">{money(v.amount)}, {day(v.paid_on)}, {v.paid_by}{v.corrects_id && ' (correction)'}</span>{can('finance:manage_costs') && !v.corrects_id && !undone.has(v.id) && <button type="button" className="link min-h-11" onClick={() => setReversing(v.id)}>Correct</button>}</li>)}</ul></details>}
      <Problem error={confirm.error} />
      <div className="flex flex-wrap gap-3">
        {(live || c.allocation) && can('finance:allocate') && <button type="button" className={Number(c.unallocated) ? 'btn' : 'btn-quiet'} onClick={() => setOpen('split')}>{c.allocation ? 'Change split' : 'Split this cost'}<span className="sr-only"> {c.description}</span></button>}
        {live && can('finance:manage_costs') && <>
          {c.status === 'estimated' && <button type="button" className="btn-quiet" onClick={() => confirm.mutate()}>Mark as booked</button>}
          {c.status === 'committed' && <button type="button" className="btn-quiet" onClick={() => setOpen('vendor')}>Vendor payment</button>}
          <button type="button" className="btn-quiet" onClick={() => setOpen('entry')}>Change amount</button>
          <button type="button" className="btn-quiet" onClick={() => setOpen('dates')}>Due dates</button>
          <button type="button" className="btn-quiet" onClick={() => setOpen('cancel')}>Cancel</button></>}
      </div>
      {open === 'split' && <AllocateDialog commitment={c} people={people} onClose={() => setOpen(null)} />}
      {open && open !== 'split' && <CommandDialog command={open} commitment={c} onClose={() => setOpen(null)} />}
      {reversing && <Dialog title="Correct a vendor payment" onClose={() => setReversing(null)}><Form onSubmit={(d) => reverse.mutate(d)}><TextArea label="Reason" name="reason" maxLength={1000} required minLength={5} /><Submit action={reverse}>Add correction</Submit></Form></Dialog>}
    </li>
  )
}

function AdjustDialog({ person, obligation, onClose }: { person: string; obligation: Obligation; onClose: () => void }) {
  const { id } = useTrip()
  const [request_id] = useState(() => crypto.randomUUID())
  const save = useAction((d: FormData) => api.post(`/api/obligations/${obligation.id}/adjustments`, { request_id, kind: text(d, 'kind'), amount: text(d, 'amount'), reason: text(d, 'reason'), reference: optional(d, 'reference') }), id, onClose)
  return (
    <Dialog title={`Adjust ${person}'s share`} onClose={onClose}>
      <p>{obligation.description}, {obligation.component}. Balance {money(obligation.balance)}.</p>
      <Form onSubmit={(d) => save.mutate(d)}>
        <Select label="Type" name="kind" options={[['waiver', 'Waiver'], ['subsidy', 'Subsidy'], ['sponsorship', 'Sponsorship'], ['loyalty_offset', 'Loyalty credit'], ['cancellation_credit', 'Cancellation credit'], ['refund', 'Refund already sent']]} />
        <Input label="Amount in US dollars" name="amount" type="number" inputMode="decimal" min={0.01} step="0.01" required />
        <TextArea label="Reason" name="reason" maxLength={1000} required minLength={5} hint="The golfer sees this." />
        <Input label="Reference" name="reference" maxLength={200} />
        <Submit action={save}>Save adjustment</Submit>
      </Form>
    </Dialog>
  )
}

/** Shows exactly what will move before anyone approves it. */
function TransferDialog({ person, source, others, onClose }: { person: string; source: Obligation; others: Obligation[]; onClose: () => void }) {
  const { id } = useTrip()
  const targets = others.filter((o) => o.id !== source.id && Number(o.payable) > 0 && o.recipient === source.recipient)
  const [target, setTarget] = useState(targets[0]?.id ?? '')
  const chosen = targets.find((o) => o.id === target)
  const most = Math.min(Number(source.credit), Number(chosen?.payable ?? 0))
  const [request_id] = useState(() => crypto.randomUUID())
  const save = useAction((d: FormData) => api.post(`/api/obligations/${source.id}/credit-transfers`, { request_id, target_obligation_id: target, amount: text(d, 'amount'), reason: text(d, 'reason') }), id, onClose)
  return (
    <Dialog title={`Use ${person}'s credit`} onClose={onClose}>
      <p>{money(source.credit)} is in credit on {source.description}, {source.component}.</p>
      {!chosen ? <Notice>Nothing else owed to {source.recipient} is outstanding, so the credit stays where it is.</Notice> : (
        <Form onSubmit={(d) => save.mutate(d)}>
          <Select label="Apply it to" value={target} onChange={(e) => setTarget(e.target.value)} options={targets.map((o) => [o.id, `${o.description}, ${o.component}: ${money(o.payable)} owed`] as const)} />
          <Input key={target} label="Amount in US dollars" name="amount" type="number" inputMode="decimal" min={0.01} max={most} step="0.01" required defaultValue={most.toFixed(2)} />
          <TextArea label="Reason" name="reason" maxLength={1000} required minLength={5} hint="The golfer sees this. GolfTrip Connect records the change; no money is moved." />
          <Submit action={save}>Approve transfer</Submit>
        </Form>
      )}
    </Dialog>
  )
}

function PersonRow({ p }: { p: FinancePerson }) {
  const { base, id, can } = useTrip()
  const [open, setOpen] = useState<null | 'exempt' | { kind: 'pay' | 'adjust' | 'history' | 'transfer'; o: Obligation }>(null)
  const [shown, setShown] = useState(false) // a golfer's items are built when first opened, not for everyone at once
  const exempt = useAction((d: FormData) => p.exemption ? api.post(`${base}/obligation-exemptions/${p.participant_id}:remove`, { reason: text(d, 'reason') }) : api.post(`${base}/obligation-exemptions`, { participant_id: p.participant_id, reason: text(d, 'reason') }), id, () => setOpen(null))
  return (
    <li>
      <details onToggle={(e) => { if (e.currentTarget.open) setShown(true) }}>
        <summary className="flex min-h-16 cursor-pointer flex-wrap items-center gap-x-4 gap-y-2 py-3">
          <Avatar name={p.name} />
          <span className="min-w-0 flex-1 basis-40 font-semibold">{p.name} {!p.confirmed && <Badge>Not confirmed</Badge>} {p.missing && <Badge tone="danger">No share set</Badge>} {p.exemption && <Badge>No share</Badge>} {Number(p.overdue) > 0 && <Badge tone="danger">{money(p.overdue)} overdue</Badge>}</span>
          <span className="money w-full text-sm sm:w-64 sm:text-right">{money(p.paid)} of {money(p.owed)} paid, <span className="font-semibold">{money(p.balance)} left</span><Meter className="mt-1.5 !h-1.5" tone={Number(p.overdue) > 0 ? 'danger' : Number(p.balance) > 0 ? 'gold' : 'good'} value={Number(p.paid)} max={Number(p.owed)} /></span>
        </summary>
        {shown && <div className="space-y-3 pb-4 text-sm">
          {p.exemption && <p>{p.exemption}</p>}
          {p.obligations.map((o) => (
            <div key={o.id} className="rounded-lg bg-canvas p-4">
              <p className="flex flex-wrap items-center justify-between gap-2"><span className="font-semibold">{o.description}, {o.component}</span><Status value={o.status} /></p>
              <p className="money hint">{money(o.owed)} owed, {money(o.paid)} paid, {money(o.balance)} left{o.due_date && `, due ${day(o.due_date)}`}</p>
              <div className="flex flex-wrap gap-4">
                {can('payment:confirm') && Number(o.balance) > Number(o.pending) && o.status !== 'estimated' && <button type="button" className="link min-h-11" onClick={() => setOpen({ kind: 'pay', o })}>Record payment</button>}
                {can('finance:manage_adjustments') && <button type="button" className="link min-h-11" onClick={() => setOpen({ kind: 'adjust', o })}>Adjust</button>}
                {can('finance:manage_adjustments') && Number(o.credit) > 0 && <button type="button" className="link min-h-11" onClick={() => setOpen({ kind: 'transfer', o })}>Use {money(o.credit)} credit</button>}
                <button type="button" className="link min-h-11" onClick={() => setOpen({ kind: 'history', o })}>History</button>
              </div>
            </div>
          ))}
          {can('finance:manage_adjustments') && (p.missing || p.exemption) && <button type="button" className="btn-quiet" onClick={() => setOpen('exempt')}>{p.exemption ? 'Include in costs again' : 'Approve no share of costs'}</button>}
        </div>}
      </details>
      {open === 'exempt' && <Dialog title={p.exemption ? `Include ${p.name} again` : `${p.name} pays nothing`} onClose={() => setOpen(null)}><Form onSubmit={(d) => exempt.mutate(d)}><TextArea label="Reason" name="reason" maxLength={1000} required minLength={5} /><Submit action={exempt}>Save</Submit></Form></Dialog>}
      {open && open !== 'exempt' && (open.kind === 'pay' ? <PaymentForm obligation={open.o} all={p.obligations} payer={p.name} onClose={() => setOpen(null)} /> : open.kind === 'adjust' ? <AdjustDialog person={p.name} obligation={open.o} onClose={() => setOpen(null)} /> : open.kind === 'transfer' ? <TransferDialog person={p.name} source={open.o} others={p.obligations} onClose={() => setOpen(null)} /> : <HistoryDialog obligation={open.o} onClose={() => setOpen(null)} />)}
    </li>
  )
}

function ConfirmedPayments({ payments }: { payments: Payment[] }) {
  const [shown, setShown] = useState(false)
  return (
    <details className="card" onToggle={(e) => { if (e.currentTarget.open) setShown(true) }}>
      <summary className="min-h-11 py-2 font-semibold">{plural(payments.length, 'record')}</summary>
      {shown && <ul className="divide-y divide-line">{payments.map((p) => <PaymentRow key={p.id} payment={p} canReverse />)}</ul>}
    </details>
  )
}

function Reminders({ onClose }: { onClose: () => void }) {
  const { base, id } = useTrip()
  const query = useApi<{ participant_id: string; name: string; amount: string; due_date: string; overdue: boolean; items: string[]; consequence: string }[]>(`${base}/payment-reminders`, id)
  const [skip, setSkip] = useState<Set<string>>(new Set())
  const send = useAction((ids: string[]) => api.post<{ sent: number }>(`${base}/payment-reminders`, { participant_ids: ids }), id)
  return (
    <Dialog title="Payment reminders" onClose={onClose}>
      <Load query={query}>
        {(rows) => rows.length === 0 ? <Empty title="Nobody needs a reminder" /> : <>
          <p className="hint">Each golfer sees only their own amount.</p>
          <ul className="divide-y divide-line">{rows.map((r) => <li key={r.participant_id}><Check checked={!skip.has(r.participant_id)} onChange={() => { const next = new Set(skip); if (!next.delete(r.participant_id)) next.add(r.participant_id); setSkip(next) }}
            label={<><span className="font-semibold">{r.name}</span>, {money(r.amount)} {r.overdue ? <Badge tone="danger">Overdue</Badge> : `due ${day(r.due_date)}`}</>} hint={r.items.join(', ')} /></li>)}</ul>
          <p className="text-sm">{rows[0].consequence}</p>
          <Problem error={send.error} />
          {send.data ? <Notice tone="good">{plural(send.data.sent, 'reminder')} sent. Anyone reminded in the last day was skipped.</Notice>
            : <button type="button" className="btn" disabled={send.isPending || skip.size >= rows.length} onClick={() => send.mutate(rows.filter((r) => !skip.has(r.participant_id)).map((r) => r.participant_id))}>Send reminders</button>}
        </>}
      </Load>
    </Dialog>
  )
}

function Change({ change: c }: { change: PendingChange }) {
  const { id } = useTrip()
  const apply = useAction((d: FormData) => api.post(`/api/commitments/${c.commitment_id}:allocate`, { ...(c.allocation satisfies Allocation), dry_run: false, effect_id: c.effect_id, reason: text(d, 'reason') }), id)
  return (
    <div className="card space-y-4">
      <h3 className="text-xl">{c.description}</h3>
      {c.problem ? <Notice tone="warn">{c.problem}</Notice> : <><EffectTable rows={c.rows} /><Form onSubmit={(d) => apply.mutate(d)}><Input label="Reason golfers will see" name="reason" maxLength={1000} required minLength={5} /><Submit action={apply}>Approve this change</Submit></Form></>}
    </div>
  )
}

function Changes() {
  const { base, id } = useTrip()
  const query = useApi<PendingChange[]>(`${base}/finance/changes`, id)
  return <Section title="Changes to review" note="The roster, rooms or a price changed. Nothing changes until you approve it."><Load query={query}>{(rows) => <>{rows.map((c) => <Change key={c.commitment_id + c.effect_id} change={c} />)}</>}</Load></Section>
}

function Reconcile({ closed, tolerance }: { closed: string | null; tolerance: string }) {
  const { base, id, access, can } = useTrip()
  const [setting, setSetting] = useState(false)
  const check = useAction((close: boolean) => api.post<Reconciliation>(`${base}:reconcile-financials`, { close }), id)
  const save = useAction((d: FormData) => api.put(`${base}/finance/tolerance`, { tolerance: text(d, 'tolerance'), reason: text(d, 'reason') }), id, () => setSetting(false))
  const r = check.data
  return (
    <Section icon={Scale} title="Reconcile and close" action={<DownloadButton url={`${base}/finance/export`} name="trip-reconciliation.csv">Export records</DownloadButton>}>
      <div className="card space-y-5">
        {closed ? <Notice tone="good" title={`Finances closed on ${day(closed)}`}>These records can no longer change.</Notice> : <p>Check that every cost, share and payment agrees. The trip can close once it is completed and the difference is within {money(tolerance)}.</p>}
        {!closed && <div className="flex flex-wrap gap-3"><button type="button" className="btn" disabled={check.isPending} onClick={() => check.mutate(false)}>Check the numbers</button><button type="button" className="btn-quiet" onClick={() => setSetting(true)}>Change allowed difference</button></div>}
        <Problem error={check.error} />
        {r && <>
          <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">{([['Costs', r.cost], ['Shares set', r.obligations], ['Payments confirmed', r.payments_confirmed], ['Paid to vendors', r.vendor_payments], ...Object.entries(r.funding).filter(([, v]) => Number(v)).map(([k, v]) => [words(k), v] as const), ['Refunds', r.refunds], ['Difference', r.variance]] as const).map(([k, v]) => <div key={k}><dt className="text-ink-3">{k}</dt><dd className="money text-lg font-semibold">{money(v)}</dd></div>)}</dl>
          {r.items.length > 0 && <div><p className="font-semibold">What makes up the difference</p><ul className="divide-y divide-line text-sm">{r.items.map((i, n) => <li key={n} className="flex justify-between gap-4 py-2"><span>{withDates(i.text)}</span><span className="money">{money(i.amount)}</span></li>)}</ul></div>}
          {r.blockers.length > 0 ? <Notice tone="warn" title="Before closing"><ul className="list-disc pl-5">{r.blockers.map((b) => <li key={b}>{b}</li>)}</ul></Notice>
            : !closed && <><Notice tone="good">Everything agrees within the allowed difference.</Notice>{access.status === 'completed' && can('trip:close') && <button type="button" className="btn" disabled={check.isPending} onClick={() => check.mutate(true)}>Close the trip</button>}{access.status === 'completed' && !can('trip:close') && <p className="hint">The organizer closes the trip.</p>}{access.status !== 'completed' && <p className="hint">Mark the trip as completed on Home before closing it.</p>}</>}
        </>}
      </div>
      {setting && <Dialog title="Allowed difference" onClose={() => setSetting(false)}><Form onSubmit={(d) => save.mutate(d)}><Input label="Amount in US dollars" name="tolerance" type="number" min={0} max={1000} step="0.01" required defaultValue={tolerance} /><TextArea label="Reason" name="reason" maxLength={1000} required minLength={5} /><Submit action={save}>Save</Submit></Form></Dialog>}
    </Section>
  )
}

/** Charts of the figures above and in the lists below. Sums are in whole cents and nothing is stored. */
function Picture({ overview: f }: { overview: FinanceOverview }) {
  const booked = f.commitments.filter((c) => c.status !== 'cancelled')
  const slices = CATEGORIES.map(([key, label]) => {
    const total = booked.filter((c) => c.category === key).reduce((n, c) => n + cents(c.cost), 0)
    return { key, label, value: total, text: money(dollars(total)) }
  }).filter((x) => x.value > 0)
  const sharing = f.people.filter((p) => Number(p.owed) > 0)
  const states = [
    ['Paid in full', sharing.filter((p) => Number(p.balance) <= 0).length, 'good'],
    ['Part paid', sharing.filter((p) => Number(p.balance) > 0 && Number(p.paid) > 0 && Number(p.overdue) <= 0).length, 'gold'],
    ['Nothing paid yet', sharing.filter((p) => Number(p.paid) <= 0 && Number(p.overdue) <= 0).length, 'gold'],
    ['Behind on a date', sharing.filter((p) => Number(p.overdue) > 0).length, 'danger'],
  ] as const
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <section className="on-navy flex flex-col items-center justify-center gap-4 rounded-2xl bg-gradient-to-br from-navy-2 to-navy p-6 text-canvas shadow-lift">
        <h2 className="flex items-center gap-2 self-start text-xl"><HandCoins size={19} aria-hidden className="text-gold-light" />Collection progress</h2>
        <Ring dark value={Number(f.totals.paid)} max={Number(f.totals.cost)} caption="of trip cost" />
        <p className="text-center text-sm text-canvas/80">Confirmed payments against the booked cost. A payment counts only once its recipient confirms it.</p>
      </section>
      <section className="card">
        <h2 className="mb-4 flex items-center gap-2 text-xl"><Scale size={19} aria-hidden className="text-gold" />Where the money goes</h2>
        <Donut label="Booked cost by category" slices={slices} centre={<span className="hint">{plural(booked.length, 'cost')}</span>} />
      </section>
      <section className="card">
        <h2 className="mb-4 flex items-center gap-2 text-xl"><Users size={19} aria-hidden className="text-gold" />Golfer payments</h2>
        <ul className="space-y-4 text-sm">
          {states.map(([label, count, tone]) => (
            <li key={label}><p className="mb-1.5 flex justify-between gap-3"><span>{label}</span><span className="font-semibold">{count} of {sharing.length}</span></p><Meter value={count} max={sharing.length} tone={tone} /></li>
          ))}
        </ul>
      </section>
    </div>
  )
}

export default function MoneyAdmin() {
  const { base, id, can } = useTrip()
  const query = useApi<FinanceOverview>(`${base}/finance`, id)
  const roster = useApi<Person[]>(`${base}/roster`, id)
  const [open, setOpen] = useState<null | 'cost' | 'remind' | { dispute: string }>(null)
  const settle = useAction((d: FormData) => api.post(`/api/resolution-tasks/${typeof open === 'object' && open?.dispute}:resolve`, { outcome: text(d, 'outcome'), reason: text(d, 'reason') }), id, () => setOpen(null))
  return (
    <Load query={query}>
      {(f) => {
        const overdue = f.people.filter((p) => Number(p.overdue) > 0)
        const missing = f.people.filter((p) => p.missing)
        const disputes = f.disputes.filter((d) => !d.outcome)
        return (
          <div className="space-y-12">
            <div className="space-y-4">
              <Notice>{f.notice}</Notice>
              <dl className="stagger grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-5">
                <Stat oneLine icon={Receipt} label="Trip cost" value={money(f.totals.cost)} />
                <Stat oneLine icon={PiggyBank} label="Collected" tone="good" value={money(f.totals.paid)} />
                <Stat oneLine icon={CircleDollarSign} label="Outstanding" value={money(f.totals.balance)} />
                <Stat oneLine icon={AlarmClock} label="Overdue" value={money(f.totals.overdue)} tone={overdue.length ? 'danger' : undefined} />
                <Stat oneLine icon={ShieldAlert} label="Exposed" value={money(f.totals.exposed)} tone={Number(f.totals.exposed) > 0 ? 'warn' : undefined} />
              </dl>
              <p className="hint">Exposed is the booked cost that golfers have not yet covered. Organizers have fronted {money(f.totals.fronted)}.</p>
              {f.commitments.length > 0 && <Picture overview={f} />}
              {overdue.length > 0 && <Notice tone="danger" title={`${plural(overdue.length, 'golfer')} overdue`}>{overdue.map((p) => `${p.name} ${money(p.overdue)}`).join(', ')}</Notice>}
              {missing.length > 0 && f.commitments.length > 0 && <Notice tone="warn" title="Confirmed without a share">{missing.map((p) => p.name).join(', ')}. Split a cost that includes them, or approve that they pay nothing.</Notice>}
            </div>
            {f.changes_to_review > 0 && <Changes />}
            {f.awaiting_confirmation.length > 0 && <Section icon={Wallet} title="Payments to confirm"><ul className="card divide-y divide-line !py-1">{f.awaiting_confirmation.map((p: Payment) => <PaymentRow key={p.id} payment={p} />)}</ul></Section>}
            {disputes.length > 0 && <Section icon={ShieldAlert} title="Disputes">{disputes.map((d) => <div key={d.id} className="card space-y-3 text-sm">{d.assertions.map((a, i) => <blockquote key={i} className="border-l-2 border-gold pl-3">{a.statement}<footer className="hint">{a.by}</footer></blockquote>)}{can('payment:confirm') && <button type="button" className="btn-quiet" onClick={() => setOpen({ dispute: d.id })}>Settle</button>}</div>)}</Section>}
            <Section icon={Receipt} title="Costs" action={can('finance:manage_costs') && !f.closed_at && <button type="button" className="btn" onClick={() => setOpen('cost')}>Add a cost</button>}>
              {f.commitments.length === 0 ? <Empty title="No costs yet">Add what has been booked, then split it between golfers.</Empty> : <ul className="grid gap-4 lg:grid-cols-2">{f.commitments.map((c) => <CommitmentCard key={c.id} c={c} people={f.people} />)}</ul>}
            </Section>
            <Section icon={Users} title="Golfers" action={can('payment:send_reminder') && !f.closed_at && <button type="button" className="btn-quiet" onClick={() => setOpen('remind')}>Send reminders</button>}>
              <ul className="card divide-y divide-line !py-1">{f.people.map((p) => <PersonRow key={p.participant_id} p={p} />)}</ul>
            </Section>
            {can('payment:confirm') && f.confirmed_payments.length > 0 && (
              <Section icon={PiggyBank} title="Confirmed payments" note="A wrong confirmation is corrected with a new opposite record; the original stays.">
                <ConfirmedPayments payments={f.confirmed_payments} />
              </Section>
            )}
            {can('finance:reconcile') && <Reconcile closed={f.closed_at} tolerance={f.tolerance} />}
            {open === 'cost' && <CommitmentForm people={roster.data ?? []} onClose={() => setOpen(null)} />}
            {open === 'remind' && <Reminders onClose={() => setOpen(null)} />}
            {open !== null && typeof open === 'object' && <Dialog title="Settle this dispute" onClose={() => setOpen(null)}><Form onSubmit={(d) => settle.mutate(d)}><Select label="Outcome" name="outcome" options={[['confirm', 'The payment arrived'], ['reject', 'The payment did not arrive']]} /><TextArea label="Reason" name="reason" maxLength={1000} required minLength={5} /><Submit action={settle}>Settle</Submit></Form></Dialog>}
          </div>
        )
      }}
    </Load>
  )
}
