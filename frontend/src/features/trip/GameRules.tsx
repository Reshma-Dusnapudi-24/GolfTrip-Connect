import { useApi } from '../../lib/api'
import { Load } from '../../ui'

interface Definition { type: string; version: number; name: string; rules: string[]; common: string }

/** The stored definitions results are calculated with. */
export default function GameRules() {
  const query = useApi<Definition[]>('/api/game-definitions', 'definitions')
  return (
    <details className="card">
      <summary className="font-semibold">How each game is scored</summary>
      <Load query={query}>{(rows) => (
        <div className="mt-4 grid gap-5 text-sm md:grid-cols-2">
          {rows.map((d) => <div key={`${d.type}-${d.version}`}><h3 className="text-xl">{d.name} <span className="hint">version {d.version}</span></h3><ul className="mt-2 list-disc space-y-1 pl-5">{d.rules.map((r) => <li key={r}>{r}</li>)}</ul></div>)}
          {rows[0] && <p className="hint md:col-span-2">{rows[0].common} These definitions have not yet been approved by a golf-rules reviewer.</p>}
        </div>
      )}</Load>
    </details>
  )
}
