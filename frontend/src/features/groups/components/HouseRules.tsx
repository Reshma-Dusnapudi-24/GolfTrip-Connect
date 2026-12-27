import { useState } from 'react'

import { api, useAction } from '../../../lib/api'
import { Form, Notice, Submit, TextArea } from '../../../ui'

const LIMIT = 4000

/** Read first. Organizers write the rules once, then open the form only to change them. */
export default function HouseRules({ groupId, rules, canEdit }: { groupId: string; rules: string; canEdit: boolean }) {
  const [draft, setDraft] = useState<string | null>(null)
  const [message, setMessage] = useState('')
  const save = useAction((house_rules: string) => api.put<{ house_rules: string }>(`/api/groups/${groupId}/house-rules`, { house_rules }), 'history', (saved) => {
    setMessage(!saved.house_rules ? 'House rules removed.' : rules ? 'House rules updated.' : 'House rules saved.')
    setDraft(null)
  })
  const editing = canEdit && (draft !== null || !rules)
  const value = draft ?? rules

  return (
    <section className="card space-y-4" aria-label="House rules">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-xl">House rules</h3>
        {canEdit && !editing && <button type="button" className="btn-quiet" onClick={() => { save.reset(); setMessage(''); setDraft(rules) }}>Edit house rules</button>}
      </div>
      {message && <Notice tone="good">{message}</Notice>}
      {editing ? (
        <Form onSubmit={() => { setMessage(''); save.mutate(value) }}>
          <TextArea label="House rules text" value={value} onChange={(e) => setDraft(e.target.value)} maxLength={LIMIT} autoFocus={draft !== null}
            rows={Math.min(Math.max(value.split('\n').length + 1, 6), 40)} hint={`They stay with the group from one trip to the next. ${value.length} of ${LIMIT} characters.`} />
          <div className="flex flex-wrap items-end gap-3">
            <Submit action={save} disabled={!rules && !value.trim()}>{rules ? 'Update house rules' : 'Save house rules'}</Submit>
            {rules && <button type="button" className="btn-quiet" disabled={save.isPending} onClick={() => { save.reset(); setDraft(null) }}>Cancel</button>}
          </div>
        </Form>
      ) : rules ? (
        <p className="whitespace-pre-wrap break-words">{rules}</p>
      ) : (
        <p className="hint">No house rules have been written for this group yet.</p>
      )}
    </section>
  )
}
