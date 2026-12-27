import { money, moment, words } from '../../lib/format'
import { Badge } from '../../ui'
import type { Decision } from './types'

/** The signed-in golfer's own saved answer, read-only. Nobody else's response is ever passed to this. */
export default function VoteSummary({ decision, onEdit }: { decision: Decision; onEdit?: () => void }) {
  const mine = decision.my_response!
  const name = (id: string | null) => decision.options.find((o) => o.id === id)?.title ?? 'The trip in general'
  const entries = Object.entries(mine.ballot)
  const choices = decision.method === 'ranked' ? [...entries].sort(([, a], [, b]) => Number(a) - Number(b)).map(([o, rank]) => [`${rank}. ${name(o)}`, ''])
    : decision.method === 'approval' || decision.method === 'single' ? entries.filter(([, v]) => v).map(([o]) => [name(o), ''])
      : entries.map(([o, v]) => [name(o), typeof v === 'number' ? `${v} of ${decision.score_max}` : words(String(v))])
  const block = (title: string, lines: React.ReactNode[]) => lines.length > 0 && (
    <div><h4 className="hint">{title}</h4><ul className="space-y-1 break-words">{lines.map((line, i) => <li key={i}>{line}</li>)}</ul></div>
  )
  return (
    <section aria-label="Your saved vote" className="card space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-2xl">Your vote</h3>
        <Badge tone={mine.needs_review ? 'warn' : 'good'}>{mine.needs_review ? 'Needs your review' : 'Submitted'}</Badge>
      </div>
      <p className="hint">{words(decision.method)} vote. Last saved {moment(mine.submitted_at)}.</p>
      {block(decision.method === 'ranked' ? 'Your ranking' : 'Your choices', choices.length ? choices.map(([o, v]) => <><span className="font-semibold">{o}</span>{v && `: ${v}`}</>) : ['Nothing approved'])}
      {block('What mattered', mine.reasons.map((r) => `${words(r.code)} (${name(r.option_id)})`))}
      {block('Your limits', mine.constraints.map((c) => <>{words(c.kind)}: {c.detail}{c.resolution && <span className="hint block">Worked out: {c.resolution}</span>}</>))}
      {block('Conditions', mine.conditions.map((c) => <>Would accept {name(c.option_id)}{c.acceptable_if && ` if ${c.acceptable_if}`}{c.max_price && `, paying at most ${money(c.max_price, decision.options[0]?.currency)}`}</>))}
      {block('Your note', mine.note ? [<span className="whitespace-pre-line">{mine.note}</span>, <span className="hint">{mine.note_visibility === 'organizer' ? 'Only organizers can read it.' : 'The group can read it once results are shown.'}</span>] : [])}
      {onEdit ? <button type="button" className="btn" onClick={onEdit}>{mine.needs_review ? 'Review my vote' : 'Edit my vote'}</button>
        : <p className="text-sm font-semibold">Voting is closed, so this cannot be changed.</p>}
    </section>
  )
}
