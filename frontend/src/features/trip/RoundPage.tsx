import { useRef, useState } from 'react'
import { ArrowLeft, ChevronLeft, ChevronRight, CloudOff, CloudUpload, CircleCheck } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'

import { useAuthStore } from '../auth/store/auth.store'
import { api, useAction, useApi } from '../../lib/api'
import { day, moment, plural, text } from '../../lib/format'
import { Badge, Dialog, Empty, Form, Input, Load, Loading, Notice, Problem, Section, Select, Submit, TextArea } from '../../ui'
import Results from './Results'
import RulesFields from './RulesFields'
import { toGames } from './setup'
import type { RulesState } from './setup'
import type { Handicap, Person, Round, RoundPlayer } from './types'
import { useRound } from './useRound'
import { Avatar } from '../../ui/kit'
import { Photo } from '../../ui/Photo'
import { coverFor } from '../../ui/photos'

type Live = ReturnType<typeof useRound>

const shown = (c: ReturnType<Live['cell']>) => (!c || c.result === 'cleared' ? null : c.conflict ? '?' : c.result === 'picked_up' ? 'X' : String(c.strokes))

function SyncState({ live }: { live: Live }) {
  const n = live.waiting.length
  const [Icon, message] = live.offline ? [CloudOff, n ? `No connection. ${plural(n, 'score')} saved on this device, waiting to send.` : 'No connection. Scores are saved on this device.'] as const
    : n ? [CloudUpload, `Sending ${plural(n, 'score')}.`] as const : [CircleCheck, 'All scores sent.'] as const
  return <p role="status" className={`flex items-center gap-3 rounded-2xl border-2 px-4 py-3 text-sm font-semibold ${live.offline ? 'border-warn/40 bg-warn-bg text-warn' : n ? 'border-gold/40 bg-gold-light/15 text-gold-deep' : 'border-good/30 bg-good-bg text-good'}`}><span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-full bg-paper"><Icon size={19} /></span> {message}</p>
}

