import { useEffect, useRef, useState } from 'react'

import { myZone, zonedToIso } from '../../lib/format'
import { Input, Select } from '../../ui'

const ZONES = [...new Set([myZone, 'UTC', ...Intl.supportedValuesOf('timeZone')])]
const zoneName = (z: string) => z.replaceAll('_', ' ')

/**
 * A closing time read on a clock in a chosen zone, with its problem shown beside it.
 * The server still checks every deadline; this only says so sooner and in the right place.
 */
// eslint-disable-next-line react-refresh/only-export-components
export function useDeadline(after?: string) {
  const [local, setLocal] = useState('')
  const [zone, setZone] = useState(myZone)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const check = () => {
    const iso = local ? zonedToIso(local, zone) : ''
    const problem = !iso ? 'Choose when voting closes.'
      : Date.parse(iso) <= Date.now() ? 'The closing time must be in the future.'
        : after && Date.parse(iso) <= Date.parse(after) ? 'An extension must be later than the current closing time.' : ''
    setError(problem)
    if (problem) setAttempt((n) => n + 1) // focus the field again on every refused attempt
    return problem ? null : iso
  }
  return { local, zone, error, attempt, check, setZone, setLocal: (v: string) => { setLocal(v); setError('') } }
}

export function DeadlineFields({ state, label, warning }: { state: ReturnType<typeof useDeadline>; label: string; warning?: string }) {
  const box = useRef<HTMLInputElement>(null)
  useEffect(() => { if (state.attempt) box.current?.focus() }, [state.attempt])
  return (
    <div className="space-y-3">
      <div className="grid gap-4 sm:grid-cols-2">
        <Input label={label} type="datetime-local" ref={box} value={state.local} error={state.error} onChange={(e) => state.setLocal(e.target.value)} />
        <Select label="Time zone" value={state.zone} onChange={(e) => state.setZone(e.target.value)} options={ZONES.map((z) => [z, zoneName(z)] as const)} />
      </div>
      {warning && <p className="text-sm font-semibold text-warn">{warning}</p>}
    </div>
  )
}
