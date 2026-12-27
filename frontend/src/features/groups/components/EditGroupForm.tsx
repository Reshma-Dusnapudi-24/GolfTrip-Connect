import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { isAxiosError } from 'axios'

import {
  groupCreateSchema,
  type GroupCreateFormValues,
} from '../validation/group.schema'

import { useUpdateGroup } from '../hooks/useUpdateGroup'
import type { Group } from '../types/group.types'

interface Props {
  group: Group
  onClose: () => void
}

export default function EditGroupForm({
  group,
  onClose,
}: Props) {
  const updateGroup = useUpdateGroup(group.id)

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<GroupCreateFormValues>({
    resolver: zodResolver(groupCreateSchema),
    defaultValues: {
      name: group.name,
      description: group.description ?? '',
    },
  })

  const busy = isSubmitting || updateGroup.isPending

  async function onSubmit(values: GroupCreateFormValues) {
    try {
      await updateGroup.mutateAsync({
        name: values.name,
        description: values.description || null,
      })

      onClose()
    } catch {
      // Display mutation error below.
    }
  }

  const errorMessage =
    isAxiosError(updateGroup.error) &&
    typeof updateGroup.error.response?.data?.detail === 'string'
      ? updateGroup.error.response.data.detail
      : 'Unable to update group. Please try again.'

  return (
    <section className="mt-6 bg-white border border-line rounded-xl p-6">

      <h3 className="text-xl font-normal">
        Edit Group
      </h3>

      <form
        onSubmit={handleSubmit(onSubmit)}
        className="mt-5 space-y-5"
        noValidate
      >

        <div>
          <label
            htmlFor="edit-group-name"
            className="block text-sm font-semibold mb-2"
          >
            Group name *
          </label>

          <input
            id="edit-group-name"
            {...register('name')}
            maxLength={150}
            disabled={busy}
            aria-invalid={Boolean(errors.name)}
            className="w-full border rounded-md px-4 py-3"
          />

          {errors.name && (
            <p role="alert" className="text-danger text-sm mt-2">
              {errors.name.message}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="edit-group-description"
            className="block text-sm font-semibold mb-2"
          >
            Description
          </label>

          <textarea
            id="edit-group-description"
            {...register('description')}
            rows={5}
            maxLength={2000}
            disabled={busy}
            className="w-full border rounded-md px-4 py-3"
          />

          {errors.description && (
            <p role="alert" className="text-danger text-sm mt-2">
              {errors.description.message}
            </p>
          )}
        </div>

        {updateGroup.isError && (
          <p role="alert" className="text-danger bg-danger-bg rounded-lg p-3">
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
            {busy ? 'Saving...' : 'Save Changes'}
          </button>

        </div>

      </form>

    </section>
  )
}
