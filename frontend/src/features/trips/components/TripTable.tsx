import { Link } from 'react-router-dom'
import { ArrowRight, Flag } from 'lucide-react'

import type { Trip } from '../types/trip.types'

import TripStatusBadge from './TripStatusBadge'

import {
  formatTripDateRange,
} from '../utils/trip.formatters'

interface TripTableProps {
  trips: Trip[]
  groupNames: Record<string, string>
}

export default function TripTable({
  trips,
  groupNames,
}: TripTableProps) {
  return (
    <div className="overflow-x-auto rounded-xl border border-line bg-white">

      <table className="w-full min-w-[850px] text-left text-sm">

        <caption className="sr-only">
          Your golf trips
        </caption>

        <thead className="bg-stone text-ink">

          <tr>
            <th scope="col" className="px-5 py-4">Trip</th>
            <th scope="col" className="px-5 py-4">Destination</th>
            <th scope="col" className="px-5 py-4">Travel dates</th>
            <th scope="col" className="px-5 py-4">Capacity</th>
            <th scope="col" className="px-5 py-4">Status</th>
            <th scope="col" className="px-5 py-4">Action</th>
          </tr>

        </thead>

        <tbody className="divide-y divide-line">

          {trips.map((trip) => (

            <tr
              key={trip.id}
              className="transition-colors hover:bg-canvas"
            >

              <td className="px-5 py-5">

                <div className="flex items-center gap-3">

                  <div className="rounded-md bg-stone p-3">
                    <Flag size={19} />
                  </div>

                  <div className="max-w-56">

                    <p className="break-words font-semibold">
                      {trip.name}
                    </p>

                    <p className="mt-1 text-xs text-ink-3">
                      {groupNames[trip.group_id] || 'Golf group'}
                    </p>

                  </div>

                </div>

              </td>

              <td className="px-5 py-5">
                {trip.destination || 'Not decided'}
              </td>

              <td className="px-5 py-5">
                {formatTripDateRange(
                  trip.start_date,
                  trip.end_date,
                )}
              </td>

              <td className="px-5 py-5">
                {trip.capacity ?? 'Unlimited'}
              </td>

              <td className="px-5 py-5">
                <TripStatusBadge status={trip.status} />
              </td>

              <td className="px-5 py-5">

                <Link
                  to={`/trips/${trip.id}`}
                  aria-label={`View trip ${trip.name}`}
                  className="inline-flex items-center gap-2 font-semibold text-ink hover:underline"
                >
                  View
                  <ArrowRight size={16} />
                </Link>

              </td>

            </tr>

          ))}

        </tbody>

      </table>

    </div>
  )
}
