import { useQuery } from '@tanstack/react-query'

import { useAuthStore } from '../../auth/store/auth.store'
import { tripService } from '../services/trip.service'
import { tripQueryKeys } from '../utils/trip.queryKeys'
import { DEFAULT_TRIP_PAGE_SIZE } from '../utils/trip.constants'

export function useMyTrips(
  limit = DEFAULT_TRIP_PAGE_SIZE,
  offset = 0,
) {
  const userId = useAuthStore((state) => state.user?.id)

  return useQuery({
    queryKey: tripQueryKeys.list(userId, limit, offset),
    queryFn: () =>
      tripService.listMyTrips({ limit, offset }),
    enabled: Boolean(userId),
    retry: false,
    staleTime: 30000,
  })
}

export function useTripDetails(
  tripId: string,
  enabled = true,
) {
  const userId = useAuthStore((state) => state.user?.id)

  return useQuery({
    queryKey: tripQueryKeys.details(userId, tripId),
    queryFn: () => tripService.getTrip(tripId),
    enabled: Boolean(userId && tripId && enabled),
    retry: false,
    staleTime: 30000,
  })
}

export function useTripParticipants(
  tripId: string,
  enabled = false,
  includeInactive = false,
) {
  const userId = useAuthStore((state) => state.user?.id)

  return useQuery({
    queryKey: tripQueryKeys.participants(
      userId,
      tripId,
      includeInactive,
    ),
    queryFn: () =>
      tripService.listParticipants(tripId, includeInactive),
    enabled: Boolean(userId && tripId && enabled),
    retry: false,
    staleTime: 15000,
  })
}

export function useTripParticipant(
  tripId: string,
  participantId: string,
  enabled = false,
) {
  const userId = useAuthStore((state) => state.user?.id)

  return useQuery({
    queryKey: tripQueryKeys.participant(
      userId,
      tripId,
      participantId,
    ),
    queryFn: () =>
      tripService.getParticipant(tripId, participantId),
    enabled: Boolean(
      userId && tripId && participantId && enabled
    ),
    retry: false,
    staleTime: 15000,
  })
}

export function useTripInvitations(
  tripId: string,
  enabled = false,
) {
  const userId = useAuthStore((state) => state.user?.id)

  return useQuery({
    queryKey: tripQueryKeys.invitations(userId, tripId),
    queryFn: () => tripService.listInvitations(tripId),
    enabled: Boolean(userId && tripId && enabled),
    retry: false,
    staleTime: 15000,
  })
}

export function useOwnRSVP(
  tripId: string,
  enabled = false,
) {
  const userId = useAuthStore((state) => state.user?.id)

  return useQuery({
    queryKey: tripQueryKeys.ownRSVP(userId, tripId),
    queryFn: () => tripService.getOwnRSVP(tripId),
    enabled: Boolean(userId && tripId && enabled),
    retry: false,
    staleTime: 15000,
  })
}

export function useOwnRSVPHistory(
  tripId: string,
  enabled = false,
) {
  const userId = useAuthStore((state) => state.user?.id)

  return useQuery({
    queryKey: tripQueryKeys.rsvpHistory(userId, tripId),
    queryFn: () => tripService.getOwnRSVPHistory(tripId),
    enabled: Boolean(userId && tripId && enabled),
    retry: false,
    staleTime: 15000,
  })
}

export function useTripRSVPSummary(
  tripId: string,
  enabled = false,
) {
  const userId = useAuthStore((state) => state.user?.id)

  return useQuery({
    queryKey: tripQueryKeys.rsvpSummary(userId, tripId),
    queryFn: () => tripService.getRSVPSummary(tripId),
    enabled: Boolean(userId && tripId && enabled),
    retry: false,
    staleTime: 15000,
  })
}
