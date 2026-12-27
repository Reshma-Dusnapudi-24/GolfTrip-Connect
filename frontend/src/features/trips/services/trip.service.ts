import { apiClient } from '../../../api/client'

import type {
  Trip,
  TripCreateRequest,
  TripUpdateRequest,
  TripListResponse,
  TripListParams,
  TripStatusUpdateRequest,
  TripParticipant,
  TripParticipantCreateRequest,
  TripParticipantRoleUpdateRequest,
  TripInvitation,
  TripInvitationCreated,
  TripInvitationCreateRequest,
  TripInvitationRedeemRequest,
  TripRSVPUpdateRequest,
  TripRSVPHistory,
  TripRSVPSummary,
} from '../types/trip.types'

const TRIPS_URL = '/api/trips'

export const tripService = {

  async listMyTrips(
    params: TripListParams = {},
  ): Promise<TripListResponse> {
    const response = await apiClient.get<TripListResponse>(
      TRIPS_URL,
      { params },
    )

    return response.data
  },

  async createTrip(
    data: TripCreateRequest,
  ): Promise<Trip> {
    const response = await apiClient.post<Trip>(
      TRIPS_URL,
      data,
    )

    return response.data
  },

  async getTrip(
    tripId: string,
  ): Promise<Trip> {
    const response = await apiClient.get<Trip>(
      `${TRIPS_URL}/${tripId}`,
    )

    return response.data
  },

  async updateTrip(
    tripId: string,
    data: TripUpdateRequest,
  ): Promise<Trip> {
    const response = await apiClient.patch<Trip>(
      `${TRIPS_URL}/${tripId}`,
      data,
    )

    return response.data
  },

  async updateTripStatus(
    tripId: string,
    data: TripStatusUpdateRequest,
  ): Promise<Trip> {
    const response = await apiClient.patch<Trip>(
      `${TRIPS_URL}/${tripId}/status`,
      data,
    )

    return response.data
  },

  async cancelTrip(
    tripId: string,
  ): Promise<Trip> {
    const response = await apiClient.post<Trip>(
      `${TRIPS_URL}/${tripId}/cancel`,
    )

    return response.data
  },

  async listParticipants(
    tripId: string,
    includeInactive = false,
  ): Promise<TripParticipant[]> {
    const response = await apiClient.get<TripParticipant[]>(
      `${TRIPS_URL}/${tripId}/participants`,
      {
        params: {
          include_inactive: includeInactive,
        },
      },
    )

    return response.data
  },

  async addParticipant(
    tripId: string,
    data: TripParticipantCreateRequest,
  ): Promise<TripParticipant> {
    const response = await apiClient.post<TripParticipant>(
      `${TRIPS_URL}/${tripId}/participants`,
      data,
    )

    return response.data
  },

  async getParticipant(
    tripId: string,
    participantId: string,
  ): Promise<TripParticipant> {
    const response = await apiClient.get<TripParticipant>(
      `${TRIPS_URL}/${tripId}/participants/${participantId}`,
    )

    return response.data
  },

  async updateParticipantRole(
    tripId: string,
    participantId: string,
    data: TripParticipantRoleUpdateRequest,
  ): Promise<TripParticipant> {
    const response = await apiClient.patch<TripParticipant>(
      `${TRIPS_URL}/${tripId}/participants/${participantId}/role`,
      data,
    )

    return response.data
  },

  async removeParticipant(
    tripId: string,
    participantId: string,
  ): Promise<TripParticipant> {
    const response = await apiClient.delete<TripParticipant>(
      `${TRIPS_URL}/${tripId}/participants/${participantId}`,
    )

    return response.data
  },

  async reactivateParticipant(
    tripId: string,
    participantId: string,
  ): Promise<TripParticipant> {
    const response = await apiClient.post<TripParticipant>(
      `${TRIPS_URL}/${tripId}/participants/${participantId}/reactivate`,
    )

    return response.data
  },

  async createInvitation(
    tripId: string,
    data: TripInvitationCreateRequest,
  ): Promise<TripInvitationCreated> {
    const response = await apiClient.post<TripInvitationCreated>(
      `${TRIPS_URL}/${tripId}/invitations`,
      data,
    )

    return response.data
  },

  async listInvitations(
    tripId: string,
  ): Promise<TripInvitation[]> {
    const response = await apiClient.get<TripInvitation[]>(
      `${TRIPS_URL}/${tripId}/invitations`,
    )

    return response.data
  },

  async revokeInvitation(
    tripId: string,
    invitationId: string,
  ): Promise<TripInvitation> {
    const response = await apiClient.delete<TripInvitation>(
      `${TRIPS_URL}/${tripId}/invitations/${invitationId}`,
    )

    return response.data
  },

  async viewInvitation(
    data: TripInvitationRedeemRequest,
  ): Promise<TripInvitation> {
    const response = await apiClient.post<TripInvitation>(
      `${TRIPS_URL}/invitations/view`,
      data,
    )

    return response.data
  },

  async redeemInvitation(
    data: TripInvitationRedeemRequest,
  ): Promise<TripParticipant> {
    const response = await apiClient.post<TripParticipant>(
      `${TRIPS_URL}/invitations/redeem`,
      data,
    )

    return response.data
  },

  async getOwnRSVP(
    tripId: string,
  ): Promise<TripParticipant> {
    const response = await apiClient.get<TripParticipant>(
      `${TRIPS_URL}/${tripId}/rsvp`,
    )

    return response.data
  },

  async updateOwnRSVP(
    tripId: string,
    data: TripRSVPUpdateRequest,
  ): Promise<TripParticipant> {
    const response = await apiClient.patch<TripParticipant>(
      `${TRIPS_URL}/${tripId}/rsvp`,
      data,
    )

    return response.data
  },

  async getOwnRSVPHistory(
    tripId: string,
  ): Promise<TripRSVPHistory[]> {
    const response = await apiClient.get<TripRSVPHistory[]>(
      `${TRIPS_URL}/${tripId}/rsvp/history`,
    )

    return response.data
  },

  async getRSVPSummary(
    tripId: string,
  ): Promise<TripRSVPSummary> {
    const response = await apiClient.get<TripRSVPSummary>(
      `${TRIPS_URL}/${tripId}/rsvp/summary`,
    )

    return response.data
  },
}
