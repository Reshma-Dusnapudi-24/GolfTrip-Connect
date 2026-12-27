import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Archive as ArchiveIcon, BookOpen, CalendarDays, Images, PenLine, Trophy, Users, Vote } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { apiClient } from '../../api/client'
import { api, fetchBlob, useAction, useApi } from '../../lib/api'
import { day, money, plural, optional, text } from '../../lib/format'
import { Badge, Check, Dialog, Empty, Form, Input, Load, Notice, Problem, Section, Submit, TextArea } from '../../ui'
import Results from './Results'
import { useTrip } from './TripLayout'
import { Avatar, AvatarStack } from '../../ui/kit'
import { Photo as Picture } from '../../ui/Photo'
import { SCENES, coverFor } from '../../ui/photos'
import type { Archive, Media, Recap } from './types'

function Photo({ photo }: { photo: Media }) {
  const { id } = useTrip()
  const blob = useQuery({ queryKey: [id, 'photo', photo.id], queryFn: () => fetchBlob(`/api/media/${photo.id}`), staleTime: Infinity })
  const [url, setUrl] = useState<string>()
  useEffect(() => {
    if (!blob.data) return
    const next = URL.createObjectURL(blob.data)
    // eslint-disable-next-line react-hooks/set-state-in-effect -- an object URL must be created and released with the element
    setUrl(next)
    return () => URL.revokeObjectURL(next)
  }, [blob.data])
  return <div className="group overflow-hidden rounded-lg bg-stone shadow-card" style={{ aspectRatio: '4 / 3' }}>{url && <img src={url} alt={photo.caption ?? `Trip photo added by ${photo.by}`} className="rise size-full object-cover transition-transform duration-500 group-hover:scale-105" />}</div>
}

function Photos() {
  const { base, id, can } = useTrip()
  const media = useApi<Media[]>(`${base}/media`, id)
  const [adding, setAdding] = useState(false)
  const [removing, setRemoving] = useState<Media | null>(null)
  const add = useAction((d: FormData) => apiClient.post(`${base}/media`, d, { timeout: 120_000 }), id, () => setAdding(false))
  const select = useAction((m: Media) => api.put(`/api/media/${m.id}/selected`, { selected: !m.selected }), id)
  const remove = useAction((mid: string) => api.del(`/api/media/${mid}`), id, () => setRemoving(null))
  return (
    <Section icon={Images} title="Photos" note="Location data is removed from every photo." action={can('memory:contribute') && <button type="button" className="btn-quiet" onClick={() => setAdding(true)}>Add a photo</button>}>
      <Problem error={select.error} />
      <Load query={media}>
        {(list) => list.length === 0 ? <Empty icon={Images} title="No photos yet">Share a moment from the course or the table.</Empty> : (
          <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {list.map((m) => <li key={m.id} className="space-y-2"><Photo photo={m} /><p className="text-sm">{m.caption && <span className="font-semibold">{m.caption}. </span>}<span className="text-ink-3">{m.by}</span></p>
              <div className="flex items-center justify-between text-sm">{can('memory:manage') ? <Check label="In the trip story" checked={m.selected} onChange={() => select.mutate(m)} /> : <span />}{m.can_delete && <button type="button" className="link min-h-11" onClick={() => setRemoving(m)}>Delete</button>}</div></li>)}
          </ul>
        )}
      </Load>
      {adding && <Dialog title="Add a photo" onClose={() => setAdding(false)}><Form onSubmit={(d) => add.mutate(d)}><Input label="Photo" name="file" type="file" accept="image/jpeg,image/png,image/webp" required /><Input label="Caption" name="caption" maxLength={300} /><Notice>Everyone on the trip can see it. Only add photos people are happy to share.</Notice><Submit action={add}>Add photo</Submit></Form></Dialog>}
      {removing && <Dialog title="Delete this photo?" onClose={() => setRemoving(null)}><p>It is removed for everyone and cannot be brought back.</p><Problem error={remove.error} /><button type="button" className="btn-danger" disabled={remove.isPending} onClick={() => remove.mutate(removing.id)}>Delete photo</button></Dialog>}
    </Section>
  )
}

