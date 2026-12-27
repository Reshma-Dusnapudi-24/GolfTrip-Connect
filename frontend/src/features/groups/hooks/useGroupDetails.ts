import { useQuery } from '@tanstack/react-query'
import { groupService } from '../services/group.service'
import { useAuthStore } from '../../auth/store/auth.store'

export function useGroupDetails(groupId: string) {
  const userId = useAuthStore((state) => state.user?.id)

  return useQuery({
    queryKey: ['groups', 'details', userId, groupId],
    queryFn: () => groupService.getGroup(groupId),
    enabled: Boolean(userId && groupId),
    retry: false,
  })
}

export function useGroupMembers(groupId: string) {
  const userId = useAuthStore((state) => state.user?.id)

  return useQuery({
    queryKey: ['groups', 'members', userId, groupId],
    queryFn: () => groupService.listMembers(groupId),
    enabled: Boolean(userId && groupId),
    retry: false,
  })
}
