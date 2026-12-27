import { Link, useNavigate } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { isAxiosError } from 'axios'

import {
  ArrowLeft,
  Users,
  Plus,
  RefreshCw,
  AlertCircle,
} from 'lucide-react'

import {
  groupCreateSchema,
  type GroupCreateFormValues,
} from '../validation/group.schema'

import { useCreateGroup } from '../hooks/useCreateGroup'
import { Photo } from '../../../ui/Photo'
import { SCENES } from '../../../ui/photos'

export default function CreateGroupPage() {
  const navigate = useNavigate()
  const createGroup = useCreateGroup()

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<GroupCreateFormValues>({
    resolver: zodResolver(groupCreateSchema),
    defaultValues: {
      name: '',
      description: '',
    },
  })

  const busy = isSubmitting || createGroup.isPending

  async function onSubmit(values: GroupCreateFormValues) {
    try {
      await createGroup.mutateAsync({
        name: values.name,
        description: values.description || null,
      })

      navigate('/groups', { replace: true })
    } catch {
      // Mutation error is displayed below.
    }
  }

  const errorMessage =
    isAxiosError(createGroup.error) &&
    typeof createGroup.error.response?.data?.detail === 'string'
      ? createGroup.error.response.data.detail
      : 'Unable to create your group. Please try again.'

  return (
    <div>


      <main className="max-w-5xl mx-auto p-5 md:p-8">

        <Link
          to="/groups"
          className="inline-flex items-center gap-2 text-sm text-ink-3"
        >
          <ArrowLeft size={17} />
          Back to My Groups
        </Link>

        <div className="mt-6 grid items-start gap-6 lg:grid-cols-[1fr_20rem]">
        <section className="bg-white border border-line rounded-2xl p-6 md:p-9 shadow-card">

          <div className="w-14 h-14 bg-stone rounded-md flex items-center justify-center">
            <Users size={28} />
          </div>

          <h2 className="text-3xl font-normal mt-5">
            Create a golf group
          </h2>

          <p className="text-ink-3 mt-3">
            Bring your golf community together and start
            planning your next trip.
          </p>

          <form
            onSubmit={handleSubmit(onSubmit)}
            className="mt-8 space-y-6"
            noValidate
          >

            <div>

              <label
                htmlFor="group-name"
                className="block text-sm font-semibold mb-2"
              >
                Group name *
              </label>

              <input
                id="group-name"
                type="text"
                placeholder="Enter your group name"
                maxLength={150}
                required
                disabled={busy}
                aria-invalid={Boolean(errors.name)}
                aria-describedby={errors.name ? 'name-error' : undefined}
                {...register('name')}
                className="w-full border border-line-strong rounded-md px-4 py-3 disabled:opacity-50"
              />

              {errors.name && (
                <p
                  id="name-error"
                  role="alert"
                  className="text-sm text-danger mt-2"
                >
                  {errors.name.message}
                </p>
              )}

            </div>

            <div>

              <label
                htmlFor="group-description"
                className="block text-sm font-semibold mb-2"
              >
                Description (optional)
              </label>

              <textarea
                id="group-description"
                rows={5}
                maxLength={2000}
                disabled={busy}
                placeholder="Tell members what your group is about..."
                aria-invalid={Boolean(errors.description)}
                aria-describedby={errors.description ? 'description-error' : undefined}
                {...register('description')}
                className="w-full border border-line-strong rounded-md px-4 py-3 resize-y disabled:opacity-50"
              />

              {errors.description && (
                <p
                  id="description-error"
                  role="alert"
                  className="text-sm text-danger mt-2"
                >
                  {errors.description.message}
                </p>
              )}

            </div>

            <div className="bg-canvas rounded-md p-4 text-sm text-ink-3">
              You will automatically become the organizer
              of this group.
            </div>

            {createGroup.isError && (
              <div
                role="alert"
                className="flex items-center gap-3 bg-danger-bg border border-danger rounded-md p-4 text-sm text-danger"
              >
                <AlertCircle size={20} />
                {errorMessage}
              </div>
            )}

            <div className="flex flex-wrap justify-end gap-3 pt-5 border-t border-line">

              <button
                type="button"
                disabled={busy}
                onClick={() => navigate('/groups')}
                className="border border-line-strong rounded-md px-5 py-3 disabled:opacity-50"
              >
                Cancel
              </button>

              <button
                type="submit"
                disabled={busy}
                className="flex items-center gap-2 bg-navy text-white rounded-md px-5 py-3 font-semibold disabled:opacity-50"
              >
                {busy ? (
                  <>
                    <RefreshCw
                      size={18}
                      className="animate-spin"
                    />
                    Creating...
                  </>
                ) : (
                  <>
                    <Plus size={18} />
                    Create Group
                  </>
                )}
              </button>

            </div>

          </form>

        </section>
          <aside className="on-navy overflow-hidden rounded-2xl bg-navy text-canvas shadow-lift lg:sticky lg:top-24">
            <div className="relative h-40"><Photo scene={SCENES.evening} sizes="320px" /></div>
            <div className="space-y-4 p-6">
              <p className="font-display text-2xl">Your golf community</p>
              <ol className="space-y-3 text-sm text-canvas/90">
              <li className="flex gap-3"><span aria-hidden className="grid size-7 shrink-0 place-items-center rounded-full bg-gold-light text-sm font-bold text-navy">1</span><span>Name the people you regularly play with.</span></li>
              <li className="flex gap-3"><span aria-hidden className="grid size-7 shrink-0 place-items-center rounded-full bg-gold-light text-sm font-bold text-navy">2</span><span>Add members and set who can organize.</span></li>
              <li className="flex gap-3"><span aria-hidden className="grid size-7 shrink-0 place-items-center rounded-full bg-gold-light text-sm font-bold text-navy">3</span><span>Start trips and keep your traditions.</span></li>
              </ol>
            </div>
          </aside>
        </div>

      </main>

    </div>
  )
}
