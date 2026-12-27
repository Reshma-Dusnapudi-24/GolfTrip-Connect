import { useState } from 'react'
import { isAxiosError } from 'axios'
import { AlertTriangle } from 'lucide-react'

import { useApi } from '../../../lib/api'
import { words } from '../../../lib/format'
import { useRemoveMember } from '../hooks/useRemoveMember'
import type { GroupMemberListItem } from '../types/group.types'

interface Props {
  groupId: string
  groupName: string
  member: GroupMemberListItem
  onClose: () => void
}

export default function RemoveMemberConfirmation({
  groupId,
  groupName,
  member,
  onClose,
}: Props) {

  const removeMember = useRemoveMember(groupId)
  const access = useApi<{ trip_id: string; trip_name: string; status: string; role: string; only_organizer: boolean; owes_money: boolean | null }[]>(
    `/api/groups/${groupId}/members/${member.user_id}/trip-access`, 'group-access')
  // Each trip is a choice. They start ticked, because removing someone usually means ending their access.
  const [kept, setKept] = useState<string[]>([])
  const revoke = (access.data ?? []).filter((t) => !t.only_organizer && !kept.includes(t.trip_id)).map((t) => t.trip_id)

  async function confirmRemoval() {
    if (removeMember.isPending) {
      return
    }

    try {
      await removeMember.mutateAsync({ targetUserId: member.user_id, revokeTrips: revoke })
      onClose()
    } catch {
      // Display mutation error below.
    }
  }

  const errorMessage =
    isAxiosError(removeMember.error) &&
    typeof removeMember.error.response?.data?.detail === 'string'
      ? removeMember.error.response.data.detail
      : 'Unable to remove member. Please try again.'

  return (
    <section className="mt-5 mb-5 bg-danger-bg border border-danger rounded-xl p-6">

      <div className="flex items-center gap-3 text-danger">
        <AlertTriangle size={24} />

        <h3 className="text-xl font-normal">
          Remove Member?
        </h3>
      </div>

      <p className="mt-4 text-ink-2">
        Are you sure you want to remove{' '}
        <strong>{member.display_name}</strong>
        {' '}from{' '}
        <strong>{groupName}</strong>?
      </p>

      <p className="mt-3 text-sm text-ink-3">
        This member will lose access to the group.
        They can be added again later.
      </p>

      {access.data && access.data.length > 0 && (
        <fieldset className="mt-4 rounded-lg bg-white p-4">
          <legend className="font-semibold">Also end their access to these trips</legend>
          <p className="text-sm text-ink-3">Votes, costs, payments and history are kept either way.</p>
          {access.data.map((t) => (
            <label key={t.trip_id} className="flex min-h-11 items-start gap-3 py-2 text-sm">
              <input type="checkbox" className="mt-0.5 size-5" disabled={t.only_organizer} checked={!t.only_organizer && !kept.includes(t.trip_id)}
                onChange={(e) => setKept(e.target.checked ? kept.filter((x) => x !== t.trip_id) : [...kept, t.trip_id])} />
              <span><span className="font-semibold">{t.trip_name}</span>, {words(t.role)}, {words(t.status)}
                {t.owes_money && <span className="block text-warn">Still owes money on this trip.</span>}
                {t.only_organizer && <span className="block text-warn">Only organizer: give the trip another organizer before ending this.</span>}</span>
            </label>
          ))}
        </fieldset>
      )}

      {removeMember.isError && (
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
          disabled={removeMember.isPending}
          className="bg-white border rounded-md px-5 py-3 disabled:opacity-50"
        >
          Cancel
        </button>

        <button
          type="button"
          onClick={() => void confirmRemoval()}
          disabled={removeMember.isPending}
          className="bg-danger text-white rounded-md px-5 py-3 disabled:opacity-50"
        >
          {removeMember.isPending
            ? 'Removing...'
            : 'Remove Member'}
        </button>

      </div>

    </section>
  )
}
