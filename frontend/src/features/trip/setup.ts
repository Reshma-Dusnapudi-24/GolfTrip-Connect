import { myZone, optional, text, zonedToIso } from '../../lib/format'
import type { GameConfig } from './types'

export const KINDS = [['destination', 'Destination'], ['course', 'Course'], ['lodging', 'Lodging'], ['itinerary', 'Itinerary'], ['package', 'Package']] as const

export interface PlayerSetup { participant_id: string; tee: string; team: string; group: number }
export interface GameSetup { key: string; type: string; title: string; allowance: number; tie: string; carry: boolean; mode: string; count: number; players: string[] | null }
export interface RulesState { players: PlayerSetup[]; games: GameSetup[] }

export const toGames = (games: Record<string, GameConfig>, everyone: number): GameSetup[] =>
  Object.entries(games).sort(([, a], [, b]) => a.position - b.position)
    .map(([key, g]) => ({ key, type: g.type, title: g.title, allowance: g.allowance, tie: g.tie, carry: g.carry, mode: g.mode, count: g.count, players: g.players.length === everyone ? null : g.players }))

/** The late-option answers from a form that shows <LateChange />. */
export const lateFields = (d: FormData) => d.has('late_action') ? {
  late_action: text(d, 'late_action'), justification: optional(d, 'justification'),
  new_deadline: text(d, 'new_deadline') ? zonedToIso(text(d, 'new_deadline'), myZone) : null,
} : {}
