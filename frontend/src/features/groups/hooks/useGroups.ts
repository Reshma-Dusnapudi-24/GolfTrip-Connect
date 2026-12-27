import { useQuery } from '@tanstack/react-query'
import { groupService } from '../services/group.service'
import { useAuthStore } from '../../auth/store/auth.store'

export function useMyGroups() {
  const userId = useAuthStore((state) => state.user?.id)

  return useQuery({
    queryKey: ['groups', 'my-groups', userId],
    queryFn: groupService.listMyGroups,
    enabled: Boolean(userId),
    retry: false,
    staleTime: 30000,
  })
}
