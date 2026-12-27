import { useState } from 'react'
import { Link } from 'react-router-dom'

import {
  AlertCircle,
  ArrowLeft,
  CalendarDays,
  CheckCircle,
  ChevronLeft,
  ChevronRight,
  Flag,
  LayoutGrid,
  List,
  Plus,
  RefreshCw,
  Search,
  Trophy,
} from 'lucide-react'

import { useMyGroups } from '../../groups/hooks/useGroups'

import { useMyTrips } from '../hooks/useTripQueries'

import TripCard from '../components/TripCard'
import TripTable from '../components/TripTable'
import { Hero } from '../../../ui/Photo'
import { SCENES } from '../../../ui/photos'

import type { TripStatus } from '../types/trip.types'

import {
  DEFAULT_TRIP_PAGE_SIZE,
  TRIP_STATUS_LABELS,
} from '../utils/trip.constants'

type ViewMode = 'grid' | 'table'
type StatusFilter = 'all' | TripStatus

export default function MyTripsPage() {


  const [viewMode, setViewMode] =
    useState<ViewMode>('grid')

  const [search, setSearch] = useState('')

  const [statusFilter, setStatusFilter] =
    useState<StatusFilter>('all')

  const [offset, setOffset] = useState(0)

  const tripsQuery = useMyTrips(
    DEFAULT_TRIP_PAGE_SIZE,
    offset,
  )

  const groupsQuery = useMyGroups()

  const trips = tripsQuery.data?.items ?? []
  const groups = groupsQuery.data?.items ?? []

  const total = tripsQuery.data?.total ?? 0

  const groupNames = Object.fromEntries(
    groups.map((group) => [
      group.id,
      group.name,
    ]),
  )

  const canCreateTrip = groups.some(
    (group) =>
      group.is_active &&
      group.role === 'organizer',
  )

  const normalizedSearch =
    search.trim().toLowerCase()

  const filteredTrips = trips.filter((trip) => {

    const matchesStatus =
      statusFilter === 'all' ||
      trip.status === statusFilter

    const searchableText = [
      trip.name,
      trip.description,
      trip.destination,
      groupNames[trip.group_id],
    ]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()

    return (
      matchesStatus &&
      searchableText.includes(normalizedSearch)
    )
  })

  const stats = [
    {
      label: 'Total trips',
      value: total,
      icon: Flag,
    },
    {
      label: 'Planning on this page',
      value: trips.filter(
        (trip) => trip.status === 'planning',
      ).length,
      icon: CalendarDays,
    },
    {
      label: 'Confirmed on this page',
      value: trips.filter(
        (trip) => trip.status === 'confirmed',
      ).length,
      icon: CheckCircle,
    },
    {
      label: 'Completed on this page',
      value: trips.filter(
        (trip) =>
          trip.status === 'completed' ||
          trip.status === 'closed',
      ).length,
      icon: Trophy,
    },
  ]

  const currentPage =
    Math.floor(offset / DEFAULT_TRIP_PAGE_SIZE) + 1

  const totalPages = Math.max(
    1,
    Math.ceil(total / DEFAULT_TRIP_PAGE_SIZE),
  )

  return (
    <div>


      <main className="mx-auto max-w-7xl p-5 md:p-8">

        <Link
          to="/dashboard"
          className="inline-flex items-center gap-2 text-sm text-ink-3 hover:text-ink"
        >
          <ArrowLeft size={17} />
          Back to Dashboard
        </Link>

        <section className="mt-6">

          <p className="text-xs font-semibold uppercase uppercase tracking-[0.1em] text-gold">
            Trip workspace
          </p>

          <h2 className="mt-2 text-3xl font-normal md:text-4xl">
            My Trips
          </h2>

          <p className="mt-2 text-ink-3">
            Everything you need for your next golf adventure.
          </p>

        </section>

        <Hero scene={SCENES.desert} className="mt-7 rounded-2xl p-7 shadow-lift md:p-12">

          <div className="max-w-2xl">

            <p className="text-xs font-semibold uppercase tracking-[0.1em] text-gold-light">
              YOUR NEXT GOLF ADVENTURE
            </p>

            <h2 className="mt-5 text-3xl font-normal leading-tight md:text-5xl">
              Great trips. Better memories.
            </h2>

            <p className="mt-4 max-w-lg leading-relaxed text-gold-light">
              Bring your golf community together and manage
              every stage of your journey.
            </p>

            {canCreateTrip ? (

              <Link
                to="/trips/create"
                className="mt-7 inline-flex items-center gap-2 rounded-md bg-gold-light px-5 py-3 font-semibold text-ink hover:bg-white"
              >
                <Plus size={20} />
                Create Trip
              </Link>

            ) : groupsQuery.isPending ? (

              <p className="mt-6 text-sm text-gold-light">
                Checking trip creation permissions...
              </p>

            ) : groupsQuery.isError ? (

              <p role="alert" className="mt-6 text-sm">
                Unable to verify trip creation permissions.
              </p>

            ) : (

              <div className="mt-6">

                <p className="text-sm text-gold-light">
                  An active group organizer can create a trip.
                </p>

                <Link
                  to="/groups"
                  className="mt-3 inline-block text-sm font-semibold underline"
                >
                  Manage your groups
                </Link>

              </div>

            )}

          </div>

        </Hero>

        {tripsQuery.isPending ? (

          <div
            role="status"
            className="mt-8 flex items-center justify-center gap-3 rounded-xl border border-line bg-white p-12"
          >
            <RefreshCw size={22} className="animate-spin" />
            Loading your golf trips...
          </div>

        ) : tripsQuery.isError ? (

          <div
            role="alert"
            className="mt-8 rounded-xl border border-danger bg-danger-bg p-6"
          >

            <div className="flex items-center gap-2 font-semibold text-danger">
              <AlertCircle size={20} />
              Unable to load your trips.
            </div>

            <p className="mt-2 text-sm text-danger">
              Check your connection and try again.
            </p>

            <button
              type="button"
              onClick={() => void tripsQuery.refetch()}
              className="mt-4 rounded-lg border border-danger bg-white px-4 py-2 text-sm"
            >
              Try again
            </button>

          </div>

        ) : (

          <>

            <section
              aria-label="Trip statistics"
              className="stagger mt-8 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
            >

              {stats.map((stat) => {

                const Icon = stat.icon

                return (
                  <article
                    key={stat.label}
                    className="rounded-xl border border-line bg-white p-5 shadow-card transition-shadow hover:shadow-lift"
                  >

                    <div className="flex items-center justify-between gap-3">

                      <p className="text-sm text-ink-3">
                        {stat.label}
                      </p>

                      <div className="rounded-full bg-stone p-3 text-gold-deep">
                        <Icon size={21} />
                      </div>

                    </div>

                    <p className="mt-4 text-3xl font-bold">
                      {stat.value}
                    </p>

                  </article>
                )
              })}

            </section>

            <section className="mt-9">

              <div className="flex flex-wrap items-center justify-between gap-4">

                <div>

                  <h3 className="text-2xl font-normal">
                    Your golf trips
                  </h3>

                  <p className="mt-1 text-sm text-ink-3">
                    Browse and manage your trips.
                  </p>

                </div>

                <button
                  type="button"
                  onClick={() => {
                    void tripsQuery.refetch()
                    void groupsQuery.refetch()
                  }}
                  disabled={
                    tripsQuery.isFetching ||
                    groupsQuery.isFetching
                  }
                  className="inline-flex items-center gap-2 rounded-md border border-line bg-white px-4 py-3 text-sm disabled:opacity-50"
                >
                  <RefreshCw
                    size={17}
                    className={
                      tripsQuery.isFetching ||
                      groupsQuery.isFetching
                        ? 'animate-spin'
                        : ''
                    }
                  />
                  Refresh
                </button>

              </div>

              <div className="mt-5 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-white p-4">

                <div className="flex min-w-0 flex-1 items-center gap-2 rounded-md border border-line-strong px-3">

                  <Search
                    size={19}
                    className="shrink-0 text-ink-3"
                  />

                  <input
                    type="search"
                    aria-label="Search trips on this page"
                    placeholder="Search trips..."
                    value={search}
                    onChange={(event) =>
                      setSearch(event.target.value)
                    }
                    className="w-full min-w-0 bg-transparent py-3 text-sm outline-none"
                  />

                </div>

                <select
                  aria-label="Filter by trip status"
                  value={statusFilter}
                  onChange={(event) =>
                    setStatusFilter(
                      event.target.value as StatusFilter,
                    )
                  }
                  className="rounded-md border border-line-strong bg-white px-4 py-3 text-sm"
                >

                  <option value="all">
                    All statuses
                  </option>

                  {Object.entries(TRIP_STATUS_LABELS).map(
                    ([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ),
                  )}

                </select>

                <div
                  role="group"
                  aria-label="Trip display mode"
                  className="flex rounded-md border border-line-strong p-1"
                >

                  <button
                    type="button"
                    aria-label="Card view"
                    aria-pressed={viewMode === 'grid'}
                    onClick={() => setViewMode('grid')}
                    className={`rounded-lg p-2.5 ${
                      viewMode === 'grid'
                        ? 'bg-navy text-white'
                        : 'text-ink-3'
                    }`}
                  >
                    <LayoutGrid size={19} />
                  </button>

                  <button
                    type="button"
                    aria-label="Table view"
                    aria-pressed={viewMode === 'table'}
                    onClick={() => setViewMode('table')}
                    className={`rounded-lg p-2.5 ${
                      viewMode === 'table'
                        ? 'bg-navy text-white'
                        : 'text-ink-3'
                    }`}
                  >
                    <List size={19} />
                  </button>

                </div>

              </div>

              <p
                aria-live="polite"
                className="mt-4 text-xs text-ink-3"
              >
                {filteredTrips.length} matching trips on this page.
                Search and filters apply to the current page.
              </p>

              <div className="mt-5">

                {filteredTrips.length === 0 ? (

                  <div className="rounded-xl border border-dashed border-line-strong bg-white p-10 text-center md:p-16">

                    <div className="mx-auto flex h-20 w-20 items-center justify-center rounded-full bg-stone text-gold">
                      <Flag size={38} />
                    </div>

                    <h3 className="mt-6 text-xl font-normal">

                      {total === 0
                        ? 'Your first golf trip awaits'
                        : 'No matching trips on this page'}

                    </h3>

                    <p className="mx-auto mt-3 max-w-md text-sm leading-relaxed text-ink-3">

                      {total === 0
                        ? 'Create a trip, bring your group together and start planning your next golf experience.'
                        : 'Try changing your search or status filter, or browse another page.'}

                    </p>

                    {total === 0 && canCreateTrip && (

                      <Link
                        to="/trips/create"
                        className="mt-6 inline-flex items-center gap-2 rounded-md bg-navy px-5 py-3 text-sm font-semibold text-white"
                      >
                        <Plus size={18} />
                        Create your first trip
                      </Link>

                    )}

                    {total > 0 && (
                      <button
                        type="button"
                        onClick={() => {
                          setSearch('')
                          setStatusFilter('all')
                        }}
                        className="mt-5 rounded-md border border-line-strong px-4 py-2 text-sm"
                      >
                        Clear filters
                      </button>
                    )}

                  </div>

                ) : viewMode === 'grid' ? (

                  <div className="stagger grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">

                    {filteredTrips.map((trip) => (
                      <TripCard
                        key={trip.id}
                        trip={trip}
                        groupName={groupNames[trip.group_id]}
                      />
                    ))}

                  </div>

                ) : (

                  <TripTable
                    trips={filteredTrips}
                    groupNames={groupNames}
                  />

                )}

              </div>

              {total > 0 && (

                <div className="mt-6 flex flex-wrap items-center justify-between gap-4">

                  <p className="text-sm text-ink-3">
                    Page {currentPage} of {totalPages}
                    {' - '}
                    {total} total trips
                  </p>

                  <div className="flex items-center gap-3">

                    <button
                      type="button"
                      disabled={offset === 0}
                      onClick={() =>
                        setOffset((value) =>
                          Math.max(
                            0,
                            value - DEFAULT_TRIP_PAGE_SIZE,
                          ),
                        )
                      }
                      className="flex items-center gap-2 rounded-md border border-line-strong bg-white px-4 py-2 text-sm disabled:opacity-40"
                    >
                      <ChevronLeft size={17} />
                      Previous
                    </button>

                    <button
                      type="button"
                      disabled={
                        offset + DEFAULT_TRIP_PAGE_SIZE >= total
                      }
                      onClick={() =>
                        setOffset((value) =>
                          value + DEFAULT_TRIP_PAGE_SIZE,
                        )
                      }
                      className="flex items-center gap-2 rounded-md border border-line-strong bg-white px-4 py-2 text-sm disabled:opacity-40"
                    >
                      Next
                      <ChevronRight size={17} />
                    </button>

                  </div>

                </div>

              )}

            </section>

          </>

        )}

        <footer className="mt-12 text-center text-xs text-ink-3">
          GolfTrip Connect - Plan together. Play together.
        </footer>

      </main>

    </div>
  )
}
