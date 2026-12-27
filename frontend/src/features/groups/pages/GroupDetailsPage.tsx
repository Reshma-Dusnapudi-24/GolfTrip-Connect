import DeactivateGroupConfirmation from '../components/DeactivateGroupConfirmation'
import RemoveMemberConfirmation from '../components/RemoveMemberConfirmation'
import ChangeMemberRoleForm from '../components/ChangeMemberRoleForm'
import AddMemberForm from '../components/AddMemberForm'
import { Photo } from '../../../ui/Photo'
import { coverFor } from '../../../ui/photos'
import { useState } from 'react'
import EditGroupForm from '../components/EditGroupForm'
import { Link, useParams } from 'react-router-dom'

import {
  ArrowLeft,
  Users,
  RefreshCw,
  AlertCircle,
} from 'lucide-react'

import {
  useGroupDetails,
  useGroupMembers,
} from '../hooks/useGroupDetails'

import { useAuthStore } from '../../auth/store/auth.store'
import type { GroupRole } from '../types/group.types'
import GroupHistory from '../components/GroupHistory'
import { Avatar } from '../../../ui/kit'

const roleLabels: Record<GroupRole, string> = {
  organizer: 'Organizer',
  co_organizer: 'Co-organizer',
  player: 'Player',
}

export default function GroupDetailsPage() {
  const { groupId = '' } = useParams()
  const [editing, setEditing] = useState(false)
  const [addingMember, setAddingMember] = useState(false)
  const [selectedMemberId, setSelectedMemberId] = useState<string | null>(null)
  const [removingMemberId, setRemovingMemberId] = useState<string | null>(null)
  const [deactivating, setDeactivating] = useState(false)

  const user = useAuthStore((state) => state.user)

  const groupQuery = useGroupDetails(groupId)
  const membersQuery = useGroupMembers(groupId)

  const group = groupQuery.data
  const members = membersQuery.data?.items ?? []

  const removingMember = members.find(
    (member) => member.id === removingMemberId,
  )

  const selectedMember = members.find(
    (member) => member.id === selectedMemberId,
  )

  const currentMembership = members.find(
    (member) => member.user_id === user?.id,
  )

  const organizerCount = members.filter(
    (member) => member.role === 'organizer',
  ).length

  const playerCount = members.filter(
    (member) => member.role === 'player',
  ).length

  const coOrganizerCount = members.filter(
    (member) => member.role === 'co_organizer',
  ).length

  const loading =
    groupQuery.isPending || membersQuery.isPending

  const failed =
    groupQuery.isError || membersQuery.isError

  function refresh() {
    void groupQuery.refetch()
    void membersQuery.refetch()
  }

  return (
    <div>


      <main className="max-w-7xl mx-auto p-5 md:p-8">

        <Link
          to="/groups"
          className="inline-flex items-center gap-2 text-sm text-ink-3"
        >
          <ArrowLeft size={17} />
          Back to My Groups
        </Link>

        {failed ? (

          <div
            role="alert"
            className="mt-8 bg-danger-bg border border-danger rounded-md p-6"
          >
            <div className="flex items-center gap-3 text-danger">
              <AlertCircle size={22} />
              Unable to load this group. It may be unavailable or you may not have access.
            </div>

            <button
              type="button"
              onClick={refresh}
              className="mt-4 border rounded-lg px-4 py-2"
            >
              Try again
            </button>
          </div>

        ) : loading ? (

          <div
            role="status"
            className="mt-8 bg-white rounded-md p-10 flex items-center justify-center gap-3"
          >
            <RefreshCw size={22} className="animate-spin" />
            Loading group details...
          </div>

        ) : group ? (

          <>

            <section className="mt-7 bg-white border border-line rounded-xl p-6 overflow-hidden shadow-card">

              <div className="relative -mx-6 -mt-6 mb-6 h-40 overflow-hidden bg-navy-2 sm:h-52">
                <Photo scene={coverFor(group.id)} eager sizes="(min-width: 1280px) 1216px, 100vw" className="kenburns" />
              </div>

              <div className="flex items-center gap-4">

                <div className="bg-stone rounded-md p-4">
                  <Users size={30} />
                </div>

                <div className="min-w-0">
                  <h2 className="text-3xl font-normal break-words">
                    {group.name}
                  </h2>

                  <p className="text-sm text-good mt-2">
                    {currentMembership
                      ? roleLabels[currentMembership.role]
                      : 'Member'}
                    {' | '}
                    {group.is_active ? 'Active group' : 'Inactive group'}
                  </p>
                </div>

              </div>

              {currentMembership?.role === 'organizer' && (
                <button
                  type="button"
                  onClick={() => setEditing(true)}
                  disabled={editing || deactivating}
                  className="mt-5 border border-navy text-ink rounded-md px-5 py-2 font-semibold disabled:opacity-50"
                >
                  Edit Group
                </button>
              )}

              <p className="mt-5 text-ink-3 whitespace-pre-wrap break-words">
                {group.description || 'No description provided.'}
              </p>

            </section>

            {editing && currentMembership?.role === 'organizer' && (
              <EditGroupForm
                key={group.id}
                group={group}
                onClose={() => setEditing(false)}
              />
            )}

            {currentMembership?.role === 'organizer' && (
              <section className="mt-6 rounded-2xl border border-danger/50 bg-danger-bg/40 p-5">

                <h3 className="text-xl font-normal text-danger">
                  Danger Zone
                </h3>

                <p className="mt-3 text-sm text-ink-3">
                  Deactivating this group will prevent all
                  members from accessing it.
                </p>

                <button
                  type="button"
                  onClick={() => setDeactivating(true)}
                  disabled={
                    deactivating ||
                    editing ||
                    addingMember ||
                    selectedMemberId !== null ||
                    removingMemberId !== null
                  }
                  className="mt-4 border border-danger text-danger rounded-md px-5 py-3 font-semibold disabled:opacity-50"
                >
                  Deactivate Group
                </button>

                {deactivating && (
                  <DeactivateGroupConfirmation
                    key={group.id}
                    group={group}
                    onClose={() => setDeactivating(false)}
                  />
                )}

              </section>
            )}

            <section aria-label="Member counts" className="mt-6 grid grid-cols-2 lg:grid-cols-4 gap-4">

              {[
                { label: 'Total members', value: members.length, about: 'Active members of this group.' },
                { label: 'Organizers', value: organizerCount, about: 'Edit the group, manage members and roles, and start trips.' },
                { label: 'Co-organizers', value: coOrganizerCount, about: 'Can see the group and keep its house rules.' },
                { label: 'Players', value: playerCount, about: 'Can see the group and be added to its trips.' },
              ].map((stat) => (

                <article
                  key={stat.label}
                  className="bg-white border border-line rounded-2xl p-5 shadow-card"
                >
                  <p className="text-sm text-ink-3">
                    {stat.label}
                  </p>

                  <p className="text-3xl font-bold mt-3">
                    {stat.value}
                  </p>

                  <p className="hint mt-2">
                    {stat.about}
                  </p>
                </article>

              ))}

            </section>

            <p className="hint mt-3">
              These are group roles. Each trip has its own roles, set under the trip's People tab.
            </p>

            <section className="mt-6 bg-white border border-line rounded-xl p-6">

              <div className="flex flex-wrap justify-between items-center gap-3 mb-5">

                <h3 className="text-xl font-normal">
                  Group Members
                </h3>

                {currentMembership?.role === 'organizer' && (
                  <button
                    type="button"
                    onClick={() => setAddingMember(true)}
                    disabled={addingMember || removingMemberId !== null || selectedMemberId !== null || deactivating}
                    className="bg-navy text-white rounded-md px-5 py-2 font-semibold disabled:opacity-50"
                  >
                    Add Member
                  </button>
                )}

                <button
                  type="button"
                  onClick={refresh}
                  disabled={
                    groupQuery.isFetching ||
                    membersQuery.isFetching
                  }
                  className="flex items-center gap-2 border border-line rounded-lg px-4 py-2 text-sm disabled:opacity-50"
                >
                  <RefreshCw size={16} />
                  Refresh
                </button>

              </div>

              {addingMember && currentMembership?.role === 'organizer' && (
                <AddMemberForm
                  key={group.id}
                  groupId={group.id}
                  onClose={() => setAddingMember(false)}
                />
              )}

              {selectedMember && currentMembership?.role === 'organizer' && (
                <ChangeMemberRoleForm
                  key={`${group.id}-${selectedMember.id}`}
                  groupId={group.id}
                  member={selectedMember}
                  onClose={() => setSelectedMemberId(null)}
                />
              )}

              {removingMember && currentMembership?.role === 'organizer' && (
                <RemoveMemberConfirmation
                  key={`${group.id}-${removingMember.id}`}
                  groupId={group.id}
                  groupName={group.name}
                  member={removingMember}
                  onClose={() => setRemovingMemberId(null)}
                />
              )}

              {members.length === 0 ? (

                <p className="text-ink-3 py-5">
                  No active members found.
                </p>

              ) : (

                <div className="grid gap-4 md:grid-cols-2">

                  {members.map((member) => (

                    <div
                      key={member.id}
                      className="flex flex-wrap content-start items-center gap-3 rounded-2xl border border-line bg-canvas p-4 transition-shadow hover:shadow-lift"
                    >

                      <Avatar name={`${member.first_name ?? ''} ${member.last_name ?? ''}`} size="lg" />

                      <div className="flex-1 min-w-[min(10rem,100%)]">

                        <p className="font-semibold break-words">
                          {member.display_name || member.user_id}
                        </p>

                        <p className="text-sm text-ink-3 mt-1">
                          {roleLabels[member.role]}
                        </p>

                      </div>

                      {member.user_id === user?.id && (
                        <span className="text-xs bg-stone rounded-full px-3 py-1">
                          You
                        </span>
                      )}

                      <span className="text-xs text-good bg-good-bg rounded-full px-3 py-1">
                        Active
                      </span>

                      {currentMembership?.role === 'organizer' &&
                        member.user_id !== user?.id && (
                          <button
                            type="button"
                            onClick={() => setSelectedMemberId(member.id)}
                            disabled={selectedMemberId !== null || removingMemberId !== null || addingMember || deactivating}
                            className="border border-navy rounded-lg px-3 py-2 text-sm font-medium disabled:opacity-50"
                          >
                            Change Role
                          </button>
                        )}

                      {currentMembership?.role === 'organizer' &&
                        member.user_id !== user?.id && (
                          <button
                            type="button"
                            onClick={() => setRemovingMemberId(member.id)}
                            disabled={
                              removingMemberId !== null ||
                              selectedMemberId !== null ||
                              addingMember ||
                              deactivating
                            }
                            className="border border-danger text-danger rounded-lg px-3 py-2 text-sm font-medium disabled:opacity-50"
                          >
                            Remove
                          </button>
                        )}

                    </div>

                  ))}

                </div>

              )}

            </section>

          </>

        ) : null}

        {groupId && <GroupHistory groupId={groupId} />}

      </main>

    </div>
  )
}
