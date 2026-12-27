import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { isAxiosError } from 'axios'
import { UserPlus } from 'lucide-react'

import {
  addMemberSchema,
  type AddMemberFormValues,
} from '../validation/member.schema'

import { useAddMember } from '../hooks/useAddMember'

interface Props {
  groupId: string
  onClose: () => void
}

export default function AddMemberForm({
  groupId,
  onClose,
}: Props) {

  const addMember = useAddMember(groupId)

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<AddMemberFormValues>({
    resolver: zodResolver(addMemberSchema),
    defaultValues: {
      email: '',
      role: 'player',
    },
  })

  const busy = isSubmitting || addMember.isPending

  async function onSubmit(values: AddMemberFormValues) {
    try {
      await addMember.mutateAsync({
        email: values.email,
        role: values.role,
      })

      onClose()
    } catch {
      // Display mutation error below.
    }
  }

  const errorMessage =
    isAxiosError(addMember.error) &&
    typeof addMember.error.response?.data?.detail === 'string'
      ? addMember.error.response.data.detail
      : 'Unable to add member. Please try again.'

  return (
    <section className="mt-6 mb-6 bg-canvas border border-line rounded-xl p-6">

      <div className="flex items-center gap-3">
        <UserPlus size={24} />
        <h3 className="text-xl font-normal">
          Add Member
        </h3>
      </div>

      <form
        onSubmit={handleSubmit(onSubmit)}
        className="mt-5 space-y-5"
        noValidate
      >

        <div>
          <label
            htmlFor="member-email"
            className="block text-sm font-semibold mb-2"
          >
            Registered email *
          </label>

          <input
            id="member-email"
            type="email"
            {...register('email')}
            placeholder="player@example.com"
            disabled={busy}
            aria-invalid={Boolean(errors.email)}
            className="w-full bg-white border rounded-md px-4 py-3"
          />

          {errors.email && (
            <p role="alert" className="text-danger text-sm mt-2">
              {errors.email.message}
            </p>
          )}

          <p className="text-xs text-ink-3 mt-2">
            The user must already have a registered account.
          </p>
        </div>

        <div>
          <label
            htmlFor="member-role"
            className="block text-sm font-semibold mb-2"
          >
            Assign role
          </label>

          <select
            id="member-role"
            {...register('role')}
            disabled={busy}
            className="w-full bg-white border rounded-md px-4 py-3"
          >
            <option value="player">
              Player
            </option>

            <option value="co_organizer">
              Co-organizer
            </option>

            <option value="organizer">
              Organizer
            </option>
          </select>

          {errors.role && (
            <p role="alert" className="text-danger text-sm mt-2">
              {errors.role.message}
            </p>
          )}

          <p className="text-xs text-ink-3 mt-2">
            Organizers can manage the group and its members.
          </p>
        </div>

        {addMember.isError && (
          <p
            role="alert"
            className="bg-danger-bg text-danger rounded-lg p-3"
          >
            {errorMessage}
          </p>
        )}

        <div className="flex justify-end gap-3">

          <button
            type="button"
            onClick={onClose}
            disabled={busy}
            className="border rounded-md px-5 py-3 disabled:opacity-50"
          >
            Cancel
          </button>

          <button
            type="submit"
            disabled={busy}
            className="bg-navy text-white rounded-md px-5 py-3 disabled:opacity-50"
          >
            {busy ? 'Adding...' : 'Add Member'}
          </button>

        </div>

      </form>

    </section>
  )
}
