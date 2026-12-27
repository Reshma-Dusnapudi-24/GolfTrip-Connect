import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Plus, LoaderCircle } from 'lucide-react'
import axios from 'axios'

import { useAuthStore } from '../../auth/store/auth.store'
import { Input } from '../../../ui'
import { CharacterInput } from '../../trip/Assumptions'
import { groupService } from '../../groups/services/group.service'
import { useCreateTrip } from '../hooks/useTripMutations'
import type { TripCreateRequest } from '../types/trip.types'
import { Hero, Photo } from '../../../ui/Photo'
import { SCENES } from '../../../ui/photos'

const inputClass =
  'mt-2 w-full rounded-md border border-line-strong bg-white px-4 py-3 text-sm outline-none focus:border-gold focus:ring-2 focus:ring-gold-light'

export default function CreateTripPage() {
  const navigate = useNavigate()
  const user = useAuthStore((state) => state.user)
  const createTrip = useCreateTrip()
  const submitting = useRef(false)

  const [groupId, setGroupId] = useState('')
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [destination, setDestination] = useState('')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [capacity, setCapacity] = useState('')
  const [currency, setCurrency] = useState('USD')
  const [budget, setBudget] = useState('')
  const [character, setCharacter] = useState('')
  const [origins, setOrigins] = useState('')
  const [myOrigin, setMyOrigin] = useState('')
  const [error, setError] = useState('')

  const groupsQuery = useQuery({
    queryKey: ['trip-create-groups', user?.id],
    queryFn: () => groupService.listMyGroups(),
    enabled: Boolean(user?.id),
    retry: false,
    staleTime: 0,
  })

  const eligibleGroups =
    groupsQuery.data?.items.filter(
      (group) =>
        group.is_active &&
        group.role === 'organizer',
    ) ?? []

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()

    if (submitting.current) return

    setError('')

    if (
      groupsQuery.isError ||
      groupsQuery.isFetching ||
      !eligibleGroups.some((group) => group.id === groupId)
    ) {
      setError('Please select an eligible active golf group.')
      return
    }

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

    if (budget !== '' && !/^\d+(\.\d{1,2})?$/.test(budget.trim())) {
      setError('Budget per golfer must be zero or more, with at most two decimals.')
      return
    }

    const normalizedCurrency = currency.trim().toUpperCase()

    if (!/^[A-Z]{3}$/.test(normalizedCurrency)) {
      setError('Currency must contain three letters.')
      return
    }

    const payload: TripCreateRequest = {
      group_id: groupId,
      name: name.trim(),
      description: description.trim() || null,
      destination: destination.trim() || null,
      start_date: startDate || null,
      end_date: endDate || null,
      capacity: capacityValue,
      currency: normalizedCurrency,
      budget_per_person: budget.trim() || null,
      trip_character: character.trim() || null,
      proposed_origins: origins.trim() || null,
      my_origin: myOrigin.trim() || null,
    }

    submitting.current = true

    try {
      const created = await createTrip.mutateAsync(payload)

      if (useAuthStore.getState().user?.id === user?.id) {
        navigate(`/trips/${created.id}`, { replace: true })
      }
    } catch (err: unknown) {
      if (axios.isAxiosError(err)) {
        const status = err.response?.status

        if (status === 401) {
          setError('Your session has expired. Please sign in again.')
        } else if (status === 403) {
          setError('You do not have permission to create this trip.')
        } else if (status === 404) {
          setError('The selected group is no longer available.')
        } else if (status === 409) {
          setError('The trip could not be created due to a conflict.')
        } else if (status === 422) {
          setError('Please check the trip information you entered.')
        } else if (!err.response) {
          setError('Connection interrupted. Check My Trips before retrying.')
        } else {
          setError('Unable to create the trip. Please try again later.')
        }
      } else {
        setError('An unexpected error occurred. Check My Trips before retrying.')
      }
    } finally {
      submitting.current = false
    }
  }

  return (
    <div className="text-ink">


      <main className="mx-auto max-w-6xl px-5 py-8">

        <Link
          to="/trips"
          className="mb-7 inline-flex items-center gap-2 text-sm text-ink-3 hover:text-ink"
        >
          <ArrowLeft size={18} />
          Back to My Trips
        </Link>

        <Hero scene={SCENES.coast} className="rounded-2xl p-8 shadow-lift md:p-10">

          <p className="text-xs font-semibold uppercase tracking-[0.1em] text-gold-light">
            PLAN YOUR NEXT GOLF ADVENTURE
          </p>

          <h1 className="mt-4 text-4xl font-normal">
            Create a Trip
          </h1>

          <p className="mt-3 text-gold-light">
            Bring your golf community together and start
            planning your next memorable journey.
          </p>

        </Hero>

        <div className="mt-7 grid items-start gap-6 lg:grid-cols-[1fr_20rem]">
        <form
          onSubmit={handleSubmit}
          className="rounded-2xl border border-line bg-white p-6 shadow-card md:p-8"
        >

          <h2 className="text-2xl font-normal">
            Trip information
          </h2>

          <p className="mt-2 text-sm text-ink-3">
            Start with the basics. Destination and dates
            can be finalized later.
          </p>

          {error && (
            <div
              role="alert"
              ref={(node) => node?.scrollIntoView({ block: 'center' })}
              className="mt-5 rounded-md border border-danger bg-danger-bg p-4 text-sm text-danger"
            >
              {error}
            </div>
          )}

          {groupsQuery.isError && (
            <div role="alert" className="mt-5 rounded-md bg-danger-bg p-4 text-sm text-danger">
              Unable to load your golf groups.
              <button
                type="button"
                onClick={() => void groupsQuery.refetch()}
                className="ml-3 font-semibold underline"
              >
                Retry
              </button>
            </div>
          )}

          <fieldset
            disabled={createTrip.isPending}
            className="mt-7 space-y-6 disabled:opacity-60"
          >

            <div>
              <label htmlFor="group" className="text-sm font-semibold">
                Golf group *
              </label>

              <select
                id="group"
                value={groupId}
                onChange={(event) => setGroupId(event.target.value)}
                required
                disabled={
                  groupsQuery.isPending ||
                  groupsQuery.isError ||
                  eligibleGroups.length === 0
                }
                className={inputClass}
              >
                <option value="">
                  {groupsQuery.isPending
                    ? 'Loading golf groups...'
                    : 'Select your golf group'}
                </option>

                {eligibleGroups.map((group) => (
                  <option key={group.id} value={group.id}>
                    {group.name}
                  </option>
                ))}
              </select>

              {groupsQuery.isSuccess && eligibleGroups.length === 0 && (
                <p className="mt-2 text-sm text-warn">
                  You need an active group where you are
                  an organizer to create a trip.
                  <Link
                    to="/groups"
                    className="ml-2 font-semibold underline"
                  >
                    My Groups
                  </Link>
                </p>
              )}
            </div>

            <div>
              <label htmlFor="name" className="text-sm font-semibold">
                Trip name *
              </label>
              <input
                id="name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="e.g. Scottsdale Golf Getaway"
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
                placeholder="Describe your upcoming golf trip..."
                rows={4}
                maxLength={5000}
                className={inputClass}
              />
            </div>

            <div>
              <label htmlFor="destination" className="text-sm font-semibold">
                Destination
              </label>
              <input
                id="destination"
                value={destination}
                onChange={(event) => setDestination(event.target.value)}
                placeholder="e.g. Scottsdale, Arizona"
                maxLength={250}
                className={inputClass}
              />
              <p className="mt-2 text-xs text-ink-3">
                Optional. Your group can decide the destination later.
              </p>
            </div>

            <div className="grid gap-5 md:grid-cols-2">

              <div>
                <label htmlFor="start-date" className="text-sm font-semibold">
                  Start date
                </label>
                <input
                  id="start-date"
                  type="date"
                  value={startDate}
                  onChange={(event) => setStartDate(event.target.value)}
                  className={inputClass}
                />
              </div>

              <div>
                <label htmlFor="end-date" className="text-sm font-semibold">
                  End date
                </label>
                <input
                  id="end-date"
                  type="date"
                  min={startDate || undefined}
                  value={endDate}
                  onChange={(event) => setEndDate(event.target.value)}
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
                  min={1}
                  max={2147483647}
                  step={1}
                  value={capacity}
                  onChange={(event) => setCapacity(event.target.value)}
                  placeholder="e.g. 12"
                  className={inputClass}
                />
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
                  className={inputClass}
                />
              </div>

            </div>

            <div className="space-y-5 border-t border-line pt-6">
              <div>
                <h3 className="text-xl font-normal">What you have in mind</h3>
                <p className="hint mt-1">All optional. These are proposals: they create no cost and can stay undecided.</p>
              </div>
              <div className="grid gap-5 md:grid-cols-2">
                <Input label={`Proposed budget per golfer (${currency || 'USD'})`} type="number" min={0} max={1000000} step="0.01"
                  inputMode="decimal" value={budget} onChange={(event) => setBudget(event.target.value)} placeholder="e.g. 1800" />
                <CharacterInput value={character} onChange={setCharacter} />
                <Input label="Expected starting cities" maxLength={300} value={origins} onChange={(event) => setOrigins(event.target.value)}
                  placeholder="Hyderabad, Bangalore, Mumbai" />
                <Input label="Where I will travel from" maxLength={120} value={myOrigin} onChange={(event) => setMyOrigin(event.target.value)}
                  hint="Each golfer adds their own later." />
              </div>
            </div>

            <div className="flex flex-wrap justify-end gap-3 border-t border-line pt-6">

              <button
                type="button"
                onClick={() => navigate('/trips')}
                className="rounded-md border border-line-strong px-6 py-3 text-sm font-semibold"
              >
                Cancel
              </button>

              <button
                type="submit"
                disabled={
                  createTrip.isPending ||
                  groupsQuery.isFetching ||
                  groupsQuery.isError ||
                  eligibleGroups.length === 0 ||
                  !groupId ||
                  !name.trim()
                }
                className="inline-flex items-center gap-2 rounded-md bg-navy px-6 py-3 text-sm font-semibold text-white hover:bg-navy-2 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {createTrip.isPending ? (
                  <>
                    <LoaderCircle size={18} className="animate-spin" />
                    Creating Trip...
                  </>
                ) : (
                  <>
                    <Plus size={18} />
                    Create Trip
                  </>
                )}
              </button>

            </div>

          </fieldset>

        </form>
          <aside className="on-navy overflow-hidden rounded-2xl bg-navy text-canvas shadow-lift lg:sticky lg:top-24">
            <div className="relative h-40"><Photo scene={SCENES.resort} sizes="320px" /></div>
            <div className="space-y-4 p-6">
              <p className="font-display text-2xl">After you create it</p>
              <ol className="space-y-3 text-sm text-canvas/90">
              <li className="flex gap-3"><span aria-hidden className="grid size-7 shrink-0 place-items-center rounded-full bg-gold-light text-sm font-bold text-navy">1</span><span>Invite golfers and collect their replies.</span></li>
              <li className="flex gap-3"><span aria-hidden className="grid size-7 shrink-0 place-items-center rounded-full bg-gold-light text-sm font-bold text-navy">2</span><span>Put real options to a vote and record the decision.</span></li>
              <li className="flex gap-3"><span aria-hidden className="grid size-7 shrink-0 place-items-center rounded-full bg-gold-light text-sm font-bold text-navy">3</span><span>Plan, split the costs, play and remember.</span></li>
              </ol>
            </div>
          </aside>
        </div>

      </main>

    </div>
  )
}
