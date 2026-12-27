import { useState } from 'react'
import { Link } from 'react-router-dom'

import { api, useAction, useApi } from '../../lib/api'
import { words } from '../../lib/format'
import { Check, Empty, Form, Load, Section, Submit } from '../../ui'
import { PageHero } from '../../ui/Photo'
import { SCENES } from '../../ui/photos'

interface Settings {
  notifications: { email: boolean; muted: string[]; categories: string[] }
  roles: { trip: string; role: string }[]
  plan: { name: string; billing_enabled: boolean; note: string }
  integrations: { name: string; state: string }[]
  operations: boolean
}

function Notifications({ saved }: { saved: Settings['notifications'] }) {
  const [form, setForm] = useState(saved)
  const save = useAction(() => api.put('/api/settings/notifications', { email: form.email, muted: form.muted }), 'settings')
  const toggle = (name: string) => setForm({ ...form, muted: form.muted.includes(name) ? form.muted.filter((m) => m !== name) : [...form.muted, name] })
  return (
    <Form onSubmit={() => save.mutate()}>
      <Check label="Email me as well as showing notices here" checked={form.email} onChange={(e) => setForm({ ...form, email: e.target.checked })} />
      <fieldset disabled={!form.email} className="disabled:opacity-55">
        <legend className="mb-2 font-semibold">Email me about</legend>
        <div className="grid sm:grid-cols-2">{form.categories.map((c) => <Check key={c} label={words(c)} checked={!form.muted.includes(c)} onChange={() => toggle(c)} />)}</div>
      </fieldset>
      <p className="hint">Notices always appear in the app, so nothing is missed. Email is a mock in this version.</p>
      {save.isSuccess && <p role="status" className="text-sm text-good">Settings saved.</p>}
      <Submit action={save}>Save notification settings</Submit>
    </Form>
  )
}

export default function SettingsPage() {
  const query = useApi<Settings>('/api/settings', 'settings')
  return (
    <>
    <PageHero scene={SCENES.dawn} eyebrow="Your account" title="Settings" />
    <main className="mx-auto max-w-3xl space-y-10 px-4 py-10 sm:px-8">
      <Load query={query}>{(s) => <>
        <Section title="Notifications"><div className="card"><Notifications saved={s.notifications} /></div></Section>
        <Section title="Privacy and consent"><div className="card space-y-2"><p>Saved preferences are stored only with your consent, and you can delete them.</p><Link className="link" to="/preferences">Manage my golf preferences</Link></div></Section>
        <Section title="My roles" note="What you may do on a trip comes from your role there.">
          {s.roles.length === 0 ? <Empty title="You are not on a trip yet" /> : <ul className="card divide-y divide-line !py-1">{s.roles.map((r, i) => <li key={i} className="flex justify-between gap-4 py-3"><span>{r.trip}</span><span className="font-semibold">{words(r.role)}</span></li>)}</ul>}
        </Section>
        <Section title="Plan and billing"><div className="card space-y-1"><p className="font-semibold">{s.plan.name}</p><p>{s.plan.note}</p></div></Section>
        <Section title="Integrations"><ul className="card divide-y divide-line !py-1">{s.integrations.map((i) => <li key={i.name} className="flex flex-wrap justify-between gap-2 py-3"><span className="font-semibold">{i.name}</span><span className="hint">{i.state}</span></li>)}</ul></Section>
        {s.operations && <Link className="btn" to="/operations">Open operations</Link>}
      </>}</Load>
    </main>
    </>
  )
}
