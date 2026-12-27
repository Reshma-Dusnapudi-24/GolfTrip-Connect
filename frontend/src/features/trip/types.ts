export interface Access {
  trip_id: string; trip_name: string; status: string; participant_id: string; role: string; rsvp_status: string; permissions: string[]
}
export interface Person { participant_id: string; user_id: string; name: string; role: string; rsvp_status: string; is_me: boolean; email?: string }
export interface Action { kind: string; title: string; link: string; due: string | null; urgent: boolean }

export interface Option {
  id: string; version: number; title: string; kind: string; source_name: string; source_url: string | null; source_checked_at: string
  checked_days_ago: number; expires_at: string | null; expired: boolean; price_amount: string | null; price_basis: string; currency: string
  per_person: string | null; per_person_is_estimate: boolean | null; per_person_note: string | null; inclusions: string | null; exclusions: string | null
  start_date: string | null; end_date: string | null; travel_minutes: number | null; golf_rounds: number | null; lodging: string | null
  cancellation: string | null; loyalty_benefits: string | null; attachments: { label: string; url: string }[]; unknowns: string[]
  added_by: string; added_at: string; withdrawn_reason: string | null; late_justification: string | null
  warnings: string[]; added_late?: boolean
}
export type Answer = boolean | number | 'yes' | 'maybe' | 'no'
export type Method = 'approval' | 'single' | 'ranked' | 'score' | 'availability'
export interface DecisionBrief {
  id: string; trip_id: string; title: string; category: string; method: Method; status: string; is_open: boolean; deadline: string; time_zone: string
}
export interface DecisionListItem extends DecisionBrief { responded: number; eligible: number; my_status: string }
export interface Results {
  outcome: 'no_votes' | 'no_support' | 'winner' | 'tie'; leaders: string[]
  rows: { option_id: string; value: number; voters: number; score?: number; total?: number; maybe?: number; no?: number; not_seen_by?: number }[]
  rounds: { counts?: Record<string, number>; eliminated: string | null }[]
}
export interface DecisionRecord {
  number: number; outcome_option_id: string; outcome_title: string; rationale: string; overrode_result: boolean; low_participation_reason: string | null
  results: Results; strongest_reasons: { code: string; count: number }[]; participation: { eligible: number; responded: number; percent: number }
  trade_offs: string[]; unresolved_blockers: Record<string, number>; resolved_blockers: number; option_snapshot: Option[]; decided_at: string
  organizer_detail?: {
    objections: { name: string; acceptable_if: string | null; max_price: string | null }[]
    constraints: { name: string; kind: string; detail: string; resolution: string | null }[]; private_note_count: number
  }
}
export interface Suggestion { id: string; title: string; status: 'pending' | 'approved' | 'declined'; reason: string | null; by: string; source_name: string; price_amount: string | null }
export interface Decision extends DecisionBrief {
  description: string | null; reveal: string; score_max: number; method_explained: string; options_version: number; revealed: boolean; options: Option[]
  participation: { eligible: number; responded: number; percent: number; target_percent: number; people: { user_id: string; name: string; status: string }[] }
  results: Results | null; reasons: { code: string; count: number }[] | null; group_notes: { name: string; note: string }[]; blockers: Record<string, number>
  my_response: null | {
    revision: number; ballot: Record<string, Answer>; reasons: { code: string; option_id: string | null }[]
    conditions: { option_id: string; acceptable_if: string | null; max_price: string | null }[]; note: string | null; note_visibility: 'group' | 'organizer'
    constraints: { kind: string; detail: string; resolution: string | null }[]; needs_review: boolean; submitted_at: string
  }
  record: DecisionRecord | null
  can: { vote: boolean; add_option: boolean; suggest: boolean; manage: boolean; finalize: boolean }
  suggestions?: Suggestion[]
  organizer?: {
    private_notes: { name: string; note: string }[]
    constraints: { id: string; name: string; kind: string; detail: string; resolution: string | null; resolved: boolean }[]
    conditions: { name: string; option_id: string; acceptable_if: string | null; max_price: string | null }[]
  }
}

export interface ItineraryItem {
  id: string; kind: string; title: string; location: string | null; starts_at: string; ends_at: string | null; time_zone: string
  local_start: string; local_end: string | null; notes: string | null; participant_ids: string[]; version: number; cancelled: boolean
}
export interface Resource {
  id: string; kind: 'room' | 'ride'; place: string; name: string; room_type: string | null; beds: string | null; capacity: number
  departs_at: string | null; occupied: number; mine: boolean; needs_correction: boolean; people: { participant_id: string; name: string; nights: number | null }[] | null
}
export interface Leg { mode: string; at: string; place: string; detail: string | null }
export interface Travel { arrival: Leg | null; departure: Leg | null; room_request: string | null; ride_request: string | null; updated_at: string | null }

