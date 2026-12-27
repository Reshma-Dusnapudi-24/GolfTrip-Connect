import { Link } from 'react-router-dom'

import {
  ArrowRight,
  CalendarDays,
  Flag,
  MapPin,
  Users,
  Wallet,
} from 'lucide-react'

import type { Trip } from '../types/trip.types'

import TripStatusBadge from './TripStatusBadge'
import { Photo } from '../../../ui/Photo'
import { coverFor } from '../../../ui/photos'

import {
  formatTripDateRange,
  formatTripCapacity,
} from '../utils/trip.formatters'
import { useApi } from '../../../lib/api'
import { AvatarStack } from '../../../ui/kit'

interface TripCardProps {
  trip: Trip
  groupName?: string
}

export default function TripCard({
  trip,
  groupName,
}: TripCardProps) {
  // Who is coming. Someone not allowed to see the roster simply gets no initials.
  const roster = useApi<{ name: string; role: string; rsvp_status: string }[]>(`/api/trips/${trip.id}/roster`, trip.id)
  const coming = (roster.data ?? []).filter((p) => p.rsvp_status === 'confirmed' && p.role !== 'spectator')
  return (
    <article className="group lift flex h-full flex-col overflow-hidden rounded-xl border border-line bg-white shadow-card">

      <div className="relative isolate overflow-hidden bg-navy p-6 text-white">

        <Photo scene={coverFor(trip.id, trip.destination)} sizes="(min-width: 768px) 420px, 100vw" className="-z-20 transition-transform duration-700 group-hover:scale-110" />

        <div aria-hidden="true" className="absolute inset-0 -z-10 bg-gradient-to-t from-navy/95 via-navy/55 to-navy/5" />

        <div>

          <div className="flex items-center justify-between gap-3">

            <div className="rounded-md bg-white/10 p-3">
              <Flag size={25} />
            </div>

            <TripStatusBadge status={trip.status} />

          </div>

          <p className="mt-6 text-xs font-semibold uppercase uppercase tracking-[0.1em] text-gold-light">
            Golf trip
          </p>

          <h3 className="mt-2 break-words text-xl font-normal">
            {trip.name}
          </h3>

          <p className="mt-2 break-words text-sm text-gold-light">
            {groupName || 'Golf group'}
          </p>

        </div>

      </div>

      <div className="flex flex-1 flex-col p-5">

        <p className="mb-5 line-clamp-2 min-h-10 break-words text-sm leading-relaxed text-ink-3">
          {trip.description || 'Your next golf adventure starts here.'}
        </p>

        <div className="space-y-4 text-sm text-ink-2">

          <div className="flex items-start gap-3">
            <MapPin
              size={18}
              className="shrink-0 text-gold"
            />
            <span className="break-words">
              {trip.destination || 'Destination to be decided'}
            </span>
          </div>

          <div className="flex items-start gap-3">
            <CalendarDays
              size={18}
              className="shrink-0 text-gold"
            />
            <span>
              {formatTripDateRange(
                trip.start_date,
                trip.end_date,
              )}
            </span>
          </div>

          <div className="flex items-center gap-3">
            <Users size={18} className="text-gold" />
            <span>
              {formatTripCapacity(trip.capacity)}
            </span>
          </div>

          <div className="flex items-center gap-3">
            <Wallet size={18} className="text-gold" />
            <span>{trip.currency}</span>
          </div>

        </div>

        {coming.length > 0 && <div className="mt-5 flex items-center gap-3"><AvatarStack names={coming.map((p) => p.name)} max={6} /><span className="hint">{coming.length} confirmed</span></div>}

        <div className="mt-auto pt-6">

          <Link
            to={`/trips/${trip.id}`}
            aria-label={`View trip ${trip.name}`}
            className="flex items-center justify-between border-t border-line pt-4 text-sm font-semibold text-ink"
          >
            View trip

            <ArrowRight
              size={18}
              className="transition-transform group-hover:translate-x-1"
            />

          </Link>

        </div>

      </div>

    </article>
  )
}
