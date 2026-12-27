import { useState } from 'react'
import { ArrowRight, CalendarDays, Flag, Gauge, MapPin, Trophy } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'

import { api, useAction, useApi } from '../../lib/api'
import { day, today, words, optional, text } from '../../lib/format'
import { Badge, Check, Dialog, Empty, Form, Input, Load, Notice, Section, Select, Submit } from '../../ui'
import GameRules from './GameRules'
import Results from './Results'
import RulesFields from './RulesFields'
import type { RulesState } from './setup'
import { useTrip } from './TripLayout'
import { Avatar, IconChip } from '../../ui/kit'
import { Photo } from '../../ui/Photo'
import { SCENES, coverFor } from '../../ui/photos'
import type { Course, GameResult, Handicap, Person, RoundBrief } from './types'

const STATUS = { setup: ['Not started', 'plain'], live: ['Live', 'gold'], finalized: ['Final', 'good'] } as const

/** A new course, or a corrected card for one already listed. Rounds already set up keep the card they used. */
function CourseForm({ course, onClose }: { course?: Course; onClose: () => void }) {
  const { base, id } = useTrip()
  const [count, setCount] = useState(18)
  const add = useAction((d: FormData) => api.post(course ? `/api/courses/${course.id}/versions` : `${base}/courses`, {
    ...(course ? {} : { name: text(d, 'name'), location: optional(d, 'location') }), source: text(d, 'source'), is_synthetic: d.has('is_synthetic'),
    holes: Array.from({ length: count }, (_, i) => ({ number: i + 1, par: Number(text(d, `par${i + 1}`)), stroke_index: Number(text(d, `si${i + 1}`)) })),
    tees: [1, 2, 3].filter((n) => text(d, `tee${n}`)).map((n) => ({ name: text(d, `tee${n}`), rating: text(d, `rating${n}`), slope: Number(text(d, `slope${n}`)), yards: Number(text(d, `yards${n}`)) || null })),
  }), id, onClose)
  return (
    <Dialog title={course ? `New card for ${course.name}` : 'Add a course'} onClose={onClose} wide>
      <Form onSubmit={(d) => add.mutate(d)}>
        <div className="grid gap-4 sm:grid-cols-2">
          {!course && <><Input label="Course" name="name" maxLength={150} required minLength={2} /><Input label="Location" name="location" maxLength={300} /></>}
          <Input label="Scorecard source" name="source" maxLength={200} required minLength={3} placeholder="Printed card, May 2027" />
          <Select label="Holes" value={String(count)} onChange={(e) => setCount(Number(e.target.value))} options={[['18', '18'], ['9', '9']]} />
        </div>
        <Check label="This is sample data, not the real scorecard" name="is_synthetic" />
        <fieldset><legend className="mb-2 font-display text-xl">Tees</legend>
          {[1, 2, 3].map((n) => <div key={n} className="mb-3 grid grid-cols-2 gap-3 sm:grid-cols-4"><Input label={`Tee ${n}`} name={`tee${n}`} maxLength={40} required={n === 1} /><Input label="Rating" name={`rating${n}`} type="number" step="0.1" min={25} max={85} required={n === 1} /><Input label="Slope" name={`slope${n}`} type="number" min={55} max={155} required={n === 1} /><Input label="Yards" name={`yards${n}`} type="number" min={500} max={9000} /></div>)}
        </fieldset>
        <fieldset><legend className="mb-2 font-display text-xl">Scorecard</legend>
          <div className="grid gap-x-8 sm:grid-cols-2">{Array.from({ length: count }, (_, i) => i + 1).map((n) => (
            <div key={n} className="flex items-center gap-3 border-b border-line py-2"><span className="w-16 font-semibold">Hole {n}</span>
              <input aria-label={`Hole ${n} par`} name={`par${n}`} className="field" type="number" min={3} max={6} required placeholder="Par" />
              <input aria-label={`Hole ${n} stroke index`} name={`si${n}`} className="field" type="number" min={1} max={count} required placeholder="Index" /></div>))}</div>
        </fieldset>
        <Submit action={add}>{course ? 'Save new card' : 'Add course'}</Submit>
      </Form>
    </Dialog>
  )
}