export interface Obligation {
  id: string; commitment_id: string; description: string; vendor: string; category: string; component: 'deposit' | 'balance'; explanation: string
  recipient: string; due_date: string | null; charged: string; adjusted: string; owed: string; paid: string; refunded: string; pending: string
  balance: string; status: string; cancellation_terms: string | null; next_action: string; payable: string; on_hold: boolean; credit: string
}
export interface Payment {
  id: string; payer: string; recipient: string; amount: string; paid_on: string; method_label: string; reference: string | null; has_evidence: boolean
  status: string; decision_reason: string | null; corrects_id: string | null; reversed: boolean; created_at: string
  allocations: { obligation_id: string; description: string; component: string; amount: string }[]; can_decide: boolean; can_dispute: boolean
}
export interface Totals { owed: string; paid: string; pending: string; balance: string; overdue: string }
export interface MyFinance { notice: string; totals: Totals; exemption: string | null; obligations: Obligation[]; payments: Payment[]; to_confirm: Payment[] }
export interface Allocation { method: string; participant_ids: string[] | null; values: Record<string, string> | null; room_weights: Record<string, string> }
export interface Commitment {
  id: string; vendor: string; description: string; category: string; status: string; cost: string; original_cost: string; funding: Record<string, string>
  to_allocate: string; allocated: string; unallocated: string; collected: string; vendor_paid: string; vendor_owed: string; exposed: string; fronted: string
  unpaid_deposits: string; unpaid_deposit_by: string[]; risk: string | null; deposit_amount: string; deposit_due: string | null; balance_due: string | null
  nonrefundable_after: string | null; cancellation_terms: string | null; responsible: string; recipient: string; allocation: Allocation | null
  vendor_payments: { id: string; amount: string; paid_on: string; reference: string | null; paid_by: string; corrects_id: string | null }[]
}
export interface FinancePerson extends Totals { participant_id: string; name: string; confirmed: boolean; exemption: string | null; missing: boolean; obligations: Obligation[] }
export interface Dispute { id: string; payment_id: string; assertions: { by: string; at: string; statement: string }[]; outcome: string | null; resolution: string | null }
export interface FinanceOverview {
  notice: string; tolerance: string; closed_at: string | null; totals: Totals & { cost: string; exposed: string; fronted: string; organizer_funded: string; unallocated: string }
  commitments: Commitment[]; people: FinancePerson[]; confirmed_payments: Payment[]; awaiting_confirmation: Payment[]; disputes: Dispute[]; changes_to_review: number
}
export interface Effect {
  effect_id: string; total: string; to_allocate: string; changes_existing: boolean; needs_reason: boolean; applied?: boolean
  rows: { participant_id: string; name: string; before: string; after: string; change: string; balance_after: string; deposit: string }[]
}
export interface PendingChange extends Partial<Effect> { commitment_id: string; description: string; allocation: Allocation; problem: string | null; rows: Effect['rows'] }
export interface Reconciliation {
  variance: string; tolerance: string; can_close: boolean; blockers: string[]; items: { amount: string; text: string }[]; cost: string; obligations: string
  payments_confirmed: string; refunds: string; vendor_payments: string; funding: Record<string, string>; adjustments: Record<string, string>
}

export interface Course {
  id: string; name: string; location: string | null; version: number; source: string; is_synthetic: boolean; par: number
  holes: { number: number; par: number; stroke_index: number }[]; tees: { name: string; rating: string; slope: number; yards: number | null }[]
}
export interface Handicap { id: string; participant_id: string; name: string; index: string; source: string; method: string; effective_date: string; adjustment_reason: string | null }
export interface GameConfig {
  type: string; title: string; allowance: number; tie: string; carry: boolean; mode: string; count: number; players: string[]; position: number
}
export interface GameRow {
  id?: string; label: string; member_names: string[]; position: number | null; tied: boolean; value: number; to_par: number | null; thru: number; no_result: boolean
}
export interface GameResult { key?: string; title: string; type: string; status: string; rows: GameRow[]; matches?: { name: string; leader: string | null; text: string }[]; carried?: number }
export interface Cell {
  player_id: string; hole: number; result: string | null; strokes: number | null; conflict: boolean
  heads: { id: string; actor_id: string; result: string; strokes: number | null }[]
}
export interface RoundPlayer {
  id: string; name: string; withdrawn: boolean; tee: string; team: string; group: number; handicap_index: string; course_handicap: number
  strokes_received: Record<string, number>; can_score: boolean; may_score: boolean
}
export interface Round {
  scorable: boolean
  id: string; trip_id: string; name: string; play_date: string; status: 'setup' | 'live' | 'finalized'; reveal: string; results_hidden: boolean; me: string
  my_user_id: string; course: Course; players: RoundPlayer[]
  ruleset: { version: number; games: Record<string, GameConfig>; history: { version: number; effective_from_hole: number; reason: string | null; at: string }[] }
  scores: Cell[]; results: GameResult[] | null; official: boolean; conflicts: { id: string; player_id: string; name: string; hole: number }[]
  missing: { player_id: string; hole: number }[]; can: { manage: boolean; rules: boolean; resolve: boolean; finalize: boolean }
}
export interface RoundBrief { id: string; name: string; course: string; play_date: string; status: string }

export interface RecapSection { heading: string; intro: string; facts: { id: string; text: string }[] }
export interface Recap { id: string; version: number; status: string; sections: RecapSection[]; generator: string; facts: { id: string; text: string; source: string }[]; organizer_note: string | null; created_at: string }
export interface Media { id: string; caption: string | null; width: number; height: number; selected: boolean; by: string; created_at: string; can_delete: boolean }
export interface Archive {
  trip: { name: string; destination: string | null; start_date: string | null; end_date: string | null; status: string }; golfers: string[]
  decisions: ({ title: string } & DecisionRecord)[]; itinerary: ItineraryItem[]; finance: null | { closed_at: string; cost?: string; variance?: string }
  rounds: { id: string; name: string; play_date: string; results: GameResult[] }[]
  champions: { games: { round: string; game: string; winners: string[]; detail: string | number | null; type: string }[]; most_wins: { count: number; names: string[] } | null }
  photos: Media[]; recap: Recap | null
}
