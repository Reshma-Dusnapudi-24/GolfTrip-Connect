export type TripStatus =
  | 'draft'
  | 'planning'
  | 'confirmed'
  | 'in_progress'
  | 'completed'
  | 'closed'
  | 'cancelled'

export type TripRole =
  | 'organizer'
  | 'co_organizer'
  | 'financial_coordinator'
  | 'captain'
  | 'player'
  | 'guest'
  | 'spectator'

export type RSVPStatus =
  | 'invited'
  | 'viewed'
  | 'interested'
  | 'confirmed'
  | 'declined'
  | 'waitlisted'

export type RSVPRequestStatus =
  | 'interested'
  | 'confirmed'
  | 'declined'

export type InvitationRole =
  | 'player'
  | 'guest'
  | 'spectator'

export interface Trip {
  id: string
  group_id: string
  created_by: string
  name: string
  description: string | null
  destination: string | null
  start_date: string | null
  end_date: string | null
  capacity: number | null
  currency: string
  status: TripStatus
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface TripCreateRequest {
  group_id: string
  name: string
  description?: string | null
  destination?: string | null
  start_date?: string | null
  end_date?: string | null
  capacity?: number | null
  currency?: string
  budget_per_person?: string | null
  trip_character?: string | null
  proposed_origins?: string | null
  my_origin?: string | null
}

export interface TripUpdateRequest {
  name?: string
  description?: string | null
  destination?: string | null
  start_date?: string | null
  end_date?: string | null
  capacity?: number | null
  currency?: string
}

export interface TripListResponse {
  items: Trip[]
  total: number
  limit: number
  offset: number
}

export interface TripListParams {
  limit?: number
  offset?: number
}

export interface TripStatusUpdateRequest {
  status: TripStatus
  reason?: string | null
}

export interface TripParticipant {
  id: string
  trip_id: string
  user_id: string
  role: TripRole
  rsvp_status: RSVPStatus
  is_active: boolean
  joined_at: string
  updated_at: string
}

export interface TripParticipantCreateRequest {
  user_id: string
  role?: TripRole
}

export interface TripParticipantRoleUpdateRequest {
  role: TripRole
  reason?: string | null
}

export type TripInvitationCreateRequest = {
  role?: InvitationRole
  expires_in_hours?: number
} & (
  | {
      invited_user_id: string
      invited_email?: never
    }
  | {
      invited_email: string
      invited_user_id?: never
    }
)

export interface TripInvitation {
  id: string
  trip_id: string
  role: TripRole
  expires_at: string
  viewed_at: string | null
  redeemed_at: string | null
  revoked_at: string | null
  created_at: string
}

export interface TripInvitationCreated
  extends TripInvitation {
  invitation_token: string
}

export interface TripInvitationRedeemRequest {
  token: string
}

export interface TripRSVPUpdateRequest {
  status: RSVPRequestStatus
  reason?: string | null
}

export interface TripRSVPHistory {
  id: string
  participant_id: string
  changed_by: string | null
  previous_status: RSVPStatus | null
  new_status: RSVPStatus
  reason: string | null
  created_at: string
}

export interface TripRSVPSummary {
  trip_id: string
  capacity: number | null
  confirmed_capacity_count: number
  available_capacity: number | null
  is_full: boolean
  total_active_participants: number
  rsvp_counts: Record<RSVPStatus, number>
}