function Story({ recap }: { recap: Recap }) {
  return (
    <div className="space-y-6">
      {recap.sections.map((s) => <div key={s.heading}><h3 className="text-2xl">{s.heading}</h3>{s.intro && <p className="mt-1 text-lg text-ink-2">{s.intro}</p>}<ul className="mt-3 space-y-2">{s.facts.map((f) => <li key={f.id} className="border-l-2 border-gold pl-4">{f.text}</li>)}</ul></div>)}
      {recap.organizer_note && <blockquote className="font-display text-xl">{recap.organizer_note}</blockquote>}
      <p className="hint">{recap.generator === 'template' ? 'Put together from trip records without AI' : `Linking text drafted by AI (${recap.generator}). Every fact comes from trip records`}{recap.status === 'approved' ? ', and approved by an organizer.' : '.'}</p>
    </div>
  )
}

function RecapReview() {
  const { base, id } = useTrip()
  const recaps = useApi<Recap[]>(`${base}/recaps`, id)
  const draft = useAction(() => apiClient.post(`${base}/recaps`, undefined, { timeout: 180_000 }), id)
  const review = useAction(({ recap, approve, note }: { recap: string; approve: boolean; note: string | null }) => api.post(`/api/recaps/${recap}:review`, { approve, organizer_note: note }), id)
  return (
    <Section icon={PenLine} title="Recap draft" note="Golfers only see a recap after you approve it." action={<button type="button" className="btn-quiet" disabled={draft.isPending} onClick={() => draft.mutate()}>{draft.isPending ? 'Writing a draft, about a minute' : 'Write a new draft'}</button>}>
      <Problem error={draft.error} />
      <Load query={recaps}>{(list) => {
        const latest = list[0]
        if (!latest) return <Empty title="No draft yet">The draft uses final results and decisions only. It never includes money, travel or private notes.</Empty>
        if (latest.status !== 'draft') return <p className="hint">Version {latest.version} was {latest.status}.</p>
        return <div className="card space-y-6"><Badge tone="warn">Draft, version {latest.version}</Badge><Story recap={latest} />
          <details className="text-sm"><summary className="min-h-11 py-2 font-semibold">Where each fact comes from</summary><ul className="space-y-1">{latest.facts.map((f) => <li key={f.id}>{f.text} <span className="hint">({f.source.split(':')[0].replace('_', ' ')})</span></li>)}</ul></details>
          <Form onSubmit={(d) => review.mutate({ recap: latest.id, approve: true, note: optional(d, 'note') })}><TextArea label="Add your own words" name="note" maxLength={1000} /><Submit action={review}>Approve and share</Submit></Form>
          <button type="button" className="btn-quiet" disabled={review.isPending} onClick={() => review.mutate({ recap: latest.id, approve: false, note: null })}>Reject this draft</button></div>
      }}</Load>
    </Section>
  )
}

function NextTrip() {
  const { base, trip } = useTrip()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const start = useAction((d: FormData) => api.post<{ id: string }>(`${base}:start-next`, { name: text(d, 'name') }), 'app', (r) => navigate(`/trips/${r.id}`))
  return (
    <section className="on-navy space-y-3 rounded-xl bg-navy p-6 text-canvas sm:p-8">
      <h2 className="text-3xl">Ready for the next one?</h2>
      <p className="max-w-2xl text-mist">Start a new trip with the same golfers invited. Votes, money, travel and handicaps do not carry over.</p>
      <button type="button" className="btn" onClick={() => setOpen(true)}>Start the next trip</button>
      {open && <Dialog title="Start the next trip" onClose={() => setOpen(false)}><Form onSubmit={(d) => start.mutate(d)}><Input label="Trip name" name="name" maxLength={150} required minLength={2} defaultValue={trip ? `${trip.name}, next year` : ''} /><Submit action={start}>Create trip</Submit></Form></Dialog>}
    </section>
  )
}

