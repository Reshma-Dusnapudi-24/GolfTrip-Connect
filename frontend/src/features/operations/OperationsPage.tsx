import { useState } from 'react'

import { api, useAction, useApi } from '../../lib/api'
import { moment, text, words } from '../../lib/format'
import { Dialog, Empty, Form, Input, Load, Notice, Problem, Section, Stat, Submit, TextArea } from '../../ui'

interface Health { notifications_waiting: number; notifications_failed: number; open_score_conflicts: number; open_payment_disputes: number; trips: Record<string, number>; alerts_since_start: Record<string, number>; alerts_last_24_hours: Record<string, number> }
interface Failed { id: string; topic: string; attempts: number; error: string | null; queued_at: string }
interface Done { id: number; action: string; reason: string; at: string }
type Diagnostics = Record<string, number | string | { valid: boolean; events: number }>

export default function OperationsPage() {
  const health = useApi<Health>('/api/operations/health', 'operations')
  const failed = useApi<Failed[]>('/api/operations/notifications/failed', 'operations')
  const done = useApi<Done[]>('/api/operations/actions', 'operations')
  const [retrying, setRetrying] = useState<string | null>(null)
  const retry = useAction((d: FormData) => api.post(`/api/operations/notifications/${retrying}:retry`, { reason: text(d, 'reason') }), 'operations', () => setRetrying(null))
  const look = useAction((d: FormData) => api.get<Diagnostics>(`/api/operations/trips/${text(d, 'trip')}/diagnostics?reason=${encodeURIComponent(text(d, 'why'))}`), 'operations')
  return (
    <main className="mx-auto max-w-4xl space-y-10 px-4 py-10 sm:px-8">
      <h1 className="text-4xl">Operations</h1>
      <Notice>Support sees counts and states only, never names, notes, travel or amounts. Every action needs a reason and is recorded.</Notice>
      <Load query={health}>{(h) => <Section title="Health">
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label="Notices waiting" value={h.notifications_waiting} /><Stat label="Failed deliveries" value={h.notifications_failed} tone={h.notifications_failed ? 'danger' : undefined} />
          <Stat label="Score conflicts" value={h.open_score_conflicts} /><Stat label="Payment disputes" value={h.open_payment_disputes} />
        </dl>
        <p className="text-sm"><span className="font-semibold">Trips:</span> {Object.entries(h.trips).map(([k, n]) => `${words(k)} ${n}`).join(', ') || 'None'}</p>
        <p className="text-sm"><span className="font-semibold">Alerts in the last 24 hours, server and worker:</span> {Object.entries(h.alerts_last_24_hours).map(([k, n]) => `${words(k)} ${n}`).join(', ') || 'None'}</p>
        <p className="text-sm"><span className="font-semibold">Alerts since the server started:</span> {Object.entries(h.alerts_since_start).map(([k, n]) => `${words(k)} ${n}`).join(', ') || 'None'}</p>
      </Section>}</Load>
      <Section title="Failed deliveries">
        <Load query={failed}>{(rows) => rows.length === 0 ? <Empty title="Nothing has failed" /> : <ul className="card divide-y divide-line !py-1">{rows.map((e) => (
          <li key={e.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm"><span><span className="font-semibold">{words(e.topic)}</span>, {e.attempts} attempts, {e.error}<span className="hint block">{moment(e.queued_at)}</span></span><button type="button" className="btn-quiet" onClick={() => setRetrying(e.id)}>Retry</button></li>))}</ul>}</Load>
      </Section>
      <Section title="Check a trip" note="The organizers can see that support looked.">
        <div className="card space-y-4">
          <Form onSubmit={(d) => look.mutate(d)}><Input label="Trip ID" name="trip" required pattern="[0-9a-fA-F\-]{36}" /><TextArea label="Why are you looking?" name="why" maxLength={500} required minLength={10} /><Submit action={look}>Check trip</Submit></Form>
          {look.data && <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">{Object.entries(look.data).map(([k, v]) => <div key={k}><dt className="hint">{words(k)}</dt><dd className="font-semibold">{typeof v === 'object' ? `${v.valid ? 'Intact' : 'BROKEN'}, ${v.events} events` : words(String(v))}</dd></div>)}</dl>}
        </div>
      </Section>
      <Section title="Support actions">
        <Load query={done}>{(rows) => rows.length === 0 ? <Empty title="No support actions yet" /> : <ul className="card divide-y divide-line !py-1">{rows.map((a) => <li key={a.id} className="py-3 text-sm"><span className="font-semibold">{words(a.action.replace('support.', ''))}</span>: {a.reason}<span className="hint block">{moment(a.at)}</span></li>)}</ul>}</Load>
      </Section>
      {retrying && <Dialog title="Retry this delivery" onClose={() => setRetrying(null)}><Form onSubmit={(d) => retry.mutate(d)}><TextArea label="Reason" name="reason" maxLength={500} required minLength={10} /><Problem error={retry.error} /><Submit action={retry}>Queue it again</Submit></Form></Dialog>}
    </main>
  )
}
