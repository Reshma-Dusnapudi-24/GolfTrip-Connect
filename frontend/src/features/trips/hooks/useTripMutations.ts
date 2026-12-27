import {
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'

import { useAuthStore } from '../../auth/store/auth.store'
import { tripService } from '../services/trip.service'
import { tripQueryKeys } from '../utils/trip.queryKeys'

import type {
  TripUpdateRequest,
  TripStatusUpdateRequest,
  TripParticipantCreateRequest,
  TripParticipantRoleUpdateRequest,
  TripInvitationCreateRequest,
  TripRSVPUpdateRequest,
} from '../types/trip.types'

function useTripInvalidation(tripId?: string) {
  const queryClient = useQueryClient()
  const userId = useAuthStore((state) => state.user?.id)

  return async () => {
    if (
      !userId ||
      useAuthStore.getState().user?.id !== userId
    ) {
      return
    }

    if (tripId) {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: tripQueryKeys.lists(userId),
        }),
        queryClient.invalidateQueries({
          queryKey: tripQueryKeys.details(userId, tripId),
        }),
      ])
    } else {
      await queryClient.invalidateQueries({
        queryKey: tripQueryKeys.all(userId),
      })
    }
  }
}

export function useCreateTrip() {
  const invalidate = useTripInvalidation()

  return useMutation({
    mutationFn: tripService.createTrip,
    onSuccess: invalidate,
    retry: false,
  })
}

export function useUpdateTrip(tripId: string) {
  const invalidate = useTripInvalidation(tripId)

  return useMutation({
    mutationFn: (data: TripUpdateRequest) =>
      tripService.updateTrip(tripId, data),
    onSuccess: invalidate,
    retry: false,
  })
}

export function useUpdateTripStatus(tripId: string) {
  const invalidate = useTripInvalidation(tripId)

  return useMutation({
    mutationFn: (data: TripStatusUpdateRequest) =>
      tripService.updateTripStatus(tripId, data),
    onSuccess: invalidate,
    retry: false,
  })
}

export function useCancelTrip(tripId: string) {
  const invalidate = useTripInvalidation(tripId)

  return useMutation({
    mutationFn: () => tripService.cancelTrip(tripId),
    onSuccess: invalidate,
    retry: false,
  })
}

export function useAddTripParticipant(tripId: string) {
  const invalidate = useTripInvalidation(tripId)

  return useMutation({
    mutationFn: (data: TripParticipantCreateRequest) =>
      tripService.addParticipant(tripId, data),
    onSuccess: invalidate,
    retry: false,
  })
}

export function useUpdateTripParticipantRole(
  tripId: string,
) {
  const invalidate = useTripInvalidation(tripId)

  return useMutation({
    mutationFn: ({
      participantId,
      data,
    }: {
      participantId: string
      data: TripParticipantRoleUpdateRequest
    }) =>
      tripService.updateParticipantRole(
        tripId,
        participantId,
        data,
      ),
    onSuccess: invalidate,
    retry: false,
  })
}

export function useRemoveTripParticipant(
  tripId: string,
) {
  const invalidate = useTripInvalidation(tripId)

  return useMutation({
    mutationFn: (participantId: string) =>
      tripService.removeParticipant(tripId, participantId),
    onSuccess: invalidate,
    retry: false,
  })
}

export function useReactivateTripParticipant(
  tripId: string,
) {
  const invalidate = useTripInvalidation(tripId)

  return useMutation({
    mutationFn: (participantId: string) =>
      tripService.reactivateParticipant(
        tripId,
        participantId,
      ),
    onSuccess: invalidate,
    retry: false,
  })
}

export function useCreateTripInvitation(
  tripId: string,
) {
  const invalidate = useTripInvalidation(tripId)

  return useMutation({
    mutationFn: (data: TripInvitationCreateRequest) =>
      tripService.createInvitation(tripId, data),
    onSuccess: invalidate,
    retry: false,
    gcTime: 0,
  })
}

export function useRevokeTripInvitation(
  tripId: string,
) {
  const invalidate = useTripInvalidation(tripId)

  return useMutation({
    mutationFn: (invitationId: string) =>
      tripService.revokeInvitation(tripId, invitationId),
    onSuccess: invalidate,
    retry: false,
  })
}

export function useViewTripInvitation() {
  const invalidate = useTripInvalidation()

  return useMutation({
    mutationFn: tripService.viewInvitation,
    onSuccess: invalidate,
    retry: false,
    gcTime: 0,
  })
}

export function useRedeemTripInvitation() {
  const invalidate = useTripInvalidation()

  return useMutation({
    mutationFn: tripService.redeemInvitation,
    onSuccess: invalidate,
    retry: false,
    gcTime: 0,
  })
}

export function useUpdateOwnRSVP(tripId: string) {
  const invalidate = useTripInvalidation(tripId)

  return useMutation({
    mutationFn: (data: TripRSVPUpdateRequest) =>
      tripService.updateOwnRSVP(tripId, data),
    onSuccess: invalidate,
    retry: false,
  })
}
