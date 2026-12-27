import { useState } from 'react'
import { isAxiosError } from 'axios'

import { useUpdateMemberRole } from '../hooks/useUpdateMemberRole'

import type {
  GroupRole,
  GroupMemberListItem,
} from '../types/group.types'

interface Props {
  groupId: string
  member: GroupMemberListItem
  onClose: () => void
}

const roleLabels: Record<GroupRole, string> = {
  organizer: 'Organizer',
  co_organizer: 'Co-organizer',
  player: 'Player',
}

export default function ChangeMemberRoleForm({
  groupId,
  member,
  onClose,
}: Props) {

  const [role, setRole] = useState<GroupRole>(member.role)

  const updateRole = useUpdateMemberRole(groupId)

  async function saveRole() {
    if (role === member.role || updateRole.isPending) {
      return
    }

    try {
      await updateRole.mutateAsync({
        userId: member.user_id,
        role,
      })

      onClose()
    } catch {
      // Display mutation error below.
    }
  }

  const errorMessage =
    isAxiosError(updateRole.error) &&
    typeof updateRole.error.response?.data?.detail === 'string'
      ? updateRole.error.response.data.detail
      : 'Unable to change member role. Please try again.'

  return (
    <section className="mt-5 mb-5 bg-canvas border border-line rounded-xl p-6">

      <h3 className="text-xl font-normal">
        Change Member Role
      </h3>

      <p className="font-semibold mt-4">
        {member.display_name}
      </p>

      <p className="text-sm text-ink-3 mt-1">
        Current role: {roleLabels[member.role]}
      </p>

      <div className="mt-5">

        <label
          htmlFor="new-member-role"
          className="block text-sm font-semibold mb-2"
        >
          New role
        </label>

        <select
          id="new-member-role"
          value={role}
          onChange={(event) =>
            setRole(event.target.value as GroupRole)
          }
          disabled={updateRole.isPending}
          className="w-full bg-white border rounded-md px-4 py-3"
        >
          <option value="player">Player</option>
          <option value="co_organizer">Co-organizer</option>
          <option value="organizer">Organizer</option>
        </select>

      </div>

      {role === 'organizer' && member.role !== 'organizer' && (
        <p className="mt-4 text-sm text-warn bg-warn-bg rounded-lg p-3">
          This member will receive permission to manage the
          group and its members.
        </p>
      )}

      {updateRole.isError && (
        <p
          role="alert"
          className="mt-4 bg-danger-bg text-danger rounded-lg p-3"
        >
          {errorMessage}
        </p>
      )}

      <div className="mt-6 flex justify-end gap-3">

        <button
          type="button"
          onClick={onClose}
          disabled={updateRole.isPending}
          className="border rounded-md px-5 py-3 disabled:opacity-50"
        >
          Cancel
        </button>

        <button
          type="button"
          onClick={() => void saveRole()}
          disabled={
            updateRole.isPending ||
            role === member.role
          }
          className="bg-navy text-white rounded-md px-5 py-3 disabled:opacity-50"
        >
          {updateRole.isPending ? 'Saving...' : 'Save Role'}
        </button>

      </div>

    </section>
  )
}
