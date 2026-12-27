import { useState } from 'react'
import { AlarmClock, CircleDollarSign, Download, Hourglass, PiggyBank, Receipt, Wallet } from 'lucide-react'

import { api, download, useAction, useApi } from '../../lib/api'
import { cents, day, dollars, moment, money, today, withDates, words, optional, text } from '../../lib/format'
import { Badge, Check, Dialog, Empty, Form, Input, Load, Notice, Problem, Section, Stat, Submit, TextArea } from '../../ui'
import MoneyAdmin from './MoneyAdmin'
import { useTrip } from './TripLayout'
import { Meter, Ring } from '../../ui/kit'
import type { MyFinance, Obligation, Payment } from './types'

const TONE: Record<string, 'good' | 'warn' | 'danger' | 'plain'> = {
  paid: 'good', confirmed: 'good', waived: 'good', overdue: 'danger', rejected: 'danger', disputed: 'danger', submitted: 'warn', due: 'warn', partially_paid: 'warn',
}
export const Status = ({ value }: { value: string }) => <Badge tone={TONE[value] ?? 'plain'}>{words(value)}</Badge>

interface History {
  entries: { id: string; kind: string; amount: string; reason: string | null; by: string | null; at: string }[]
  transitions: { from: string | null; to: string; reason: string; by: string; at: string }[]
}

export function HistoryDialog({ obligation, onClose }: { obligation: Obligation; onClose: () => void }) {
  const { id } = useTrip()
  const query = useApi<History>(`/api/obligations/${obligation.id}/history`, id)
  return (
    <Dialog title={`History of ${obligation.description}`} onClose={onClose}>
      <Load query={query}>
        {(h) => <>
          <h3 className="text-xl">Amounts</h3>
          <ul className="space-y-3 text-sm">{h.entries.map((e) => <li key={e.id} className="border-l-2 border-gold pl-3"><p className="flex justify-between gap-3 font-semibold"><span>{words(e.kind)}</span><span className="money">{money(e.amount)}</span></p>{e.reason && <p>{e.reason}</p>}<p className="hint">{e.by}, {moment(e.at)}</p></li>)}</ul>
          <h3 className="text-xl">Status</h3>
          <ul className="space-y-3 text-sm">{h.transitions.map((t, i) => <li key={i} className="border-l-2 border-line-strong pl-3"><p className="font-semibold">{t.from ? `${words(t.from)} to ${words(t.to)}` : words(t.to)}</p><p>{t.reason}</p><p className="hint">{t.by}, {moment(t.at)}</p></li>)}</ul>
        </>}
      </Load>
    </Dialog>
  )
}

const unpaid = (o: Obligation) => Math.max(0, cents(o.balance) - cents(o.pending))

/** One payment can cover several of the same golfer's items, as long as they all go to the same recipient. */
export function PaymentForm({ obligation, all, payer, onClose }: { obligation: Obligation; all: Obligation[]; payer?: string; onClose: () => void }) {
  const { id } = useTrip()
  const [key] = useState(() => crypto.randomUUID()) // one key per form, so a retry never records it twice
  const [amounts, setAmounts] = useState<Record<string, string>>({ [obligation.id]: dollars(unpaid(obligation)) })
  const others = all.filter((o) => o.id !== obligation.id && o.recipient === obligation.recipient && o.status !== 'estimated' && unpaid(o) > 0)
  const items = [obligation, ...others.filter((o) => o.id in amounts)]
  const total = dollars(items.reduce((sum, o) => sum + cents(amounts[o.id] || '0'), 0))
  const toggle = (o: Obligation) => { const next = { ...amounts }; if (o.id in next) delete next[o.id]; else next[o.id] = dollars(unpaid(o)); setAmounts(next) }
  const amount = (o: Obligation, label: string) => (
    <Input label={label} type="number" inputMode="decimal" min={0.01} max={dollars(unpaid(o))} step="0.01" required value={amounts[o.id]} onChange={(e) => setAmounts({ ...amounts, [o.id]: e.target.value })} />
  )
  const save = useAction((d: FormData) => api.post(`/api/obligations/${obligation.id}/payment-records`, {
    idempotency_key: key, amount: total, allocations: items.map((o) => ({ obligation_id: o.id, amount: amounts[o.id] })), paid_on: text(d, 'paid_on'), method_label: text(d, 'method_label'),
    reference: optional(d, 'reference'), evidence: optional(d, 'evidence'),
  }), id, onClose)
  return (
    <Dialog title={payer ? `Record a payment from ${payer}` : 'Record a payment you made'} onClose={onClose}>
      <Notice>GolfTrip Connect does not move money. Pay {obligation.recipient} the way you normally would, then record it here.</Notice>
      <Form onSubmit={(d) => save.mutate(d)}>
        <p><span className="font-semibold">{obligation.description}</span>, {obligation.component}</p>
        {amount(obligation, 'Amount in US dollars')}
        {others.length > 0 && (
          <fieldset className="space-y-2"><legend className="font-semibold">Did this payment also cover</legend>
            {others.map((o) => <div key={o.id}><Check label={`${o.description}, ${o.component}`} hint={`${money(dollars(unpaid(o)))} left`} checked={o.id in amounts} onChange={() => toggle(o)} />
              {o.id in amounts && amount(o, `Amount for ${o.description}, ${o.component}`)}</div>)}
          </fieldset>
        )}
        {items.length > 1 && <p className="flex justify-between border-t border-line pt-3 font-semibold"><span>One payment of</span><span className="money">{money(total)}</span></p>}
        <Input label="Date paid" name="paid_on" type="date" required max={today()} defaultValue={today()} />
        <Input label="How it was paid" name="method_label" required minLength={2} maxLength={60} placeholder="Zelle, check, cash" />
        <Input label="Reference" name="reference" maxLength={200} hint="Such as the last digits of a confirmation. Never a card or account number." />
        <TextArea label="Proof or note" name="evidence" maxLength={1000} hint="Stored encrypted. Only you, the recipient and organizers can read it." />
        <Submit action={save}>Record payment</Submit>
      </Form>
    </Dialog>
  )
}

