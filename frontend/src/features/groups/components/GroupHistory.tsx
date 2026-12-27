import { Link } from 'react-router-dom'

import { useApi } from '../../../lib/api'
import { day, words } from '../../../lib/format'
import { Badge, Empty, Load, Stat } from '../../../ui'
import HouseRules from './HouseRules'

interface History {
  trips: { id: string; name: string; status: string; start_date: string | null; destination: string | null; golfers: number; started_from_previous: boolean }[]
  house_rules: string; can_edit: boolean; returning: string[]
  measures: { trips: number; started_from_previous: number; golfers: number; returning_golfers: number }
}

/** The group's tradition: trips made, who comes back, and the rules that carry over. */
export default function GroupHistory({ groupId }: { groupId: string }) {
  const query = useApi<History>(`/api/groups/${groupId}/history`, 'history')
  return (
    <section className="mt-8 space-y-5" aria-label="Group history">
      <h2 className="text-2xl">Trips and traditions</h2>
      <Load query={query}>{(h) => <>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label="Trips" value={h.measures.trips} /><Stat label="Repeat trips" value={h.measures.started_from_previous} />
          <Stat label="Golfers" value={h.measures.golfers} /><Stat label="Came back" value={h.measures.returning_golfers} />
        </dl>
        {h.trips.length === 0 ? <Empty title="No trips yet" /> : <ul className="card divide-y divide-line !py-1">{h.trips.map((t) => (
          <li key={t.id} className="flex flex-wrap items-center justify-between gap-3 py-3"><span><Link className="link" to={`/trips/${t.id}`}>{t.name}</Link><span className="hint block">{t.destination ?? 'Destination not decided'}{t.start_date && `, ${day(t.start_date)}`}, {t.golfers} confirmed</span></span><Badge>{words(t.status)}</Badge></li>))}</ul>}
        {h.returning.length > 0 && <p className="text-sm"><span className="font-semibold">Regulars:</span> {h.returning.join(', ')}</p>}
        <HouseRules key={groupId} groupId={groupId} rules={h.house_rules} canEdit={h.can_edit} />
      </>}</Load>
    </section>
  )
}
