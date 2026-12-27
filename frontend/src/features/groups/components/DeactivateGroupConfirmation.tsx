import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { isAxiosError } from 'axios'
import { AlertTriangle } from 'lucide-react'

import { useDeactivateGroup } from '../hooks/useDeactivateGroup'
import { useAuthStore } from '../../auth/store/auth.store'
import type { Group } from '../types/group.types'
import { useApi } from '../../../lib/api'

interface Props {
  group: Group
  onClose: () => void
}

export default function DeactivateGroupConfirmation({
  group,
  onClose,
}: Props) {

  const [confirmation, setConfirmation] = useState('')

  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const userId = useAuthStore((state) => state.user?.id)

  const deactivateGroup = useDeactivateGroup(group.id)
  const mine = useApi<{ items: { group_id: string }[] }>('/api/trips?limit=100', 'trips')
  const trips = mine.data?.items.filter((t) => t.group_id === group.id).length ?? 0

  const confirmed = confirmation.trim() === group.name.trim()

  async function confirmDeactivation() {
    if (!confirmed || deactivateGroup.isPending) {
      return
    }

    try {
      await deactivateGroup.mutateAsync()

      await queryClient.cancelQueries({
        queryKey: ['groups', 'details', userId, group.id],
      })

      await queryClient.cancelQueries({
        queryKey: ['groups', 'members', userId, group.id],
      })

      queryClient.removeQueries({
        queryKey: ['groups', 'details', userId, group.id],
      })

      queryClient.removeQueries({
        queryKey: ['groups', 'members', userId, group.id],
      })

      navigate('/groups', { replace: true })

    } catch {
      // Display mutation error below.
    }
  }

  const errorMessage =
    isAxiosError(deactivateGroup.error) &&
    typeof deactivateGroup.error.response?.data?.detail === 'string'
      ? deactivateGroup.error.response.data.detail
      : 'Unable to deactivate group. Please try again.'

  return (
    <section className="mt-5 bg-danger-bg border border-danger rounded-xl p-6">

      <div className="flex items-center gap-3 text-danger">
        <AlertTriangle size={24} />

        <h3 className="text-xl font-normal">
          Deactivate Group?
        </h3>
      </div>

      <p className="mt-4 text-ink-2">
        Are you sure you want to deactivate{' '}
        <strong>{group.name}</strong>?
      </p>

      <p className="mt-3 text-sm text-ink-3">
        All members will lose access to this group.
        Existing group and membership records will be retained.
      </p>

      <p className="mt-3 text-sm text-danger">
        {trips > 0 && <strong className="mb-2 block">Every trip in this group disappears for everyone, {trips === 1 ? '1 trip' : `${trips} trips`} of yours included, with its plans, payments and scores.</strong>}
        Group reactivation is not currently available
        through the application.
      </p>

      <div className="mt-5">

        <label
          htmlFor="confirm-group-name"
          className="block text-sm font-semibold mb-2"
        >
          Type the exact group name to confirm
        </label>

        <input
          id="confirm-group-name"
          type="text"
          value={confirmation}
          onChange={(event) =>
            setConfirmation(event.target.value)
          }
          placeholder={group.name}
          autoComplete="off"
          disabled={deactivateGroup.isPending}
          className="w-full bg-white border rounded-md px-4 py-3"
        />

      </div>

      {deactivateGroup.isError && (
        <p
          role="alert"
          className="mt-4 bg-white text-danger rounded-lg p-3"
        >
          {errorMessage}
        </p>
      )}

      <div className="mt-6 flex flex-wrap justify-end gap-3">

        <button
          type="button"
          onClick={onClose}
          disabled={deactivateGroup.isPending}
          className="bg-white border rounded-md px-5 py-3 disabled:opacity-50"
        >
          Cancel
        </button>

        <button
          type="button"
          onClick={() => void confirmDeactivation()}
          disabled={!confirmed || deactivateGroup.isPending}
          className="bg-danger text-white rounded-md px-5 py-3 disabled:opacity-50"
        >
          {deactivateGroup.isPending
            ? 'Deactivating...'
            : 'Deactivate Group'}
        </button>

      </div>

    </section>
  )
}
