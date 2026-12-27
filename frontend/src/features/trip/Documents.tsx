import { useState } from 'react'
import { ExternalLink } from 'lucide-react'

import { api, useAction, useApi } from '../../lib/api'
import { optional, text } from '../../lib/format'
import { Dialog, Empty, Form, Input, Load, Problem, Section, Submit } from '../../ui'
import { useTrip } from './TripLayout'

interface Doc { id: string; title: string; url: string; note: string | null }

export default function Documents() {
  const { base, id, can } = useTrip()
  const query = useApi<Doc[]>(`${base}/documents`, id)
  const [adding, setAdding] = useState(false)
  const add = useAction((d: FormData) => api.post(`${base}/documents`, { title: text(d, 'title'), url: text(d, 'url'), note: optional(d, 'note') }), id, () => setAdding(false))
  const remove = useAction((doc: string) => api.del(`${base}/documents/${doc}`), id)
  const manage = can('itinerary:manage')
  return (
    <Section title="Documents" note="Links the group needs: booking confirmations, house rules, directions." action={manage && <button type="button" className="btn-quiet" onClick={() => setAdding(true)}>Add a document</button>}>
      <Load query={query}>
        {(rows) => rows.length === 0 ? <Empty title="No documents yet" /> : (
          <ul className="card divide-y divide-line !py-1">{rows.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <span><a className="link" href={d.url} target="_blank" rel="noreferrer">{d.title} <ExternalLink size={13} className="inline" aria-label="opens in a new tab" /></a>{d.note && <span className="hint block">{d.note}</span>}</span>
              {manage && <button type="button" className="btn-quiet" disabled={remove.isPending} onClick={() => remove.mutate(d.id)}>Remove<span className="sr-only"> {d.title}</span></button>}
            </li>))}</ul>
        )}
      </Load>
      <Problem error={remove.error} />
      {adding && <Dialog title="Add a document" onClose={() => setAdding(false)}><Form onSubmit={(d) => add.mutate(d)}>
        <Input label="Title" name="title" required minLength={2} maxLength={150} />
        <Input label="Web address" name="url" type="url" required maxLength={500} placeholder="https://" />
        <Input label="Note" name="note" maxLength={500} />
        <Submit action={add}>Add document</Submit>
      </Form></Dialog>}
    </Section>
  )
}