export default function MemoriesTab() {
  const { base, id, can, access } = useTrip()
  const archive = useApi<Archive>(`${base}/archive`, id)
  const done = access.status === 'completed' || access.status === 'closed'
  return (
    <div className="space-y-12">
      <Load query={archive}>
        {(a) => <>
          {a.recap && (
            <section aria-label="Trip recap" className="card overflow-hidden !p-0">
              <div className="on-navy relative isolate overflow-hidden px-6 py-10 text-canvas sm:px-10 sm:py-14">
                <Picture scene={coverFor(id, a.trip.destination)} later sizes="1216px" className="-z-20" />
                <div aria-hidden className="shade absolute inset-0 -z-10" />
                <p className="text-xs font-semibold uppercase tracking-[0.14em] text-gold-light">The story of the trip</p>
                <p className="mt-2 font-display text-4xl sm:text-5xl">{a.trip.destination ?? 'Good times, remembered'}</p>
                <p className="mt-4 flex flex-wrap items-center gap-3"><AvatarStack names={a.golfers} max={8} size="md" /></p>
              </div>
              <div className="p-6 sm:p-10"><Story recap={a.recap} /></div>
            </section>
          )}
          <Section icon={Trophy} title="Champions">
            {a.champions.games.length === 0 ? <Empty title="No champions yet">Winners appear here when a round is final.</Empty> : <>
              {a.champions.most_wins && (
                <div className="on-navy relative isolate flex flex-wrap items-center gap-5 overflow-hidden rounded-2xl p-6 text-canvas shadow-lift sm:p-8">
                  <Picture scene={SCENES.flag} sizes="1216px" className="-z-20" />
                  <div aria-hidden className="shade absolute inset-0 -z-10" />
                  <span aria-hidden className="grid size-16 shrink-0 place-items-center rounded-full bg-gold-light text-navy"><Trophy size={30} /></span>
                  <p className="font-display text-3xl">{a.champions.most_wins.names.join(' and ')}, {plural(a.champions.most_wins.count, 'win')}</p>
                </div>
              )}
              <ul className="stagger grid gap-4 md:grid-cols-2 lg:grid-cols-3">{a.champions.games.map((g, i) => (
                <li key={i} className="card flex flex-col gap-3 !p-5">
                  <p className="flex items-start gap-2 text-sm"><Trophy size={16} aria-hidden className="mt-0.5 shrink-0 text-gold" /><span><span className="font-semibold">{g.game}</span><span className="hint block">{g.round}</span></span></p>
                  <AvatarStack names={g.winners} max={6} />
                  <p className="font-display text-xl">{g.winners.join(', ') || 'No winner'}</p>
                </li>
              ))}</ul></>}
          </Section>
          <Photos />
          {done && can('memory:approve_recap') && <RecapReview />}
          <Section icon={ArchiveIcon} title="Trip archive">
            <div className="space-y-3">
              <details className="card"><summary className="flex items-center gap-3 font-semibold"><Users size={18} aria-hidden className="text-gold" />Who came ({a.golfers.length})</summary><ul className="mt-4 flex flex-wrap gap-2">{a.golfers.map((g, i) => <li key={`${g}${i}`} className="flex items-center gap-2 rounded-full bg-canvas py-1 pl-1 pr-3 text-sm"><Avatar name={g} size="sm" />{g}</li>)}</ul></details>
              <details className="card"><summary className="flex items-center gap-3 font-semibold"><Vote size={18} aria-hidden className="text-gold" />Decisions ({a.decisions.length})</summary><ul className="mt-3 space-y-3">{a.decisions.map((d, i) => <li key={i}><span className="font-semibold">{d.title}: {d.outcome_title}</span><span className="block text-sm">{d.rationale}</span></li>)}</ul></details>
              <details className="card"><summary className="flex items-center gap-3 font-semibold"><CalendarDays size={18} aria-hidden className="text-gold" />Itinerary ({a.itinerary.length})</summary><ul className="mt-3 space-y-2">{a.itinerary.map((i) => <li key={i.id}>{day(i.local_start)}: {i.title}{i.location && `, ${i.location}`}</li>)}</ul></details>
              {a.rounds.map((r) => <details key={r.id} className="card"><summary className="flex items-center gap-3 font-semibold"><BookOpen size={18} aria-hidden className="text-gold" />{r.name}, {day(r.play_date)}</summary><div className="mt-4"><Results games={r.results} /></div></details>)}
              {!a.finance && <p className="card">Financial closure: not closed yet.</p>}
              {a.finance && <p className="card">Finances closed on {day(a.finance.closed_at)}.{a.finance.cost && ` Total cost ${money(a.finance.cost)}, difference ${money(a.finance.variance)}.`}</p>}
            </div>
          </Section>
        </>}
      </Load>
      {done && can('trip:update') && <NextTrip />}
    </div>
  )
}
