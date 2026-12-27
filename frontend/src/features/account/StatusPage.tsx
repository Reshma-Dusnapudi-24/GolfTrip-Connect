import { useQuery } from '@tanstack/react-query'

import { healthService } from '../../api/health'
import { Badge } from '../../ui'

export default function StatusPage() {
  const backend = useQuery({ queryKey: ['health', 'backend'], queryFn: healthService.backend })
  const database = useQuery({ queryKey: ['health', 'database'], queryFn: healthService.database })
  const ai = useQuery({ queryKey: ['health', 'ai'], queryFn: healthService.ai })
  const services = [
    { name: 'GolfTrip Connect service', note: 'Everything in the app', ok: backend.data?.status === 'healthy', busy: backend.isFetching },
    { name: 'Database', note: 'Where trips, votes, payments and scores are kept', ok: database.data?.connected === true, busy: database.isFetching },
    { name: 'Writing assistant', note: `Local model ${ai.data?.configured_model ?? ''}. Only drafts trip recaps; a plain version is used without it.`, ok: Boolean(ai.data?.connected && ai.data.model_available), busy: ai.isFetching },
  ]
  return (
    <main className="mx-auto max-w-2xl px-4 py-10 sm:px-8">
      <div className="flex items-end justify-between gap-4">
        <h1 className="text-4xl">System status</h1>
        <button type="button" className="btn-quiet" onClick={() => void Promise.all([backend.refetch(), database.refetch(), ai.refetch()])}>Check again</button>
      </div>
      <ul className="card mt-8 divide-y divide-line !py-0" aria-live="polite">
        {services.map((s) => (
          <li key={s.name} className="flex items-center justify-between gap-4 py-4">
            <div><p className="font-semibold">{s.name}</p><p className="hint">{s.note}</p></div>
            <Badge tone={s.busy ? 'plain' : s.ok ? 'good' : 'danger'}>{s.busy ? 'Checking' : s.ok ? 'Working' : 'Unavailable'}</Badge>
          </li>
        ))}
      </ul>
    </main>
  )
}