function Evidence({ payment }: { payment: Payment }) {
  const view = useAction(() => api.get<{ evidence: string }>(`/api/payment-records/${payment.id}/evidence`), 'none')
  if (view.data) return <p className="whitespace-pre-line rounded-md bg-stone p-3 text-sm">{view.data.evidence}</p>
  return <><button type="button" className="link min-h-11 text-sm" onClick={() => view.mutate()}>View proof</button><Problem error={view.error} /></>
}

export function PaymentRow({ payment: p, canReverse }: { payment: Payment; canReverse?: boolean }) {
  const { id } = useTrip()
  const [asking, setAsking] = useState<null | 'reject' | 'dispute' | 'reverse'>(null)
  const act = useAction((body: { action: string; reason?: string }) => api.post(`/api/payment-records/${p.id}${body.action === 'reverse' ? ':reverse' : ':confirm'}`, body.action === 'reverse' ? { reason: body.reason } : body), id, () => setAsking(null))
  const titles = { reject: 'Reject this payment', dispute: 'Dispute this payment', reverse: 'Correct this confirmed payment' }
  return (
    <li className="space-y-2 py-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div><p className="font-semibold"><span className="money">{money(p.amount)}</span> from {p.payer} to {p.recipient}</p>
          <p className="hint">{day(p.paid_on)}, {p.method_label}{p.reference && `, ref ${p.reference}`}. For {p.allocations.map((a) => `${a.description} (${a.component})`).join(', ')}</p></div>
        {p.corrects_id ? <Badge>Correction</Badge> : p.reversed ? <Badge tone="danger">Reversed</Badge> : <Status value={p.status} />}
      </div>
      {p.decision_reason && <p className="text-sm">{p.decision_reason}</p>}
      {p.has_evidence && <Evidence payment={p} />}
      <div className="flex flex-wrap gap-3">
        {p.can_decide && <><button type="button" className="btn" disabled={act.isPending} onClick={() => act.mutate({ action: 'confirm' })}>I received this</button><button type="button" className="btn-quiet" onClick={() => setAsking('reject')}>It did not arrive</button></>}
        {p.can_dispute && !p.can_decide && <button type="button" className="btn-quiet" onClick={() => setAsking('dispute')}>Dispute</button>}
        {canReverse && p.status === 'confirmed' && !p.corrects_id && !p.reversed && <button type="button" className="btn-quiet" onClick={() => setAsking('reverse')}>Correct</button>}
      </div>
      {!asking && <Problem error={act.error} />}
      {asking && <Dialog title={titles[asking]} onClose={() => setAsking(null)}><Form onSubmit={(d) => act.mutate({ action: asking, reason: text(d, 'reason') })}>
        {asking === 'reverse' && <Notice>The original record stays. An equal and opposite entry is added, and the balance goes back up.</Notice>}
        <TextArea label="Explain why" name="reason" maxLength={1000} required minLength={5} /><Submit action={act}>{asking === 'reverse' ? 'Add correction' : 'Send'}</Submit></Form></Dialog>}
    </li>
  )
}

export function DownloadButton({ url, name, children }: { url: string; name: string; children: string }) {
  const get = useAction(() => download(url, name), 'none')
  return <div><button type="button" className="btn-quiet" disabled={get.isPending} onClick={() => get.mutate()}><Download size={16} aria-hidden /> {children}</button><Problem error={get.error} /></div>
}