function PlayerScore({ player, hole, par, live }: { player: RoundPlayer; hole: number; par: number; live: Live }) {
  const [failed, setFailed] = useState(false)
  // With a keyboard, arrows move through a closed list and would save each value passed over.
  const [typed, setTyped] = useState<string | null>(null)
  const byKey = useRef(false)
  const now = live.cell(player.id, hole)
  const value = now?.result === 'strokes' ? now.strokes : now?.result === 'picked_up' ? 'X' : null
  const set = (result: 'strokes' | 'picked_up' | 'cleared', strokes: number | null) => {
    if (result === now?.result && strokes === now.strokes && !now.conflict) return
    live.score(player.id, hole, result, strokes).then(() => setFailed(false), () => setFailed(true))
  }
  const pick = (v: string) => {
    if (v === 'X') set('picked_up', null)
    else if (v === 'C') set('cleared', null)
    else if (v) set('strokes', Number(v))
  }
  // Only Enter or the Save button keeps a keyboard choice. Moving away never does.
  const confirmTyped = () => { if (typed) pick(typed); setTyped(null) }
  const quick = Array.from({ length: 5 }, (_, i) => Math.max(1, par - 2) + i)
  const extra = player.strokes_received[hole]
  return (
    <fieldset className={`card !p-4 ${now?.conflict ? '!border-2 !border-danger' : now?.waiting ? '!border-2 !border-warn' : ''}`}>
      <legend className="sr-only">{player.name}, hole {hole}</legend>
      <div className="mb-3 flex items-center gap-3">
        <Avatar name={player.name} />
        <p className="min-w-0 flex-1"><span className="text-lg font-semibold">{player.name}</span><span className="hint block">{player.tee} tee, course handicap {player.course_handicap}{extra ? `, ${plural(Math.abs(extra), 'stroke')} ${extra > 0 ? 'received' : 'given back'}` : ''}</span></p>
        <p aria-live="polite" className="money grid size-16 shrink-0 place-items-center rounded-2xl bg-navy font-display text-4xl text-gold-light"><span className="sr-only">Score </span>{shown(now) ?? '–'}</p>
      </div>
      <div className="flex gap-1.5">
        {quick.map((n) => <button key={n} type="button" aria-pressed={value === n} aria-label={`${player.name} ${n}`} onClick={() => { setTyped(null); set('strokes', n) }} className={`min-h-13 min-w-0 flex-1 rounded-xl border-2 text-xl font-semibold ${value === n ? 'border-navy bg-navy text-canvas' : n === par ? 'border-gold bg-gold-light/15' : 'border-line bg-paper'}`}>{n}</button>)}
        <select aria-label={`Other score for ${player.name}`} className="field !min-h-13 !w-20 !px-2" value={typed ?? ''}
          onPointerDown={() => { byKey.current = false }}
          onKeyDown={(e) => { byKey.current = true; if (e.key === 'Enter') { e.preventDefault(); confirmTyped() } if (e.key === 'Escape') setTyped(null) }}
          onChange={(e) => { if (byKey.current) setTyped(e.target.value); else pick(e.target.value) }}>
          <option value="">More</option>{Array.from({ length: 20 }, (_, i) => i + 1).filter((n) => !quick.includes(n)).map((n) => <option key={n} value={n}>{n}</option>)}<option value="X">Picked up</option><option value="C">Clear</option>
        </select>
      </div>
      {typed && (
        <div role="status" className="mt-2 flex flex-wrap items-center gap-3 rounded-md bg-warn-bg p-3 text-sm text-warn">
          <span className="font-semibold">Not saved yet.</span>
          <button type="button" className="btn" onClick={confirmTyped}>Save {typed === 'X' ? 'picked up' : typed === 'C' ? 'as cleared' : typed} for {player.name}</button>
          <button type="button" className="btn-quiet" onClick={() => setTyped(null)}>Discard</button>
        </div>
      )}
      {now?.conflict && <p className="mt-2 text-sm font-semibold text-danger">Two scorers entered different scores. An organizer will choose.</p>}
      {failed && <p role="alert" className="mt-2 text-sm font-semibold text-danger">This score was not saved. This device's storage may be full. Write it down and try again.</p>}
    </fieldset>
  )
}

function Scoring({ round, live }: { round: Round; live: Live }) {
  const mine = round.players.filter((p) => p.can_score)
  const groups = [...new Set(mine.map((p) => p.group))].sort((a, b) => a - b)
  const [group, setGroup] = useState(() => round.players.find((p) => p.id === round.me)?.group ?? groups[0])
  const players = mine.filter((p) => p.group === group)
  const total = round.course.holes.length
  const [hole, setHole] = useState(() => round.course.holes.find((h) => players.some((p) => !shown(live.cell(p.id, h.number))))?.number ?? 1)
  const info = round.course.holes[hole - 1]
  if (!mine.length) return null
  const step = (label: string, Icon: typeof ChevronLeft, to: number, off: boolean) => <button type="button" className="grid size-13 place-items-center rounded-full border border-canvas/30 hover:border-gold-light hover:bg-canvas/10 disabled:opacity-30" aria-label={label} disabled={off} onClick={() => setHole(to)}><Icon size={24} aria-hidden /></button>
  return (
    <Section title="Keep score">
      <div className="mx-auto max-w-xl space-y-4">
        {groups.length > 1 && <Select label="Group" value={String(group)} onChange={(e) => setGroup(Number(e.target.value))} options={groups.map((g) => [String(g), `Group ${g}`] as const)} />}
        <div className="on-navy space-y-3 rounded-3xl bg-gradient-to-br from-navy-2 to-navy p-4 text-canvas shadow-lift">
          <div className="flex items-center justify-between">
            {step('Previous hole', ChevronLeft, hole - 1, hole === 1)}
            <div className="text-center" aria-live="polite"><p className="font-display text-5xl">Hole {hole}</p><p className="text-sm text-gold-light">Par {info.par}, stroke index {info.stroke_index}</p></div>
            {step('Next hole', ChevronRight, hole + 1, hole === total)}
          </div>
          <div aria-hidden className="flex gap-1">{round.course.holes.map((h) => <span key={h.number} className={`h-1.5 flex-1 rounded-full ${h.number === hole ? 'bg-gold-light' : players.every((p) => shown(live.cell(p.id, h.number))) ? 'bg-canvas/70' : 'bg-canvas/20'}`} />)}</div>
        </div>
        <SyncState live={live} />
        {players.map((p) => <PlayerScore key={`${p.id}-${hole}`} player={p} hole={hole} par={info.par} live={live} />)}
        {hole < total && <button type="button" className="btn w-full" onClick={() => setHole(hole + 1)}>Hole {hole + 1}</button>}
      </div>
    </Section>
  )
}

function CellHistory({ round, player, hole, onClose, changed }: { round: Round; player: RoundPlayer; hole: number; onClose: () => void; changed: () => void }) {
  const query = useApi<{ id: string; kind: string; result: string; strokes: number | null; reason: string | null; by: string; recorded_at: string }[]>(`/api/rounds/${round.id}/score-events?player_id=${player.id}&hole=${hole}`, round.trip_id)
  const clash = round.conflicts.find((c) => c.player_id === player.id && c.hole === hole)
  const [choice, setChoice] = useState('strokes')
  const settle = useAction((d: FormData) => api.post(`/api/score-conflicts/${clash?.id}:resolve`, { result: choice, strokes: choice === 'strokes' ? Number(text(d, 'strokes')) : null, reason: text(d, 'reason') }), round.trip_id, () => { changed(); onClose() })
  return (
    <Dialog title={`${player.name}, hole ${hole}`} onClose={onClose}>
      <Load query={query}>{(rows) => rows.length === 0 ? <Empty title="Nothing sent yet" /> : <ol className="space-y-3 text-sm">{rows.map((e) => <li key={e.id} className="border-l-2 border-gold pl-3"><p className="font-semibold">{e.result === 'strokes' ? e.strokes : e.result === 'picked_up' ? 'Picked up' : 'Cleared'}</p>{e.reason && <p>{e.reason}</p>}<p className="hint">{e.by}, {moment(e.recorded_at)}</p></li>)}</ol>}</Load>
      {clash && round.can.resolve && (
        <Form onSubmit={(d) => settle.mutate(d)}>
          <Select label="Correct result" value={choice} onChange={(e) => setChoice(e.target.value)} options={[['strokes', 'Strokes'], ['picked_up', 'Picked up'], ['cleared', 'No score']]} />
          {choice === 'strokes' && <Input label="Strokes" name="strokes" type="number" min={1} max={20} required />}
          <TextArea label="How was this settled?" name="reason" maxLength={1000} required minLength={5} />
          <Submit action={settle}>Settle this score</Submit>
        </Form>
      )}
    </Dialog>
  )
}

function Scorecard({ round, live }: { round: Round; live: Live }) {
  const [open, setOpen] = useState<{ player: RoundPlayer; hole: number } | null>(null)
  const halves = [round.course.holes.slice(0, 9), round.course.holes.slice(9)].filter((h) => h.length)
  return (
    <Section title="Scorecard" note="Choose a score to see who entered it. A circle is under par, a square over.">
      {halves.map((holes, i) => (
        <div key={i} className="card overflow-x-auto !p-0" tabIndex={0} role="region" aria-label={i ? 'Back nine' : 'Front nine'}>
          <table className="w-full min-w-[42rem] text-center text-sm">
            <thead className="bg-navy text-canvas"><tr><th scope="col" className="sticky left-0 bg-navy px-4 py-2 text-left">Hole</th>{holes.map((h) => <th key={h.number} scope="col" className="w-12">{h.number}</th>)}<th scope="col" className="w-16">Total</th></tr></thead>
            <tbody className="divide-y divide-line">
              <tr className="text-ink-3"><th scope="row" className="sticky left-0 bg-paper px-4 py-2 text-left font-normal">Par</th>{holes.map((h) => <td key={h.number}>{h.par}</td>)}<td>{holes.reduce((n, h) => n + h.par, 0)}</td></tr>
              {round.players.map((p) => {
                const cells = holes.map((h) => ({ h, c: live.cell(p.id, h.number) }))
                return <tr key={p.id}><th scope="row" className="sticky left-0 bg-paper px-4 py-2 text-left font-semibold">{p.name}{p.withdrawn && <span className="hint block">Withdrew</span>}</th>
                  {cells.map(({ h, c }) => <td key={h.number} className={c?.conflict ? 'bg-danger-bg' : c?.waiting ? 'bg-warn-bg' : ''}><button type="button" className="min-h-11 w-full font-semibold hover:bg-stone" aria-label={`${p.name} hole ${h.number}: ${c?.conflict ? 'conflict' : shown(c) ?? 'no score'}${c?.waiting ? ', not sent yet' : ''}`} onClick={() => setOpen({ player: p, hole: h.number })}><span className={`mx-auto grid size-7 place-items-center ${c?.result !== 'strokes' || c.conflict ? '' : c.strokes! < h.par ? 'rounded-full border-2 border-gold' : c.strokes! > h.par ? 'rounded-sm border border-line-strong' : ''}`}>{shown(c) ?? '·'}</span></button></td>)}
                  <td className="font-semibold">{cells.reduce((n, { c }) => n + (c?.result === 'strokes' && !c.conflict ? c.strokes! : 0), 0) || ''}</td></tr>
              })}
            </tbody>
          </table>
        </div>
      ))}
      {open && <CellHistory round={round} {...open} onClose={() => setOpen(null)} changed={() => void live.sync()} />}
    </Section>
  )
}

function RulesDialog({ round, onClose, changed }: { round: Round; onClose: () => void; changed: () => void }) {
  const base = `/api/trips/${round.trip_id}`
  const roster = useApi<Person[]>(`${base}/roster`, round.trip_id)
  const handicaps = useApi<Handicap[]>(`${base}/handicaps`, round.trip_id)
  const playing = round.players.filter((p) => !p.withdrawn)
  const [rules, setRules] = useState<RulesState>({ players: playing.map((p) => ({ participant_id: p.id, tee: p.tee, team: p.team, group: p.group })), games: toGames(round.ruleset.games, playing.length) })
  const save = useAction((d: FormData) => api.post(`/api/rounds/${round.id}/ruleset-versions`, { ...rules, effective_from_hole: Number(text(d, 'from')), reason: text(d, 'reason') }), round.trip_id, () => { changed(); onClose() })
  return (
    <Dialog title="Change players or games" onClose={onClose} wide>
      <Load query={roster}>{(people) => (
        <Form onSubmit={(d) => save.mutate(d)}>
          <Input label="Starting from hole" name="from" type="number" min={1} max={round.course.holes.length} required defaultValue={1} hint="Earlier holes keep the rules they were played under." />
          <RulesFields value={rules} onChange={setRules} course={round.course} people={people.filter((p) => p.role !== 'guest' && p.role !== 'spectator')} handicaps={handicaps.data ?? []} />
          <TextArea label="Reason players will see" name="reason" maxLength={1000} required minLength={5} />
          <Submit action={save} disabled={!rules.players.length}>Save changes</Submit>
        </Form>)}</Load>
    </Dialog>
  )
}

function Manage({ round, live }: { round: Round; live: Live }) {
  const [open, setOpen] = useState<null | 'rules' | 'reopen'>(null)
  const act = useAction((path: string) => api.post(`/api/rounds/${round.id}${path}`), round.trip_id, () => void live.sync())
  const reopen = useAction((d: FormData) => api.post(`/api/rounds/${round.id}:reopen`, { reason: text(d, 'reason') }), round.trip_id, () => { setOpen(null); void live.sync() })
  const blockers = [round.conflicts.length && `${plural(round.conflicts.length, 'score')} to settle: ${round.conflicts.map((c) => `${c.name}, hole ${c.hole}`).join('; ')}`, round.missing.length && `${plural(round.missing.length, 'score')} missing`, live.waiting.length && `${plural(live.waiting.length, 'score')} on this device not sent`].filter(Boolean)
  return (
    <Section title="Organizer">
      <div className="card space-y-4">
        {round.status === 'live' && blockers.length > 0 && <Notice tone={round.conflicts.length ? 'warn' : 'plain'} title="Before this round can be final"><ul className="list-disc pl-5">{blockers.map((b) => <li key={String(b)}>{b}</li>)}</ul></Notice>}
        <div className="flex flex-wrap gap-3">
          {round.status === 'setup' && round.can.manage && <button type="button" className="btn" disabled={act.isPending} onClick={() => act.mutate(':start')}>Start the round</button>}
          {round.status === 'live' && round.can.finalize && <button type="button" className="btn" disabled={act.isPending || blockers.length > 0} onClick={() => act.mutate(':finalize')}>Make results final</button>}
          {round.status !== 'finalized' && round.can.rules && <button type="button" className="btn-quiet" onClick={() => setOpen('rules')}>Change players or games</button>}
          {round.status === 'finalized' && round.can.finalize && <button type="button" className="btn-quiet" onClick={() => setOpen('reopen')}>Reopen to correct a score</button>}
        </div>
        <Problem error={act.error} />
        {round.ruleset.history.length > 1 && <details className="text-sm"><summary className="min-h-11 py-2 font-semibold">Rule changes</summary><ul className="space-y-2">{round.ruleset.history.map((v) => <li key={v.version}>Version {v.version}, from hole {v.effective_from_hole}{v.reason && `: ${v.reason}`} <span className="hint">({moment(v.at)})</span></li>)}</ul></details>}
      </div>
      {open === 'rules' && <RulesDialog round={round} onClose={() => setOpen(null)} changed={() => void live.sync()} />}
      {open === 'reopen' && <Dialog title="Reopen this round" onClose={() => setOpen(null)}><Form onSubmit={(d) => reopen.mutate(d)}><Notice>The current result is kept in the history. Everyone is told, with your reason.</Notice><TextArea label="Reason" name="reason" maxLength={1000} required minLength={5} /><Submit action={reopen}>Reopen</Submit></Form></Dialog>}
    </Section>
  )
}

function Content({ live, tripId }: { live: Live; tripId: string }) {
  const { round } = live
  if (!round) {
    if (live.offline) return <Empty title="This round is not on this device yet">Open it once with a connection, and it will work without one.</Empty>
    return live.error ? <><Problem error={live.error} /><Link to={`/trips/${tripId}/play`} className="btn-quiet mt-4">Back to rounds</Link></> : <Loading />
  }
  const name = (id: string) => round.players.find((p) => p.id === id)?.name ?? 'A golfer'
  return (
    <div className="space-y-12">
      {live.error ? <Problem error={live.error} /> : null}
      {live.refused.length > 0 && (
        <Notice tone="danger" title="These scores were not accepted">
          <p>They are still on this device. Note them down or ask an organizer before removing them.</p>
          <ul>{live.refused.map((q) => <li key={q.id} className="flex flex-wrap items-center justify-between gap-3">{name(q.player_id)}, hole {q.hole}: {q.strokes ?? q.result.replace('_', ' ')}. {q.refused}<button type="button" className="link min-h-11" onClick={() => void live.discard(q.id)}>Remove</button></li>)}</ul>
        </Notice>
      )}
      {live.offline && round.status !== 'live' && <Notice tone="warn">No connection. This is the last version saved on this device.</Notice>}
      {round.status === 'setup' && <Notice>This round has not started. {live.offline ? '' : 'It is now saved on this device, so scoring will work without a signal once it starts.'}</Notice>}
      {round.status === 'live' && <Scoring round={round} live={live} />}
      {round.status === 'setup' && live.offline && round.scorable && (
        <>
          <Notice tone="warn">No signal. If the round has started, enter scores here: they are kept on this device and sent when you are back online.</Notice>
          <Scoring round={{ ...round, players: round.players.map((p) => ({ ...p, can_score: p.may_score })) }} live={live} />
        </>
      )}
      <Section title={round.official ? 'Final results' : 'Standings'} note={round.official ? undefined : live.offline || live.waiting.length ? 'Unofficial. Updates when your scores have been sent.' : 'Unofficial until the round is final.'}>
        {round.results === null ? <Notice>Standings are hidden until this round is final.</Notice> : round.results.length ? <Results games={round.results} /> : <Empty title="No games on this round" />}
      </Section>
      <Scorecard round={round} live={live} />
      {(round.can.manage || round.can.finalize) && <Manage round={round} live={live} />}
    </div>
  )
}

function RoundView({ tripId, roundId, userId }: { tripId: string; roundId: string; userId: string }) {
  const live = useRound(roundId, userId)
  const r = live.round
  return (
    <>
      <div className="on-navy relative isolate overflow-hidden bg-navy text-canvas">
        {r && <Photo scene={coverFor(roundId, r.course.name)} later eager className="-z-20" />}
        <div aria-hidden className="shade absolute inset-0 -z-10" />
        <div className="mx-auto max-w-[1280px] px-4 pb-7 pt-5 sm:px-8">
        <Link to={`/trips/${tripId}/play`} className="inline-flex min-h-11 items-center gap-2 text-sm text-mist hover:underline"><ArrowLeft size={16} aria-hidden /> All rounds</Link>
        <div className="flex flex-wrap items-center gap-3"><h1 className="text-3xl sm:text-4xl">{r?.name ?? 'Round'}</h1>{r && <Badge tone={r.status === 'finalized' ? 'good' : 'gold'}>{{ setup: 'Not started', live: 'Live', finalized: 'Final' }[r.status]}</Badge>}{r?.course.is_synthetic && <Badge tone="warn">Sample course</Badge>}</div>
        {r && <p className="mt-1 text-mist">{r.course.name}, {day(r.play_date)}</p>}
      </div></div>
      <main className="mx-auto max-w-[1280px] px-4 py-8 sm:px-8"><Content live={live} tripId={tripId} /></main>
    </>
  )
}

export default function RoundPage() {
  const { tripId = '', roundId = '' } = useParams()
  const userId = useAuthStore((s) => s.user?.id)
  return userId ? <RoundView key={roundId} tripId={tripId} roundId={roundId} userId={userId} /> : null
}
