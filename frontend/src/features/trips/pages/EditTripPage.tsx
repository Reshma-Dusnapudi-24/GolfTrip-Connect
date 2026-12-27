import AssumptionsCard from '../../trip/Assumptions'
import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Save,
  LoaderCircle,
  Lock,
} from 'lucide-react'
import axios from 'axios'

import { useAuthStore } from '../../auth/store/auth.store'

import {
  useTripDetails,
  useOwnRSVP,
  useTripRSVPSummary,
} from '../hooks/useTripQueries'

import { useUpdateTrip } from '../hooks/useTripMutations'
import { canEditTrip } from '../utils/trip.permissions'

import type {
  Trip,
  TripUpdateRequest,
} from '../types/trip.types'
import { Hero } from '../../../ui/Photo'
import { SCENES } from '../../../ui/photos'

const inputClass =
  'mt-2 w-full rounded-md border border-line-strong bg-white px-4 py-3 text-sm outline-none focus:border-gold focus:ring-2 focus:ring-gold-light disabled:bg-stone'

interface EditTripFormProps {
  trip: Trip
  confirmedCount: number
}

function EditTripForm({
  trip,
  confirmedCount,
}: EditTripFormProps) {
  const navigate = useNavigate()
  const userId = useAuthStore((state) => state.user?.id)
  const updateTrip = useUpdateTrip(trip.id)
  const submitting = useRef(false)

  const [name, setName] = useState(trip.name)
  const [description, setDescription] = useState(trip.description ?? '')
  const [destination, setDestination] = useState(trip.destination ?? '')
  const [startDate, setStartDate] = useState(trip.start_date ?? '')
  const [endDate, setEndDate] = useState(trip.end_date ?? '')
  const [capacity, setCapacity] = useState(
    trip.capacity === null ? '' : String(trip.capacity),
  )
  const [currency, setCurrency] = useState(trip.currency)
  const [error, setError] = useState('')

  const isConfirmed = trip.status === 'confirmed'
  const detailsUrl = `/trips/${trip.id}`

  async function handleSubmit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault()

    if (submitting.current) return

    setError('')

    if (!name.trim() || name.trim().length > 150) {
      setError('Trip name must contain 1 to 150 characters.')
      return
    }

    if (description.trim().length > 5000) {
      setError('Description cannot exceed 5000 characters.')
      return
    }

    if (destination.trim().length > 250) {
      setError('Destination cannot exceed 250 characters.')
      return
    }

    if (startDate && endDate && endDate < startDate) {
      setError('End date cannot be before start date.')
      return
    }

    if (
      isConfirmed &&
      (!destination.trim() || !startDate || !endDate)
    ) {
      setError(
        'Confirmed trips require destination and travel dates.',
      )
      return
    }

    const capacityValue =
      capacity.trim() === '' ? null : Number(capacity)

    if (
      capacityValue !== null &&
      (
        !Number.isInteger(capacityValue) ||
        capacityValue <= 0 ||
        capacityValue > 2147483647
      )
    ) {
      setError('Capacity must be a positive whole number.')
      return
    }

    if (
      capacityValue !== null &&
      capacityValue < confirmedCount
    ) {
      setError(
        `Capacity cannot be below ${confirmedCount} confirmed participants.`,
      )
      return
    }

    const normalizedCurrency = currency.trim().toUpperCase()

    if (!/^[A-Z]{3}$/.test(normalizedCurrency)) {
      setError('Currency must contain three letters.')
      return
    }

    const payload: TripUpdateRequest = {}

    if (name.trim() !== trip.name) {
      payload.name = name.trim()
    }

    if ((description.trim() || null) !== trip.description) {
      payload.description = description.trim() || null
    }

    if ((destination.trim() || null) !== trip.destination) {
      payload.destination = destination.trim() || null
    }

    if ((startDate || null) !== trip.start_date) {
      payload.start_date = startDate || null
    }

    if ((endDate || null) !== trip.end_date) {
      payload.end_date = endDate || null
    }

    if (capacityValue !== trip.capacity) {
      payload.capacity = capacityValue
    }

    if (!isConfirmed && normalizedCurrency !== trip.currency) {
      payload.currency = normalizedCurrency
    }

    if (Object.keys(payload).length === 0) {
      setError('No changes have been made.')
      return
    }

    submitting.current = true

    try {
      await updateTrip.mutateAsync(payload)

      if (useAuthStore.getState().user?.id === userId) {
        navigate(detailsUrl, { replace: true })
      }
    } catch (err: unknown) {
      if (axios.isAxiosError(err)) {
        const status = err.response?.status

        if (status === 401) {
          setError('Your session has expired. Please sign in again.')
        } else if (status === 403) {
          setError('You do not have permission to edit this trip.')
        } else if (status === 404) {
          setError('This trip is no longer available.')
        } else if (status === 409) {
          setError(
            'The update conflicts with current trip information. Review the latest trip details before retrying.',
          )
        } else if (status === 422) {
          setError('Please check the trip information you entered.')
        } else if (!err.response) {
          setError(
            'Connection interrupted. Check Trip Details before retrying.',
          )
        } else {
          setError('Unable to update the trip. Please try again later.')
        }
      } else {
        setError('An unexpected error occurred.')
      }
    } finally {
      submitting.current = false
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="mt-7 rounded-2xl shadow-card border border-line bg-white p-6 shadow-sm md:p-8"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl font-normal">
          Trip information
        </h2>

        <span className="rounded-full bg-stone px-4 py-2 text-xs font-semibold capitalize">
          {trip.status.replaceAll('_', ' ')}
        </span>
      </div>

      <p className="mt-2 text-sm text-ink-3">
        Update your trip information and travel plans.
      </p>

      {error && (
        <div
          role="alert"
          className="mt-5 rounded-md border border-danger bg-danger-bg p-4 text-sm text-danger"
        >
          {error}
        </div>
      )}

      <fieldset
        disabled={updateTrip.isPending}
        className="mt-7 space-y-6 disabled:opacity-60"
      >
        <div>
          <label htmlFor="name" className="text-sm font-semibold">
            Trip name *
          </label>

          <input
            id="name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            maxLength={150}
            required
            className={inputClass}
          />
        </div>

        <div>
          <label htmlFor="description" className="text-sm font-semibold">
            Description
          </label>

          <textarea
            id="description"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            rows={4}
            maxLength={5000}
            className={inputClass}
          />
        </div>

        <div className="rounded-md border border-line bg-canvas p-4">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Lock size={16} />
            Golf group association
          </div>

          <p className="mt-2 text-sm text-ink-3">
            This trip remains associated with its existing golf group.
          </p>

          <Link
            to={`/groups/${trip.group_id}`}
            className="mt-2 inline-block text-sm font-semibold underline"
          >
            View golf group
          </Link>
        </div>

        <div>
          <label htmlFor="destination" className="text-sm font-semibold">
            Destination {isConfirmed && '*'}
          </label>

          <input
            id="destination"
            value={destination}
            onChange={(event) => setDestination(event.target.value)}
            maxLength={250}
            required={isConfirmed}
            className={inputClass}
          />
        </div>

        <div className="grid gap-5 md:grid-cols-2">

          <div>
            <label htmlFor="start-date" className="text-sm font-semibold">
              Start date {isConfirmed && '*'}
            </label>

            <input
              id="start-date"
              type="date"
              value={startDate}
              onChange={(event) => setStartDate(event.target.value)}
              required={isConfirmed}
              className={inputClass}
            />
          </div>

          <div>
            <label htmlFor="end-date" className="text-sm font-semibold">
              End date {isConfirmed && '*'}
            </label>

            <input
              id="end-date"
              type="date"
              min={startDate || undefined}
              value={endDate}
              onChange={(event) => setEndDate(event.target.value)}
              required={isConfirmed}
              className={inputClass}
            />
          </div>

          <div>
            <label htmlFor="capacity" className="text-sm font-semibold">
              Participant capacity
            </label>

            <input
              id="capacity"
              type="number"
              min={Math.max(1, confirmedCount)}
              max={2147483647}
              step={1}
              value={capacity}
              onChange={(event) => setCapacity(event.target.value)}
              placeholder="Unlimited"
              className={inputClass}
            />

            <p className="mt-2 text-xs text-ink-3">
              {confirmedCount} confirmed participants.
              Leave blank for unlimited capacity.
            </p>
          </div>

          <div>
            <label htmlFor="currency" className="text-sm font-semibold">
              Trip currency
            </label>

            <input
              id="currency"
              value={currency}
              onChange={(event) =>
                setCurrency(event.target.value.toUpperCase())
              }
              maxLength={3}
              pattern="[A-Za-z]{3}"
              required
              disabled={isConfirmed}
              className={inputClass}
            />

            {isConfirmed && (
              <p className="mt-2 flex items-center gap-2 text-xs text-ink-3">
                <Lock size={14} />
                Currency is locked after confirmation.
              </p>
            )}
          </div>

        </div>

        <div className="flex flex-wrap justify-end gap-3 border-t border-line pt-6">

          <button
            type="button"
            onClick={() => navigate(detailsUrl)}
            className="rounded-md border border-line-strong px-6 py-3 text-sm font-semibold"
          >
            Cancel
          </button>

          <button
            type="submit"
            disabled={updateTrip.isPending || !name.trim()}
            className="inline-flex items-center gap-2 rounded-md bg-navy px-6 py-3 text-sm font-semibold text-white hover:bg-navy-2 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {updateTrip.isPending ? (
              <>
                <LoaderCircle size={18} className="animate-spin" />
                Saving Changes...
              </>
            ) : (
              <>
                <Save size={18} />
                Save Changes
              </>
            )}
          </button>

        </div>

      </fieldset>
    </form>
  )
}

