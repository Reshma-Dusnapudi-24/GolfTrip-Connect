export const tripQueryKeys = {

  all: (userId: string | undefined) =>
    ['trips', userId] as const,

  lists: (userId: string | undefined) =>
    ['trips', userId, 'list'] as const,

  list: (
    userId: string | undefined,
    limit: number,
    offset: number,
  ) =>
    ['trips', userId, 'list', limit, offset] as const,

  details: (
    userId: string | undefined,
    tripId: string,
  ) =>
    ['trips', userId, 'detail', tripId] as const,

  participants: (
    userId: string | undefined,
    tripId: string,
    includeInactive = false,
  ) =>
    [
      'trips',
      userId,
      'detail',
      tripId,
      'participants',
      includeInactive,
    ] as const,

  participant: (
    userId: string | undefined,
    tripId: string,
    participantId: string,
  ) =>
    [
      'trips',
      userId,
      'detail',
      tripId,
      'participant',
      participantId,
    ] as const,

  invitations: (
    userId: string | undefined,
    tripId: string,
  ) =>
    [
      'trips',
      userId,
      'detail',
      tripId,
      'invitations',
    ] as const,

  ownRSVP: (
    userId: string | undefined,
    tripId: string,
  ) =>
    [
      'trips',
      userId,
      'detail',
      tripId,
      'own-rsvp',
    ] as const,

  rsvpHistory: (
    userId: string | undefined,
    tripId: string,
  ) =>
    [
      'trips',
      userId,
      'detail',
      tripId,
      'rsvp-history',
    ] as const,

  rsvpSummary: (
    userId: string | undefined,
    tripId: string,
  ) =>
    [
      'trips',
      userId,
      'detail',
      tripId,
      'rsvp-summary',
    ] as const,
}
