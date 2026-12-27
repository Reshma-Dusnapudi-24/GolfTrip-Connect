import { Trophy } from 'lucide-react'

import { plural } from '../../lib/format'
import { Badge } from '../../ui'
import type { GameResult, GameRow } from './types'
import { Avatar } from '../../ui/kit'

const MEDALS: Record<number, string> = { 1: 'bg-gold-light text-navy', 2: 'bg-line-strong text-navy', 3: 'bg-gold text-canvas' }

const par = (n: number) => (n === 0 ? 'Even' : n > 0 ? `+${n}` : `−${-n}`)

function value(type: string, r: GameRow) {
  if (r.no_result) return 'No result'
  if (!r.thru) return 'Not started'
  if (type === 'stroke' || type === 'team') return `${r.value} (${par(r.to_par ?? 0)})`
  return plural(r.value, type === 'skins' ? 'skin' : 'point')
}

/** Results come from the server's deterministic scoring engine; nothing is calculated here. */
export default function Results({ games }: { games: GameResult[] }) {
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      {games.map((g, i) => (
        <section key={g.key ?? i} className="card space-y-3 !pt-0 sm:!pt-0 overflow-hidden" aria-label={g.title}>
          <div className="on-navy -mx-5 flex items-center justify-between gap-3 bg-gradient-to-r from-navy to-navy-2 px-5 py-4 text-canvas sm:-mx-6 sm:px-6"><h3 className="flex items-center gap-2.5 text-xl"><Trophy size={18} aria-hidden className="shrink-0 text-gold-light" />{g.title}</h3><Badge tone={g.status === 'complete' ? 'good' : 'plain'}>{{ complete: 'Complete', in_progress: 'In progress' }[g.status] ?? 'Not started'}</Badge></div>
          {g.matches?.map((m) => <p key={m.name} className="flex justify-between gap-3 text-sm"><span className="text-ink-3">{m.name}</span><span className="font-semibold">{m.leader && `Team ${m.leader}, `}{m.text}</span></p>)}
          <ol className="divide-y divide-line">
            {g.rows.map((r, n) => (
              <li key={r.id ?? n} className={`flex items-center gap-3 py-2.5 ${r.position === 1 && r.thru && !(g.type === 'skins' && !r.value) ? '-mx-2 rounded-xl bg-gold-light/15 px-2' : ''}`}>
                {(() => {
                  const place = r.position && !(g.type === 'skins' && !r.value) ? r.position : null
                  return <span className={`grid size-9 shrink-0 place-items-center rounded-full font-display text-base ${place ? MEDALS[place] ?? 'bg-stone text-ink' : ''}`}>{place ? `${r.tied ? 'T' : ''}${place}` : ''}</span>
                })()}
                {r.member_names.length <= 1 && <Avatar name={r.label} size="sm" />}
                <span className="min-w-0 flex-1"><span className="font-semibold">{r.label}</span>{r.member_names.length > 1 && <span className="hint block">{r.member_names.join(', ')}</span>}</span>
                <span className="text-right"><span className="money font-semibold">{value(g.type, r)}</span>{g.status !== 'complete' && r.thru > 0 && <span className="hint block">through {r.thru}</span>}</span>
              </li>
            ))}
          </ol>
          {Boolean(g.carried) && <p className="hint">{plural(g.carried!, 'skin')} carried over.</p>}
        </section>
      ))}
    </div>
  )
}
