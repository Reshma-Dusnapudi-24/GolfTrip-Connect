import { useState } from 'react'

import { myZone } from '../../lib/format'
import { Input, Select, TextArea } from '../../ui'

/** BR-05: when people have already voted, say what happens to the vote. */
export function LateChange() {
  const [action, setAction] = useState('extend')
  return (
    <fieldset className="space-y-4 rounded-lg bg-warn-bg p-4">
      <legend className="sr-only">Voting has started</legend>
      <p className="font-semibold text-warn">Voting has started. What should happen?</p>
      <Select label="Because of this change" name="late_action" value={action} onChange={(e) => setAction(e.target.value)}
        options={[['extend', 'Give more time'], ['reopen', 'Ask everyone to review their vote'], ['justify', 'Keep the deadline and explain why']]} />
      {action !== 'justify' && <Input label="New deadline" name="new_deadline" type="datetime-local" required hint={`In your time zone, ${myZone}.`} />}
      <TextArea label="Explain to the group" name="justification" maxLength={2000} required={action === 'justify'} minLength={10} />
    </fieldset>
  )
}
