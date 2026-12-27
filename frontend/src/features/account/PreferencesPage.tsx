import { useState } from 'react'
import { Trash2 } from 'lucide-react'

import { api, useAction, useApi } from '../../lib/api'
import { Check, Form, Load, Notice, Problem, Select, Submit } from '../../ui'
import { KEYS, type Item, type Profile } from './preferences'
import { PageHero } from '../../ui/Photo'
import { SCENES } from '../../ui/photos'

function Editor({ saved }: { saved: Profile }) {
  const [profile, setProfile] = useState(saved)
  const save = useAction(() => api.put('/api/preferences/me', { ...profile, consent: true, items: profile.items.filter((i) => i.value.trim()) }), 'preferences')
  const erase = useAction(() => api.del('/api/preferences/me'), 'preferences', () => setProfile({ consent: false, share_with_golftrip: false, items: [] }))
  const change = (index: number, patch: Partial<Item>) =>
    setProfile({ ...profile, items: profile.items.map((item, i) => (i === index ? { ...item, ...patch } : item)) })
  return (
    <Form onSubmit={() => save.mutate()}>
      <Check label="Remember my preferences between trips" hint="Nothing is stored unless this is on." checked={profile.consent} onChange={(e) => setProfile({ ...profile, consent: e.target.checked })} />
      {profile.consent && (
        <>
          <ul className="space-y-3">
            {profile.items.map((item, i) => (
              <li key={i} className="card grid gap-3 !p-4 sm:grid-cols-[12rem_1fr_auto] sm:items-end">
                <Select label="About" options={KEYS} value={item.key} onChange={(e) => change(i, { key: e.target.value })} />
                <label className="block"><span className="label">Preference</span>
                  <input className="field" maxLength={300} value={item.value} onChange={(e) => change(i, { value: e.target.value })} /></label>
                <button type="button" className="btn-quiet" aria-label="Remove this preference" onClick={() => setProfile({ ...profile, items: profile.items.filter((_, n) => n !== i) })}><Trash2 size={18} aria-hidden /></button>
                <div className="sm:col-span-3"><Check label="Pause this preference" hint="Keeps it here, but does not suggest it when you vote or add travel." checked={item.suppressed} onChange={(e) => change(i, { suppressed: e.target.checked })} /></div>
              </li>
            ))}
          </ul>
          <button type="button" className="btn-quiet" onClick={() => setProfile({ ...profile, items: [...profile.items, { key: 'home_airport', value: '', suppressed: false }] })}>Add a preference</button>
          <Check label="Let GolfTrip Connect know when I am interested in an offer" hint="Turning this off deletes what was shared." checked={profile.share_with_golftrip} onChange={(e) => setProfile({ ...profile, share_with_golftrip: e.target.checked })} />
        </>
      )}
      {erase.error ? <Problem error={erase.error} /> : null}
      {erase.isSuccess && !profile.consent && <Notice tone="good">Your preferences were deleted.</Notice>}
      {save.isSuccess && profile.consent && <Notice tone="good">Saved.</Notice>}
      <div className="flex flex-wrap gap-3">
        {profile.consent && <Submit action={save}>Save preferences</Submit>}
        {saved.consent && <button type="button" className="btn-danger" onClick={() => erase.mutate()} disabled={erase.isPending}>Delete my preferences</button>}
      </div>
    </Form>
  )
}

export default function PreferencesPage() {
  const query = useApi<Profile>('/api/preferences/me', 'preferences')
  return (
    <>
      <PageHero scene={SCENES.evening} eyebrow="Your account" title="My golf preferences">Only you can see these. We suggest them when you vote or add your travel, and nothing is shared unless you add it.</PageHero>
      <main className="mx-auto max-w-3xl px-4 py-10 sm:px-8">
        <Load query={query}>{(saved) => <Editor saved={saved} />}</Load>
      </main>
    </>
  )
}
