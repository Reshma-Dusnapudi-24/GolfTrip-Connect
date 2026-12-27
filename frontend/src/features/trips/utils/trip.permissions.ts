import type {
  Trip,
  TripParticipant,
} from '../types/trip.types'

export function canEditTrip(
  trip: Trip | undefined,
  participant: TripParticipant | undefined,
  userId: string | undefined,
): boolean {
  if (!trip || !participant || !userId) {
    return false
  }

  return (
    trip.is_active &&
    participant.is_active &&
    participant.trip_id === trip.id &&
    participant.user_id === userId &&
    (
      participant.role === 'organizer' ||
      participant.role === 'co_organizer'
    ) &&
    (
      trip.status === 'draft' ||
      trip.status === 'planning' ||
      trip.status === 'confirmed'
    )
  )
}
