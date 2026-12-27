import { useOwnRSVP } from '../hooks/useTripQueries'
import { canEditTrip } from '../utils/trip.permissions'

import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Flag,
  MapPin,
  CalendarDays,
  Users,
  UserCheck,
  Wallet,
  AlertCircle,
  LoaderCircle,
  RefreshCw,
  Vote,
  Camera,
} from 'lucide-react'
import axios from 'axios'

import { useAuthStore } from '../../auth/store/auth.store'

import {
  useTripDetails,
  useTripRSVPSummary,
} from '../hooks/useTripQueries'

function formatDate(value: string | null) {
  if (!value) return 'Not decided'

  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(value))
}

function formatStatus(value: string) {
  return value
    .split('_')
    .map((word) =>
      word.charAt(0).toUpperCase() + word.slice(1),
    )
    .join(' ')
}

function TripDetailsPage() {
  const { tripId = '' } = useParams()

  const user = useAuthStore((state) => state.user)

  const tripQuery = useTripDetails(tripId)

  const trip = tripQuery.data

  const ownRSVPQuery = useOwnRSVP(
    tripId,
    tripQuery.isSuccess,
  )

  const editAllowed =
    tripQuery.isSuccess &&
    ownRSVPQuery.isSuccess &&
    canEditTrip(
      trip,
      ownRSVPQuery.data,
      user?.id,
    )

  const summaryQuery = useTripRSVPSummary(
    tripId,
    tripQuery.isSuccess && Boolean(trip),
  )

  const summary = summaryQuery.data

  const errorStatus = axios.isAxiosError(tripQuery.error)
    ? tripQuery.error.response?.status
    : undefined

  return (
    <div className="bg-canvas text-ink">


      <main className="mx-auto max-w-7xl px-5 py-8">

        <Link
          to="/trips"
          className="mb-7 inline-flex items-center gap-2 text-sm text-ink-3 hover:text-ink"
        >
          <ArrowLeft size={18} />
          Back to My Trips
        </Link>

        {tripQuery.isPending && (
          <div
            role="status"
            className="flex min-h-64 items-center justify-center gap-3"
          >
            <LoaderCircle className="animate-spin" />
            Loading trip information...
          </div>
        )}

        {tripQuery.isError && (
          <div
            role="alert"
            className="rounded-xl border border-danger bg-white p-8"
          >
            <AlertCircle className="mb-4 text-danger" />

            <h1 className="text-xl font-normal">
              Unable to open this trip
            </h1>

            <p className="mt-3 text-ink-3">
              {errorStatus === 403 || errorStatus === 404
                ? 'This trip is unavailable or you do not have permission to access it.'
                : 'Unable to retrieve trip information. Please try again.'}
            </p>

            <button
              type="button"
              onClick={() => void tripQuery.refetch()}
              className="mt-5 rounded-md bg-navy px-5 py-3 text-sm font-semibold text-white"
            >
              Retry
            </button>
          </div>
        )}

        {tripQuery.isSuccess && trip && (
          <>

            <section className="relative overflow-hidden rounded-xl bg-navy p-8 text-white md:p-12">

              <Flag
                aria-hidden="true"
                size={220}
                className="pointer-events-none absolute -bottom-10 right-4 opacity-10"
              />

              <div className="relative">

                <div className="flex flex-wrap items-center justify-between gap-3">

                  <p className="text-xs font-semibold uppercase tracking-[0.1em] text-gold-light">
                    TRIP WORKSPACE
                  </p>

                  <span className="rounded-full bg-white/15 px-4 py-2 text-sm font-semibold">
                    {formatStatus(trip.status)}
                  </span>

                </div>

                <h1 className="mt-6 text-3xl font-normal md:text-5xl">
                  {trip.name}
                </h1>

                <p className="mt-4 max-w-2xl text-gold-light">
                  {trip.description || 'Your next golf adventure starts here.'}
                </p>

                <div className="mt-7 flex flex-wrap gap-6 text-sm">

                  <span className="inline-flex items-center gap-2">
                    <MapPin size={18} />
                    {trip.destination || 'Destination not decided'}
                  </span>

                  <span className="inline-flex items-center gap-2">
                    <CalendarDays size={18} />
                    {formatDate(trip.start_date)}
                    {' - '}
                    {formatDate(trip.end_date)}
                  </span>

                </div>

                <div className="mt-7 flex flex-wrap items-center gap-3">

                  <span className="rounded-lg bg-white/10 px-4 py-2 text-sm">
                    {trip.is_active ? 'Active trip' : 'Inactive trip'}
                  </span>

                  {editAllowed && (
  <Link
    to={`/trips/${tripId}/edit`}
    className="inline-flex items-center justify-center gap-2 rounded-md bg-gold-light px-5 py-3 text-sm font-semibold text-ink transition hover:bg-gold-light"
  >
    Edit Trip
  </Link>
)}
<button
                    type="button"
                    disabled={
                      tripQuery.isFetching ||
                      summaryQuery.isFetching
                    }
                    onClick={() => {
                      void tripQuery.refetch()
                      void summaryQuery.refetch()
                    }}
                    className="inline-flex items-center gap-2 rounded-md bg-gold-light px-5 py-3 text-sm font-semibold text-ink disabled:opacity-60"
                  >
                    <RefreshCw
                      size={17}
                      className={
                        tripQuery.isFetching ||
                        summaryQuery.isFetching
                          ? 'animate-spin'
                          : ''
                      }
                    />
                    Refresh trip
                  </button>

                </div>

              </div>

            </section>

            <section
              aria-label="Trip statistics"
              className="mt-7 grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
            >

              {[
                {
                  label: 'Player capacity',
                  value: trip.capacity ?? 'Unlimited',
                  icon: Users,
                },
                {
                  label: 'Confirmed capacity count',
                  value: summaryQuery.isSuccess && summary
                    ? summary.confirmed_capacity_count
                    : '-',
                  icon: UserCheck,
                },
                {
                  label: 'Available places',
                  value: summaryQuery.isSuccess && summary
                    ? summary.available_capacity ?? 'Unlimited'
                    : '-',
                  icon: Users,
                },
                {
                  label: 'Trip currency',
                  value: trip.currency,
                  icon: Wallet,
                },
              ].map((item) => (
                <article
                  key={item.label}
                  className="rounded-xl border border-line bg-white p-6 shadow-sm"
                >
                  <div className="mb-4 inline-flex rounded-md bg-stone p-3">
                    <item.icon size={22} />
                  </div>

                  <p className="text-sm text-ink-3">
                    {item.label}
                  </p>

                  <p className="mt-2 text-3xl font-bold">
                    {item.value}
                  </p>
                </article>
              ))}

            </section>

            <div className="mt-7 grid gap-6 lg:grid-cols-2">

              <section className="rounded-xl border border-line bg-white p-6 shadow-sm">

                <h2 className="text-xl font-normal">
                  Trip information
                </h2>

                <p className="mt-2 text-sm text-ink-3">
                  Overview of your golf trip.
                </p>

                <dl className="mt-6 divide-y divide-line">

                  {[
                    ['Trip name', trip.name],
                    ['Destination', trip.destination || 'Not decided'],
                    ['Start date', formatDate(trip.start_date)],
                    ['End date', formatDate(trip.end_date)],
                    ['Capacity', trip.capacity ?? 'Unlimited'],
                    ['Currency', trip.currency],
                    ['Status', formatStatus(trip.status)],
                    ['Created date', formatDate(trip.created_at)],
                  ].map(([label, value]) => (
                    <div
                      key={label}
                      className="flex flex-wrap justify-between gap-3 py-4"
                    >
                      <dt className="text-sm text-ink-3">
                        {label}
                      </dt>

                      <dd className="text-sm font-semibold">
                        {value}
                      </dd>
                    </div>
                  ))}

                </dl>

                <Link
                  to={`/groups/${trip.group_id}`}
                  className="mt-5 inline-flex items-center gap-2 rounded-md border border-line-strong px-4 py-3 text-sm font-semibold"
                >
                  <Users size={18} />
                  View golf group
                </Link>

              </section>

              <section className="rounded-xl border border-line bg-white p-6 shadow-sm">

                <h2 className="text-xl font-normal">
                  Participant overview
                </h2>

                <p className="mt-2 text-sm text-ink-3">
                  Live RSVP and capacity information.
                </p>

                {summaryQuery.isPending && (
                  <p role="status" className="mt-6 text-sm">
                    Loading participant summary...
                  </p>
                )}

                {summaryQuery.isError && (
                  <div role="alert" className="mt-6 rounded-md bg-canvas p-4 text-sm">
                    Participant summary is unavailable or restricted
                    for your current access level.
                  </div>
                )}

                {summaryQuery.isSuccess && summary && (
                  <>

                    <div className="mt-6 rounded-md bg-stone p-4">

                      <p className="text-sm">
                        Total active participants
                      </p>

                      <p className="mt-1 text-3xl font-bold">
                        {summary.total_active_participants}
                      </p>

                    </div>

                    <dl className="mt-4 divide-y divide-line">

                      {Object.entries(summary.rsvp_counts).map(
                        ([status, count]) => (
                          <div
                            key={status}
                            className="flex justify-between py-3"
                          >
                            <dt className="text-sm text-ink-3">
                              {formatStatus(status)}
                            </dt>

                            <dd className="font-semibold">
                              {count}
                            </dd>
                          </div>
                        ),
                      )}

                    </dl>

                    <p className="mt-5 rounded-md bg-canvas p-3 text-sm font-medium">
                      {summary.is_full
                        ? 'Trip capacity is full.'
                        : 'Trip capacity is not full.'}
                    </p>

                  </>
                )}

              </section>

            </div>

            <section className="mt-9">

              <h2 className="text-2xl font-normal">
                Your trip journey
              </h2>

              <p className="mt-2 text-sm text-ink-3">
                Manage every stage of your golf adventure.
              </p>

              <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">

                {[
                  {
                    title: 'Decide',
                    description: 'Destinations, packages and group voting.',
                    icon: Vote,
                  },
                  {
                    title: 'Commit & Pay',
                    description: 'Itinerary, obligations and payments.',
                    icon: Wallet,
                  },
                  {
                    title: 'Play',
                    description: 'Golf rounds, scoring and games.',
                    icon: Flag,
                  },
                  {
                    title: 'Close & Remember',
                    description: 'Trip closure, memories and recap.',
                    icon: Camera,
                  },
                ].map((stage) => (
                  <article
                    key={stage.title}
                    className="rounded-xl border border-line bg-white p-6"
                  >

                    <div className="inline-flex rounded-md bg-stone p-3">
                      <stage.icon size={24} />
                    </div>

                    <h3 className="mt-4 text-lg font-normal">
                      {stage.title}
                    </h3>

                    <p className="mt-2 text-sm text-ink-3">
                      {stage.description}
                    </p>

                    <span className="mt-5 inline-block rounded-full bg-canvas px-3 py-1 text-xs text-ink-3">
                      Planned module
                    </span>

                  </article>
                ))}

              </div>

            </section>

          </>
        )}

      </main>

    </div>
  )
}

export default TripDetailsPage