function ObligationCard({ o, all }: { o: Obligation; all: Obligation[] }) {
  const { can } = useTrip()
  const [open, setOpen] = useState<null | 'pay' | 'history'>(null)
  const left = Number(o.payable)
  return (
    <li className="card space-y-4">
      <div className="flex items-start justify-between gap-3"><div><h3 className="text-xl">{o.description}</h3><p className="hint">{o.vendor}, {o.component}. Pay to {o.recipient}{o.due_date && `, due ${day(o.due_date)}`}</p></div><Status value={o.status} /></div>
      {Number(o.owed) > 0 && <Meter value={Number(o.paid)} max={Number(o.owed)} tone={o.status === 'overdue' ? 'danger' : Number(o.balance) > 0 ? 'gold' : 'good'} />}
      <dl className="grid grid-cols-2 gap-3 rounded-xl bg-canvas p-4 text-sm sm:grid-cols-4">
        {([['Your share', o.charged], ['Adjustments', o.adjusted], ['Confirmed paid', o.paid], ['Balance', o.balance]] as const).map(([k, v]) => <div key={k}><dt className="text-ink-3">{k}</dt><dd className={`money ${k === 'Balance' ? 'text-lg font-semibold' : ''}`}>{money(v)}</dd></div>)}
      </dl>
      <div className="space-y-1 text-sm">
        <p>{o.explanation}</p>
        <p className="font-semibold">{withDates(o.next_action)}</p>
        {Number(o.pending) > 0 && <p className="text-warn">{money(o.pending)} is waiting for confirmation.</p>}
        {Number(o.refunded) > 0 && <p>{money(o.refunded)} was refunded to you.</p>}
        {o.cancellation_terms && <p className="text-ink-3">If you cancel: {o.cancellation_terms}</p>}
      </div>
      <div className="flex flex-wrap gap-3">
        {left > 0 && can('payment:record_own') && o.status !== 'estimated' && <button type="button" className="btn" onClick={() => setOpen('pay')}>Record a payment<span className="sr-only"> for {o.description}, {o.component}</span></button>}
        <button type="button" className="btn-quiet" onClick={() => setOpen('history')}>History<span className="sr-only"> of {o.description}, {o.component}</span></button>
      </div>
      {open === 'pay' && <PaymentForm obligation={o} all={all} onClose={() => setOpen(null)} />}
      {open === 'history' && <HistoryDialog obligation={o} onClose={() => setOpen(null)} />}
    </li>
  )
}

function Mine() {
  const { base, id } = useTrip()
  const query = useApi<MyFinance>(`${base}/finance/me`, id)
  return (
    <Load query={query}>
      {(f) => (
        <div className="space-y-10">
          <Notice>{f.notice}</Notice>
          <Section icon={Wallet} title="What I owe" action={f.obligations.length > 0 && <DownloadButton url={`${base}/finance/me/statement`} name="trip-statement.csv">My statement</DownloadButton>}>
            {f.exemption && <Notice tone="good" title="You have no share of the costs">{f.exemption}</Notice>}
            <div className="grid gap-4 lg:grid-cols-[18rem_1fr]">
              {Number(f.totals.owed) > 0 && <div className="on-navy flex items-center justify-center gap-4 rounded-2xl bg-gradient-to-br from-navy-2 to-navy p-6 text-canvas shadow-lift"><Ring dark value={Number(f.totals.paid)} max={Number(f.totals.owed)} caption="of my share paid" /></div>}
              <dl className="grid grid-cols-2 gap-4">
                <Stat oneLine icon={Receipt} label="Total share" value={money(f.totals.owed)} /><Stat oneLine icon={PiggyBank} label="Confirmed paid" tone="good" value={money(f.totals.paid)} />
                <Stat oneLine icon={Hourglass} label="Waiting for confirmation" value={money(f.totals.pending)} /><Stat oneLine icon={Number(f.totals.overdue) > 0 ? AlarmClock : CircleDollarSign} label="Balance" value={money(f.totals.balance)} tone={Number(f.totals.overdue) > 0 ? 'danger' : undefined} />
              </dl>
            </div>
            {f.obligations.length === 0 ? !f.exemption && <Empty title="Nothing to pay yet">Your share will show here once an organizer splits the costs.</Empty>
              : <ul className="grid gap-4 lg:grid-cols-2">{f.obligations.map((o) => <ObligationCard key={o.id} o={o} all={f.obligations} />)}</ul>}
          </Section>
          {f.to_confirm.length > 0 && <Section title="Paid to me" note="Confirm only money that has actually arrived."><ul className="card divide-y divide-line !py-1">{f.to_confirm.map((p) => <PaymentRow key={p.id} payment={p} />)}</ul></Section>}
          {f.payments.length > 0 && <Section title="My payments"><ul className="card divide-y divide-line !py-1">{f.payments.map((p) => <PaymentRow key={p.id} payment={p} />)}</ul></Section>}
        </div>
      )}
    </Load>
  )
}

export default function MoneyTab() {
  const { can } = useTrip()
  const all = can('finance:view_all')
  const [view, setView] = useState<'group' | 'mine'>(all ? 'group' : 'mine')
  return (
    <div className="space-y-8">
      {all && (
        <div role="group" aria-label="Whose money" className="flex gap-2">
          {([['group', 'The whole trip'], ['mine', 'My share']] as const).map(([k, label]) => <button key={k} type="button" aria-pressed={view === k} className={view === k ? 'btn' : 'btn-quiet'} onClick={() => setView(k)}>{label}</button>)}
        </div>
      )}
      {view === 'group' ? <MoneyAdmin /> : <Mine />}
    </div>
  )
}
