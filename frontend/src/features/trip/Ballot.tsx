import { useState } from 'react'
import { ArrowDown, ArrowUp } from 'lucide-react'

import { api, useAction } from '../../lib/api'
import { money, words } from '../../lib/format'
import { Check, Input, Notice, Select, Submit, TextArea } from '../../ui'
import SavedPreferences from '../account/SavedPreferences'
import { useTrip } from './TripLayout'
import type { Answer, Decision } from './types'

const REASONS = [
  'price', 'dates', 'travel_time', 'direct_flight', 'course_quality', 'difficulty', 'lodging', 'room', 'amenities', 'nightlife', 'dining', 'loyalty', 'accessibility', 'other',
]
const LIMITS = [['date', 'Dates'], ['budget', 'Budget'], ['mobility', 'Mobility'], ['room', 'Room'], ['travel', 'Travel']] as const

export default function Ballot({ decision, onDone, onCancel }: { decision: Decision; onDone: () => void; onCancel?: () => void }) {
  const { id } = useTrip()
  const mine = decision.my_response
  const options = decision.options.filter((o) => !o.withdrawn_reason)
  const [answers, setAnswers] = useState<Record<string, Answer>>(() => {
    const kept = Object.fromEntries(Object.entries(mine?.ballot ?? {}).filter(([k]) => options.some((o) => o.id === k)))
    return kept
  })
  const [order, setOrder] = useState<string[]>(() =>
    options.map((o) => o.id).filter((o) => typeof mine?.ballot[o] === 'number').sort((a, b) => Number(mine?.ballot[a]) - Number(mine?.ballot[b])))
  const [reasons, setReasons] = useState<Record<string, string>>(() => // reason code to the option it is about, or '' for the whole vote
    Object.fromEntries(mine?.reasons.map((r) => [r.code, options.some((o) => o.id === r.option_id) ? r.option_id! : '']) ?? []))
  const [limits, setLimits] = useState(mine?.constraints.map(({ kind, detail }) => ({ kind, detail })) ?? [])
  const [conditions, setConditions] = useState(() => (mine?.conditions ?? []).filter((c) => options.some((o) => o.id === c.option_id))
    .map((c) => ({ option_id: c.option_id, acceptable_if: c.acceptable_if ?? '', max_price: c.max_price ?? '' })))
  const setCondition = (index: number, change: Partial<(typeof conditions)[number]>) => setConditions(conditions.map((c, n) => (n === index ? { ...c, ...change } : c)))
  const [note, setNote] = useState(mine?.note ?? '')
  const [visibility, setVisibility] = useState(mine?.note_visibility ?? 'group')
  const { method } = decision

  const ballot: Record<string, Answer> =
    method === 'ranked' ? Object.fromEntries(order.map((o, i) => [o, i + 1]))
      : method === 'approval' || method === 'single' ? Object.fromEntries(options.map((o) => [o.id, answers[o.id] === true]))
        : answers
  const ready =
    method === 'ranked' ? order.length > 0
      : method === 'single' ? Object.values(ballot).filter(Boolean).length === 1
        : method === 'approval' ? true : options.every((o) => answers[o.id] !== undefined)

  const vote = useAction(() => api.post(`/api/decisions/${decision.id}/votes`, {
    options_version: decision.options_version, ballot, reasons: Object.entries(reasons).map(([code, option]) => ({ code, option_id: option || null })),
    constraints: limits.filter((l) => l.detail.trim().length >= 3),
    conditions: conditions.filter((c) => c.acceptable_if.trim() || c.max_price)
      .map((c) => ({ option_id: c.option_id, acceptable_if: c.acceptable_if.trim() || null, max_price: c.max_price || null })),
    note: note.trim() || null, note_visibility: visibility,
  }), id, onDone)

  const swap = (from: number, to: number) => {
    const next = [...order];
    [next[from], next[to]] = [next[to], next[from]]
    setOrder(next)
  }
  const title = (o: string) => options.find((x) => x.id === o)?.title ?? ''
  const choice = 'flex min-h-12 items-center gap-3 rounded-md border px-4 py-2'

  return (
    <form className="space-y-8" onSubmit={(e) => { e.preventDefault(); vote.mutate() }}>
      <fieldset className="space-y-3">
        <legend className="mb-1 font-display text-2xl">Your vote</legend>
        <p className="hint">{decision.method_explained}</p>
        {method === 'ranked' ? (
          <>
            <ol className="space-y-2" aria-label="Your ranking">
              {order.map((o, i) => (
                <li key={o} className={`${choice} border-gold bg-canvas`}>
                  <span className="font-display text-2xl text-gold">{i + 1}</span><span className="flex-1 font-semibold">{title(o)}</span>
                  <button type="button" className="grid size-11 place-items-center rounded-md hover:bg-stone disabled:opacity-30" disabled={i === 0} aria-label={`Move ${title(o)} up`} onClick={() => swap(i, i - 1)}><ArrowUp size={18} aria-hidden /></button>
                  <button type="button" className="grid size-11 place-items-center rounded-md hover:bg-stone disabled:opacity-30" disabled={i === order.length - 1} aria-label={`Move ${title(o)} down`} onClick={() => swap(i, i + 1)}><ArrowDown size={18} aria-hidden /></button>
                  <button type="button" className="link min-h-11 text-sm" onClick={() => setOrder(order.filter((x) => x !== o))}>Remove<span className="sr-only"> {title(o)}</span></button>
                </li>
              ))}
            </ol>
            {order.length < options.length && <p className="hint">Tap in order of preference. Leave out anything you would not accept.</p>}
            <div className="flex flex-wrap gap-2">
              {options.filter((o) => !order.includes(o.id)).map((o) => <button key={o.id} type="button" className="btn-quiet" onClick={() => setOrder([...order, o.id])}>{o.title}</button>)}
            </div>
          </>
        ) : options.map((o) => (
          method === 'approval' || method === 'single' ? (
            <label key={o.id} className={`${choice} cursor-pointer ${answers[o.id] === true ? 'border-gold bg-canvas' : 'border-line-strong'}`}>
              <input type={method === 'single' ? 'radio' : 'checkbox'} name="ballot" className="size-5 accent-gold" checked={answers[o.id] === true}
                onChange={(e) => setAnswers(method === 'single' ? { [o.id]: true } : { ...answers, [o.id]: e.target.checked })} />
              <span className="font-semibold">{o.title}</span>
            </label>
          ) : (
            <fieldset key={o.id} className="rounded-md border border-line-strong p-4">
              <legend className="px-1 font-semibold">{o.title}</legend>
              <div className="flex flex-wrap gap-2">
                {(method === 'score' ? Array.from({ length: decision.score_max }, (_, i) => i + 1) : (['yes', 'maybe', 'no'] as const)).map((v) => (
                  <label key={v} className={`relative grid min-h-11 min-w-11 cursor-pointer place-items-center rounded-md border px-3 font-semibold focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-gold ${answers[o.id] === v ? 'border-navy bg-navy text-canvas' : 'border-line-strong hover:border-ink'}`}>
                    <input type="radio" name={`b-${o.id}`} className="absolute inset-0 opacity-0" checked={answers[o.id] === v} onChange={() => setAnswers({ ...answers, [o.id]: v })} />
                    {typeof v === 'number' ? v : words(v)}
                  </label>
                ))}
              </div>
            </fieldset>
          )
        ))}
      </fieldset>

      <fieldset>
        <legend className="mb-3 font-display text-2xl">What mattered most?</legend>
        <div className="flex flex-wrap gap-2">
          {REASONS.map((code) => (
            <label key={code} className={`relative flex min-h-11 cursor-pointer items-center rounded-full border px-4 text-sm font-semibold focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-gold ${code in reasons ? 'border-navy bg-navy text-canvas' : 'border-line-strong hover:border-ink'}`}>
              <input type="checkbox" className="absolute inset-0 opacity-0" checked={code in reasons} onChange={() => { const next = { ...reasons }; if (code in next) delete next[code]; else next[code] = ''; setReasons(next) }} />
              {words(code)}
            </label>
          ))}
        </div>
        {Object.keys(reasons).length > 0 && (
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            {Object.entries(reasons).map(([code, option]) => (
              <Select key={code} label={`${words(code)} is about`} value={option} onChange={(e) => setReasons({ ...reasons, [code]: e.target.value })} options={[['', 'The trip in general'], ...options.map((o) => [o.id, o.title] as const)]} />
            ))}
          </div>
        )}
      </fieldset>

      <details className="rounded-lg border border-line p-4" open={limits.length > 0 || conditions.length > 0}>
        <summary className="font-semibold">Limits and conditions</summary>
        <div className="mt-4 space-y-6">
          <div className="space-y-3">
            <p className="hint">A limit is something that would stop you coming. Organizers see the detail; the group only sees that one exists.</p>
            {limits.map((l, i) => (
              <div key={i} className="space-y-3 rounded-md border border-line p-3">
                <Select label="Limit" options={LIMITS} value={l.kind} onChange={(e) => setLimits(limits.map((x, n) => (n === i ? { ...x, kind: e.target.value } : x)))} />
                <TextArea label="Detail" rows={2} required minLength={3} maxLength={500} value={l.detail} onChange={(e) => setLimits(limits.map((x, n) => (n === i ? { ...x, detail: e.target.value } : x)))} />
                <button type="button" className="btn-quiet" onClick={() => setLimits(limits.filter((_, n) => n !== i))}>Remove limit</button>
              </div>
            ))}
            <button type="button" className="btn-quiet" onClick={() => setLimits([...limits, { kind: 'date', detail: '' }])}>Add a limit</button>
          </div>
          <div className="space-y-3">
            <p className="hint">A condition means you would accept an option only if something is true. It is not an approval on its own.</p>
            {conditions.map((c, i) => (
              <div key={i} className="space-y-3 rounded-md border border-line p-3">
                <Select label="I would accept" value={c.option_id} onChange={(e) => setCondition(i, { option_id: e.target.value })} options={options.map((o) => [o.id, o.title] as const)} />
                <p className="hint break-words">{title(c.option_id)}</p>
                <TextArea label="Only if" rows={2} maxLength={500} value={c.acceptable_if} onChange={(e) => setCondition(i, { acceptable_if: e.target.value })} placeholder="I get my own room" />
                <Input label="Most I would pay" type="number" min={0} step="0.01" value={c.max_price} onChange={(e) => setCondition(i, { max_price: e.target.value })} hint={c.max_price ? money(c.max_price, options[0]?.currency) : undefined} />
                <button type="button" className="btn-quiet" onClick={() => setConditions(conditions.filter((_, n) => n !== i))}>Remove condition</button>
              </div>
            ))}
            <button type="button" className="btn-quiet" disabled={options.length === 0} onClick={() => setConditions([...conditions, { option_id: options[0].id, acceptable_if: '', max_price: '' }])}>Add a condition</button>
          </div>
        </div>
      </details>

      <div className="space-y-3">
        <SavedPreferences onUse={(line) => { setNote(note.includes(line) ? note : `${note}${note && '\n'}${line}`); setVisibility('organizer') }} />
        <p className="hint">A saved preference you add starts as organizer-only. Untick the box below to share it with the group.</p>
        <TextArea label="Note" value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
        {note && <Check label="Only organizers can read this note" checked={visibility === 'organizer'} onChange={(e) => setVisibility(e.target.checked ? 'organizer' : 'group')} />}
      </div>
      {decision.reveal === 'after_close' && <Notice>Votes stay hidden until voting closes. You can change yours until then.</Notice>}
      <div className="flex flex-wrap items-end gap-3">
        <Submit action={vote} disabled={!ready}>{mine ? 'Update my vote' : 'Submit my vote'}</Submit>
        {onCancel && <button type="button" className="btn-quiet" disabled={vote.isPending} onClick={onCancel}>Cancel</button>}
      </div>
    </form>
  )
}