function HandicapForm({ people, onClose }: { people: Person[] | null; onClose: () => void }) {
  const { base, id, access } = useTrip()
  const [method, setMethod] = useState('official_index')
  // Starts on someone else when there is someone else: that is what "Set another" is for.
  // Worked out while drawing, so a list that arrives after the popup opens is still handled.
  const [picked, setGolfer] = useState('')
  const golfer = picked || ((people?.find((p) => p.participant_id !== access.participant_id) ?? people?.[0])?.participant_id ?? '')
  // The same rule the server applies: an adjustment, or a handicap for anyone but yourself, is explained.
  const explain = method === 'adjusted' || (people !== null && golfer !== access.participant_id)
  const enough = (box: HTMLInputElement) => box.setCustomValidity(box.value.trim().length < 5 ? 'Give a reason of at least 5 characters' : '')
  const save = useAction((d: FormData) => api.post(`${base}/handicaps`, {
    participant_id: optional(d, 'participant_id'), index: text(d, 'index'), source: text(d, 'source'), method, effective_date: text(d, 'effective_date'), adjustment_reason: optional(d, 'adjustment_reason'),
  }), id, onClose)
  return (
    <Dialog title={people ? 'Set a handicap' : 'My handicap'} onClose={onClose}>
      <Form onSubmit={(d) => save.mutate(d)}>
        {people && <Select label="Golfer" name="participant_id" value={golfer} onChange={(e) => setGolfer(e.target.value)} options={people.map((p) => [p.participant_id, p.name] as const)} />}
        <Input label="Handicap index" name="index" type="number" min={-10} max={54} step="0.1" required hint="Use a minus sign for a plus handicap." />
        <Select label="Type" value={method} onChange={(e) => setMethod(e.target.value)} options={[['official_index', 'Official index'], ['self_reported', 'Self-reported'], ...(people ? [['adjusted', 'Adjusted by the organizer'] as const] : [])]} />
        <Input label="Source" name="source" maxLength={200} required minLength={2} placeholder="GHIN, club, last five rounds" />
        <Input label="As of" name="effective_date" type="date" required max={today()} defaultValue={today()} />
        {explain && <Input label={method === 'adjusted' ? 'Reason for the adjustment' : 'Reason'} name="adjustment_reason" maxLength={1000} required minLength={5}
          onChange={(e) => enough(e.currentTarget)} hint="Kept in the handicap history." />}
        <Submit action={save}>Save handicap</Submit>
      </Form>
    </Dialog>
  )
}

function RoundForm({ courses, people, handicaps, onClose }: { courses: Course[]; people: Person[]; handicaps: Handicap[]; onClose: () => void }) {
  const { base, id, trip } = useTrip()
  const navigate = useNavigate()
  const [courseId, setCourseId] = useState(courses[0].id)
  const course = courses.find((c) => c.id === courseId)!
  const start = (c: Course): RulesState => ({
    players: people.filter((p) => p.rsvp_status === 'confirmed').map((p, i) => ({ participant_id: p.participant_id, tee: c.tees[0].name, team: '', group: Math.floor(i / 4) + 1 })),
    games: [{ key: 'game1', type: 'stroke', title: 'Net stroke play', allowance: 100, tie: 'shared', carry: true, mode: 'best_ball', count: 1, players: null }],
  })
  const [rules, setRules] = useState(() => start(course))
  const save = useAction((d: FormData) => api.post<{ id: string }>(`${base}/rounds`, { name: text(d, 'name'), course_id: courseId, play_date: text(d, 'play_date'), reveal: d.has('hide') ? 'after_final' : 'live', ...rules }), id, (r) => navigate(`/trips/${id}/play/${r.id}`))
  return (
    <Dialog title="Set up a round" onClose={onClose} wide>
      <Form onSubmit={(d) => save.mutate(d)}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label="Round name" name="name" maxLength={150} required minLength={2} placeholder="Saturday at the lake" />
          <Input label="Date" name="play_date" type="date" required defaultValue={trip?.start_date ?? today()} />
          <Select label="Course" value={courseId} onChange={(e) => { setCourseId(e.target.value); const next = courses.find((c) => c.id === e.target.value)!; setRules({ ...rules, players: rules.players.map((p) => ({ ...p, tee: next.tees[0].name })) }) }} options={courses.map((c) => [c.id, c.name] as const)} />
        </div>
        <Check label="Hide standings until the round is final" name="hide" />
        <RulesFields value={rules} onChange={setRules} course={course} people={people} handicaps={handicaps} />
        <Submit action={save} disabled={rules.players.length === 0}>Create round</Submit>
      </Form>
    </Dialog>
  )
}

