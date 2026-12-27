import { Link } from 'react-router-dom'
import { Users, ArrowRight } from 'lucide-react'
import type {
  GroupListItem,
  GroupRole,
} from '../types/group.types'
import { Photo } from '../../../ui/Photo'
import { coverFor } from '../../../ui/photos'
import { useApi } from '../../../lib/api'
import { AvatarStack } from '../../../ui/kit'

interface GroupCardProps {
  group: GroupListItem
}

const roleLabels: Record<GroupRole, string> = {
  organizer: 'Organizer',
  co_organizer: 'Co-organizer',
  player: 'Player',
}

const roleStyles: Record<GroupRole, string> = {
  organizer: 'bg-good-bg text-good',
  co_organizer: 'bg-stone text-gold-deep',
  player: 'bg-stone text-ink-2',
}

export default function GroupCard({
  group,
}: GroupCardProps) {
  const members = useApi<{ items: { display_name?: string; first_name?: string; last_name?: string; is_active?: boolean }[] }>(`/api/groups/${group.id}/members`, 'groups')
  const names = (members.data?.items ?? []).filter((m) => m.is_active !== false).map((m) => m.display_name || `${m.first_name} ${m.last_name}`)
  return (
    <article className="group lift bg-white border border-line rounded-xl p-6 flex flex-col overflow-hidden shadow-card">

      <div className="relative -mx-6 -mt-6 mb-6 h-32 overflow-hidden bg-navy-2">
        <Photo scene={coverFor(group.id)} sizes="(min-width: 768px) 420px, 100vw" className="transition-transform duration-700 group-hover:scale-110" />
      </div>

      <div className="flex items-start gap-4">

        <div className="w-12 h-12 shrink-0 rounded-md bg-stone text-gold-deep flex items-center justify-center">
          <Users size={24} />
        </div>

        <div className="min-w-0 flex-1">
          <h3 className="text-lg font-normal break-words">
            {group.name}
          </h3>

          <span
            className={`inline-flex mt-2 rounded-full px-3 py-1 text-xs font-medium ${roleStyles[group.role]}`}
          >
            {roleLabels[group.role]}
          </span>
        </div>

      </div>

      <p className="text-sm text-ink-3 mt-5 break-words whitespace-pre-wrap flex-1">
        {group.description || 'No description provided.'}
      </p>

      {names.length > 0 && <div className="mt-5 flex items-center gap-3"><AvatarStack names={names} max={7} /><span className="hint">{names.length === 1 ? '1 member' : `${names.length} members`}</span></div>}

      <div className="mt-6 pt-4 border-t border-line flex items-center justify-between gap-3">

        <span className="text-sm text-good">
          {group.is_active ? 'Active group' : 'Inactive group'}
        </span>

        <Link
          to={`/groups/${group.id}`}
          className="flex items-center gap-2 text-sm font-semibold"
        >
          View Group
          <ArrowRight size={16} />
        </Link>

      </div>

    </article>
  )
}
