import { Link } from 'react-router-dom'

import {
  ArrowLeft,
  Users,
  Plus,
  RefreshCw,
  AlertCircle,
} from 'lucide-react'

import { useMyGroups } from '../hooks/useGroups'
import GroupCard from '../components/GroupCard'
import { Hero } from '../../../ui/Photo'
import { SCENES } from '../../../ui/photos'

export default function MyGroupsPage() {

  const groupsQuery = useMyGroups()

  const groups = groupsQuery.data?.items ?? []

  const organizerCount = groups.filter(
    (group) => group.role === 'organizer',
  ).length

  return (
    <div>

      <main className="max-w-7xl mx-auto p-5 md:p-8">

        <Link
          to="/dashboard"
          className="inline-flex items-center gap-2 text-sm text-ink-3 hover:text-ink"
        >
          <ArrowLeft size={17} />
          Back to Dashboard
        </Link>

        <Hero scene={SCENES.resort} className="mt-7 rounded-2xl shadow-lift">
        <section className="rise flex flex-wrap justify-between items-center gap-4 p-7 md:p-12">

          <div>

            <h2 className="text-3xl font-normal md:text-5xl">
              My Groups
            </h2>

            <p className="text-canvas/90 mt-3">
              Manage your golf communities and plan trips together.
            </p>

          </div>

          <Link
  to="/groups/create"
  className="flex items-center gap-2 bg-gold-light text-navy rounded-md px-5 py-3 font-semibold transition-colors hover:bg-canvas"
>
  <Plus size={19} />
  Create Group
</Link>

        </section>
        </Hero>

        {groupsQuery.isPending ? (

          <div
            role="status"
            className="mt-8 bg-white rounded-xl border border-line p-10 flex items-center justify-center gap-3"
          >
            <RefreshCw size={22} className="animate-spin" />
            Loading your groups...
          </div>

        ) : groupsQuery.isError ? (

          <div
            role="alert"
            className="mt-8 bg-danger-bg border border-danger rounded-xl p-6"
          >

            <div className="flex items-center gap-2 text-danger font-semibold">
              <AlertCircle size={20} />
              Unable to load your groups.
            </div>

            <p className="text-sm text-danger mt-2">
              Please check your connection and try again.
            </p>

            <button
              type="button"
              onClick={() => void groupsQuery.refetch()}
              className="mt-4 bg-white border border-danger rounded-lg px-4 py-2 text-sm"
            >
              Try again
            </button>

          </div>

        ) : (

          <>

            <section className="stagger mt-8 grid grid-cols-1 sm:grid-cols-2 gap-5">

              <article className="bg-white border border-line rounded-xl p-6 shadow-card">

                <p className="text-sm text-ink-3">
                  Total groups
                </p>

                <p className="text-3xl font-bold mt-3">
                  {groupsQuery.data?.total ?? 0}
                </p>

              </article>

              <article className="bg-white border border-line rounded-xl p-6 shadow-card">

                <p className="text-sm text-ink-3">
                  Groups you organize
                </p>

                <p className="text-3xl font-bold mt-3">
                  {organizerCount}
                </p>

              </article>

            </section>

            <section className="mt-8">

              <div className="flex justify-between items-center gap-4 mb-5">

                <h3 className="text-xl font-normal">
                  Your golf groups
                </h3>

                <button
                  type="button"
                  onClick={() => void groupsQuery.refetch()}
                  disabled={groupsQuery.isFetching}
                  className="flex items-center gap-2 bg-white border border-line rounded-md px-4 py-2 text-sm disabled:opacity-50"
                >
                  <RefreshCw
                    size={16}
                    className={groupsQuery.isFetching ? 'animate-spin' : ''}
                  />
                  Refresh
                </button>

              </div>

              {groups.length === 0 ? (

                <div className="bg-white border border-line rounded-xl p-12 text-center">

                  <Users
                    size={42}
                    className="mx-auto text-ink-3"
                  />

                  <h3 className="text-xl font-normal mt-5">
                    No groups yet
                  </h3>

                  <p className="text-ink-3 mt-2">
                    Create or join a golf group to start planning trips.
                  </p>

                </div>

              ) : (

                <div className="stagger grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">

                  {groups.map((group) => (
                    <GroupCard
                      key={group.id}
                      group={group}
                    />
                  ))}

                </div>

              )}

            </section>

          </>

        )}

      </main>

    </div>
  )
}
