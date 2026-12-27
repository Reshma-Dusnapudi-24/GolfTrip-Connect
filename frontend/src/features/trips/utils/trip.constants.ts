import type {
  TripStatus,
  TripRole,
  RSVPStatus,
} from '../types/trip.types'

export const TRIP_STATUS_LABELS: Record<
  TripStatus,
  string
> = {
  draft: 'Draft',
  planning: 'Planning',
  confirmed: 'Confirmed',
  in_progress: 'In Progress',
  completed: 'Completed',
  closed: 'Closed',
  cancelled: 'Cancelled',
}

export const TRIP_STATUS_CLASSES: Record<
  TripStatus,
  string
> = {
  draft: 'bg-stone text-ink-2',
  planning: 'bg-warn-bg text-warn',
  confirmed: 'bg-good-bg text-good',
  in_progress: 'bg-stone text-gold-deep',
  completed: 'bg-good-bg text-good',
  closed: 'bg-stone text-ink-2',
  cancelled: 'bg-danger-bg text-danger',
}

export const TRIP_ROLE_LABELS: Record<
  TripRole,
  string
> = {
  organizer: 'Organizer',
  co_organizer: 'Co-Organizer',
  financial_coordinator: 'Financial Coordinator',
  captain: 'Captain',
  player: 'Player',
  guest: 'Guest',
  spectator: 'Spectator',
}

export const RSVP_STATUS_LABELS: Record<
  RSVPStatus,
  string
> = {
  invited: 'Invited',
  viewed: 'Viewed',
  interested: 'Interested',
  confirmed: 'Confirmed',
  declined: 'Declined',
  waitlisted: 'Waitlisted',
}

export const RSVP_STATUS_CLASSES: Record<
  RSVPStatus,
  string
> = {
  invited: 'bg-stone text-ink-2',
  viewed: 'bg-stone text-gold-deep',
  interested: 'bg-stone text-gold-deep',
  confirmed: 'bg-good-bg text-good',
  declined: 'bg-danger-bg text-danger',
  waitlisted: 'bg-warn-bg text-warn',
}

export const TRIP_STATUS_TRANSITIONS: Record<
  TripStatus,
  readonly TripStatus[]
> = {
  draft: ['planning', 'cancelled'],
  planning: ['confirmed', 'cancelled'],
  confirmed: ['in_progress', 'cancelled'],
  in_progress: ['completed'],
  completed: [],
  closed: [],
  cancelled: [],
}

export const EDITABLE_TRIP_STATUSES:
  readonly TripStatus[] = [
    'draft',
    'planning',
    'confirmed',
  ]

export const ROSTER_EDITABLE_STATUSES:
  readonly TripStatus[] = [
    'draft',
    'planning',
  ]

export const DEFAULT_TRIP_CURRENCY = 'USD'

export const DEFAULT_TRIP_PAGE_SIZE = 20

export const MAX_TRIP_PAGE_SIZE = 100

export const DEFAULT_INVITATION_EXPIRY_HOURS = 72
