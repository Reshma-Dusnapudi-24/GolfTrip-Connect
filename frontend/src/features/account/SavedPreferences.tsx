import { useApi } from '../../lib/api'
import { KEYS, type Profile } from './preferences'

/** Offers what the golfer saved earlier. Nothing is copied or shared until they tap it; paused ones stay hidden. */
export default function SavedPreferences({ only, onUse }: { only?: string[]; onUse: (text: string) => void }) {
  const { data } = useApi<Profile>('/api/preferences/me', 'preferences')
  const items = data?.items.filter((i) => !i.suppressed && (!only || only.includes(i.key))) ?? []
  if (items.length === 0) return null
  return (
    <div role="group" aria-label="Your saved preferences" className="space-y-2">
      <p className="hint">From your saved preferences. Tap to add.</p>
      <div className="flex flex-wrap gap-2">
        {items.map((i, n) => {
          const line = `${KEYS.find(([k]) => k === i.key)?.[1] ?? 'Other'}: ${i.value}`
          return <button key={n} type="button" className="btn-quiet" onClick={() => onUse(line)}>{line}</button>
        })}
      </div>
    </div>
  )
}
