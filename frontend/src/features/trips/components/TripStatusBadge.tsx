import type { TripStatus } from '../types/trip.types'

import {
  TRIP_STATUS_LABELS,
  TRIP_STATUS_CLASSES,
} from '../utils/trip.constants'

interface TripStatusBadgeProps {
  status: TripStatus
}

export default function TripStatusBadge({
  status,
}: TripStatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-xs font-semibold ${TRIP_STATUS_CLASSES[status]}`}
    >
      <span
        aria-hidden="true"
        className="h-1.5 w-1.5 rounded-full bg-current"
      />

      {TRIP_STATUS_LABELS[status]}
    </span>
  )
}
