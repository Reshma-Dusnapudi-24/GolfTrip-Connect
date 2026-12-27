import { useState } from 'react'

import { Check, Input, Select } from '../../ui'
import type { GameSetup, PlayerSetup, RulesState } from './setup'
import type { Course, Handicap, Person } from './types'

const TYPES = [['stroke', 'Stroke play'], ['stableford', 'Stableford'], ['match', 'Match play'], ['skins', 'Skins'], ['nassau', 'Nassau'], ['team', 'Team best ball']] as const
const TEAMS = [['', 'No team'], ['A', 'Team A'], ['B', 'Team B'], ['C', 'Team C'], ['D', 'Team D']] as const

export default function RulesFields({ value, onChange, course, people, handicaps }: { value: RulesState; onChange: (v: RulesState) => void; course: Course; people: Person[]; handicaps: Handicap[] }) {
  const { players, games } = value
  const [adding, setAdding] = useState('stroke')
  const setPlayer = (id: string, change: Partial<PlayerSetup>) => onChange({ ...value, players: players.map((p) => (p.participant_id === id ? { ...p, ...change } : p)) })
  const setGame = (key: string, change: Partial<GameSetup>) => onChange({ ...value, games: games.map((g) => (g.key === key ? { ...g, ...change } : g)) })
  const index = new Map(handicaps.map((h) => [h.participant_id, h.index]))
  const add = () => {
    let n = games.length + 1
    while (games.some((g) => g.key === `game${n}`)) n++
    onChange({ ...value, games: [...games, { key: `game${n}`, type: adding, title: TYPES.find(([t]) => t === adding)![1], allowance: 100, tie: 'shared', carry: true, mode: 'best_ball', count: 1, players: null }] })
  }
  return (
    <>
      <fieldset className="space-y-2">
        <legend className="font-display text-xl">Players</legend>
        <ul className="divide-y divide-line rounded-lg border border-line px-4">
          {people.map((p) => {
            const mine = players.find((x) => x.participant_id === p.participant_id)
            return (
              <li key={p.participant_id} className="py-1">
                <Check label={p.name} checked={Boolean(mine)} hint={index.has(p.participant_id) ? `Handicap index ${index.get(p.participant_id)}` : 'No handicap yet. Add one before creating the round.'}
                  onChange={(e) => onChange({ games, players: e.target.checked ? [...players, { participant_id: p.participant_id, tee: course.tees[0].name, team: '', group: Math.floor(players.length / 4) + 1 }] : players.filter((x) => x.participant_id !== p.participant_id) })} />
                {mine && <div className="grid grid-cols-3 gap-3 pb-3">
                  <Select label="Tee" value={mine.tee} onChange={(e) => setPlayer(p.participant_id, { tee: e.target.value })} options={course.tees.map((t) => [t.name, t.name] as const)} />
                  <Select label="Team" value={mine.team} onChange={(e) => setPlayer(p.participant_id, { team: e.target.value })} options={TEAMS} />
                  <Input label="Group" type="number" min={1} max={60} required value={mine.group} onChange={(e) => setPlayer(p.participant_id, { group: Number(e.target.value) })} />
                </div>}
              </li>
            )
          })}
        </ul>
        <p className="hint">Golfers keep score for their own group. Match play, Nassau and team games need teams.</p>
      </fieldset>
      <fieldset className="space-y-4">
        <legend className="font-display text-xl">Games</legend>
        {games.map((g) => (
          <div key={g.key} className="space-y-4 rounded-lg border border-line p-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Input label={`${TYPES.find(([t]) => t === g.type)?.[1]} name`} required minLength={2} value={g.title} onChange={(e) => setGame(g.key, { title: e.target.value })} />
              <Input label="Handicap allowance, percent" type="number" min={0} max={100} required value={g.allowance} onChange={(e) => setGame(g.key, { allowance: Number(e.target.value) })} hint="0 plays without handicaps" />
              {(g.type === 'stroke' || g.type === 'stableford') && <Select label="Ties" value={g.tie} onChange={(e) => setGame(g.key, { tie: e.target.value })} options={[['shared', 'Shared'], ['countback', 'Last nine, six, three, one']]} />}
              {g.type === 'team' && <><Select label="Count" value={g.mode} onChange={(e) => setGame(g.key, { mode: e.target.value })} options={[['best_ball', 'Best balls'], ['aggregate', 'Everyone']]} />{g.mode === 'best_ball' && <Input label="Balls per hole" type="number" min={1} max={4} value={g.count} onChange={(e) => setGame(g.key, { count: Number(e.target.value) })} />}</>}
            </div>
            {g.type === 'skins' && <Check label="Tied holes carry over" checked={g.carry} onChange={(e) => setGame(g.key, { carry: e.target.checked })} />}
            <Check label="Only some players" checked={g.players !== null} onChange={(e) => setGame(g.key, { players: e.target.checked ? players.map((p) => p.participant_id) : null })} />
            {g.players && <div className="grid sm:grid-cols-2">{players.map((p) => <Check key={p.participant_id} label={people.find((x) => x.participant_id === p.participant_id)?.name} checked={g.players!.includes(p.participant_id)} onChange={(e) => setGame(g.key, { players: e.target.checked ? [...g.players!, p.participant_id] : g.players!.filter((x) => x !== p.participant_id) })} />)}</div>}
            <button type="button" className="btn-quiet" onClick={() => onChange({ players, games: games.filter((x) => x.key !== g.key) })}>Remove {g.title}</button>
          </div>
        ))}
        <div className="flex flex-wrap items-end gap-3"><Select label="Add a game" options={TYPES} value={adding} onChange={(e) => setAdding(e.target.value)} /><button type="button" className="btn-quiet" disabled={games.length >= 12} onClick={add}>Add game</button></div>
      </fieldset>
    </>
  )
}