function EditTripPage() {
  const { tripId = '' } = useParams()
  const user = useAuthStore((state) => state.user)

  const tripQuery = useTripDetails(tripId)

  const participantQuery = useOwnRSVP(
    tripId,
    tripQuery.isSuccess,
  )

  const trip = tripQuery.data

  const allowed =
    tripQuery.isSuccess &&
    participantQuery.isSuccess &&
    canEditTrip(
      trip,
      participantQuery.data,
      user?.id,
    )

  const summaryQuery = useTripRSVPSummary(
    tripId,
    allowed,
  )

  const loading =
    tripQuery.isPending ||
    (tripQuery.isSuccess && participantQuery.isPending) ||
    (allowed && summaryQuery.isPending)

  const failed =
    tripQuery.isError ||
    participantQuery.isError ||
    (allowed && summaryQuery.isError)

  return (
    <div className="text-ink">


      <main className="mx-auto max-w-5xl px-5 py-8">

        <Link
          to={`/trips/${tripId}`}
          className="mb-7 inline-flex items-center gap-2 text-sm text-ink-3 hover:text-ink"
        >
          <ArrowLeft size={18} />
          Back to Trip Details
        </Link>

        <Hero scene={SCENES.dawn} className="rounded-2xl p-8 shadow-lift md:p-10">

          <p className="text-xs font-semibold uppercase tracking-[0.1em] text-gold-light">
            TRIP MANAGEMENT
          </p>

          <h1 className="mt-4 text-4xl font-normal">
            Edit your golf trip
          </h1>

          <p className="mt-3 text-gold-light">
            Keep your golf community travel plans up to date.
          </p>

        </Hero>

        {loading ? (
          <div role="status" className="mt-7 flex items-center gap-3 rounded-xl bg-white p-8">
            <LoaderCircle size={22} className="animate-spin" />
            Loading trip information...
          </div>
        ) : failed ? (
          <div role="alert" className="mt-7 rounded-xl border border-danger bg-white p-8">
            <h2 className="font-normal">
              Unable to load editing information
            </h2>

            <p className="mt-2 text-sm text-ink-3">
              The trip may be unavailable or you may not have access.
            </p>

            <button
              type="button"
              onClick={() => window.location.reload()}
              className="mt-4 font-semibold underline"
            >
              Reload page
            </button>
          </div>
        ) : !allowed ? (
          <div role="alert" className="mt-7 rounded-xl border border-warn bg-white p-8">
            <Lock size={24} />

            <h2 className="mt-3 text-xl font-normal">
              Editing unavailable
            </h2>

            <p className="mt-2 text-sm text-ink-3">
              Your trip role or the current trip status does not permit editing.
            </p>
          </div>
        ) : trip && summaryQuery.data ? (
          <EditTripForm
            key={trip.id}
            trip={trip}
            confirmedCount={
              summaryQuery.data.confirmed_capacity_count
            }
          />
        ) : null}

        {allowed && trip && (
          <div className="mt-7">
            <AssumptionsCard tripId={trip.id} />
          </div>
        )}

      </main>
    </div>
  )
}

export default EditTripPage