function Rounds() {
  const { base, id, can } = useTrip()
  const manage = can('golf_round:manage')
  const seesHandicaps = can('score:submit') || manage
  const rounds = useApi<RoundBrief[]>(`${base}/rounds`, id)
  const courses = useApi<Course[]>(`${base}/courses`, id)
  const handicaps = useApi<Handicap[]>(seesHandicaps ? `${base}/handicaps` : null, id)
  const roster = useApi<Person[]>(`${base}/roster`, id)
  const [open, setOpen] = useState<null | 'round' | 'course' | 'mine' | 'handicap'>(null)
  const [recard, setRecard] = useState<Course | null>(null)
  const people = (roster.data ?? []).filter((p) => p.role !== 'guest' && p.role !== 'spectator')
  const latest = [...Map.groupBy(handicaps.data ?? [], (h) => h.participant_id).values()].map((rows) => rows.reduce((a, b) => (b.effective_date > a.effective_date ? b : a)))
  return (
    <>
      <Section icon={CalendarDays} title="Rounds" action={manage && <button type="button" className="btn" disabled={!courses.data?.length || !roster.data || !handicaps.data} onClick={() => setOpen('round')}>Set up a round</button>}>
        {manage && courses.data?.length === 0 && <Notice>Add a course first, then set up a round on it.</Notice>}
        <Load query={rounds}>
          {(list) => list.length === 0 ? <Empty title="No rounds yet" /> : (
            <ul className="stagger grid gap-5 md:grid-cols-2 lg:grid-cols-3">
              {list.map((r) => { const [label, tone] = STATUS[r.status as keyof typeof STATUS]; return (
                <li key={r.id}><Link to={`/trips/${id}/play/${r.id}`} className="group lift flex h-full flex-col overflow-hidden rounded-2xl border border-line bg-paper shadow-card">
                  <span className="relative block h-32 overflow-hidden bg-navy-2">
                    <Photo scene={r.status === 'finalized' ? SCENES.flag : coverFor(r.id, r.course)} sizes="(min-width: 768px) 400px, 100vw" className="transition-transform duration-700 group-hover:scale-110" />
                    <span className="absolute left-4 top-4"><Badge tone={tone}>{label}</Badge></span>
                  </span>
                  <span className="flex flex-1 items-center justify-between gap-4 p-5">
                    <span className="space-y-1"><span className="block font-display text-2xl group-hover:underline">{r.name}</span><span className="hint flex items-center gap-1.5"><MapPin size={14} aria-hidden className="text-gold" />{r.course}, {day(r.play_date)}</span></span>
                    <span aria-hidden className="grid size-11 shrink-0 place-items-center rounded-full bg-navy text-gold-light transition-transform group-hover:translate-x-1"><ArrowRight size={18} /></span>
                  </span>
                </Link></li>) })}
            </ul>
          )}
        </Load>
      </Section>
      <div className="grid gap-12 lg:grid-cols-2">
        {seesHandicaps && <Section icon={Gauge} title="Handicaps" action={<div className="flex gap-3">{can('handicap:manage_own') && <button type="button" className="btn-quiet" onClick={() => setOpen('mine')}>Set mine</button>}{manage && <button type="button" className="btn-quiet" onClick={() => setOpen('handicap')}>Set another</button>}</div>}>
          <Load query={handicaps}>{() => latest.length === 0 ? <Empty title="No handicaps yet" /> : <ul className="card divide-y divide-line !py-1">{latest.map((h) => <li key={h.id} className="flex items-center gap-3 py-3"><Avatar name={h.name} /><span className="min-w-0 flex-1"><span className="font-semibold">{h.name}</span><span className="hint block">{words(h.method)}, {h.source}, {day(h.effective_date)}{h.adjustment_reason && `. ${h.adjustment_reason}`}</span></span><span className="money grid min-h-12 min-w-16 place-items-center rounded-xl bg-navy px-2 font-display text-2xl text-gold-light">{h.index}</span></li>)}</ul>}</Load>
        </Section>}
        <Section icon={Flag} title="Courses" action={manage && <button type="button" className="btn-quiet" onClick={() => setOpen('course')}>Add a course</button>}>
          <Load query={courses}>{(list) => list.length === 0 ? <Empty title="No courses yet" /> : <ul className="space-y-4">{list.map((c) => <li key={c.id} className="card flex gap-4 !p-4"><IconChip icon={Flag} tone="navy" /><div className="min-w-0"><p className="font-semibold">{c.name} {c.is_synthetic && <Badge tone="warn">Sample data</Badge>}</p><p className="hint">{c.location && `${c.location}. `}Par {c.par}, {c.holes.length} holes. {c.tees.map((t) => `${t.name} ${t.rating}/${t.slope}`).join(', ')}. Source: {c.source}</p>{manage && <button type="button" className="btn-quiet mt-2" onClick={() => setRecard(c)}>New card version<span className="sr-only"> of {c.name}</span></button>}</div></li>)}</ul>}</Load>
        </Section>
      </div>
      <GameRules />
      {open === 'course' && <CourseForm onClose={() => setOpen(null)} />}
      {recard && <CourseForm course={recard} onClose={() => setRecard(null)} />}
      {(open === 'mine' || open === 'handicap') && <HandicapForm people={open === 'mine' ? null : people} onClose={() => setOpen(null)} />}
      {open === 'round' && courses.data && <RoundForm courses={courses.data} people={people} handicaps={latest} onClose={() => setOpen(null)} />}
    </>
  )
}

interface Board { rounds: { name: string; play_date: string; status: string; results_hidden: boolean; games: GameResult[] }[] }

function Leaderboard() {
  const { base, id } = useTrip()
  const board = useApi<Board>(`${base}/leaderboard`, id)
  return (
    <Section icon={Trophy} title="Leaderboard">
      <Load query={board}>
        {(b) => b.rounds.length === 0 ? <Empty title="Standings appear once a round starts" /> : (
          <div className="space-y-8">{b.rounds.map((r, i) => (
            <div key={i} className="space-y-4"><p className="font-semibold">{r.name}, {day(r.play_date)} <Badge tone={r.status === 'finalized' ? 'good' : 'gold'}>{r.status === 'finalized' ? 'Final' : 'Live, unofficial'}</Badge></p>
              {r.results_hidden ? <Notice>Standings are hidden until this round is final.</Notice> : <Results games={r.games} />}</div>))}</div>
        )}
      </Load>
    </Section>
  )
}

export default function PlayTab() {
  const { can } = useTrip()
  return <div className="space-y-12">{can('golf_round:view') && <Rounds />}{can('game:view') && <Leaderboard />}</div>
}
