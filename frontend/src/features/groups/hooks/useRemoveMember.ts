import {
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'

import { groupService } from '../services/group.service'
import { useAuthStore } from '../../auth/store/auth.store'

export function useRemoveMember(groupId: string) {
  const queryClient = useQueryClient()
  const userId = useAuthStore((state) => state.user?.id)

  return useMutation({
    mutationFn: ({ targetUserId, revokeTrips }: { targetUserId: string; revokeTrips: string[] }) =>
      groupService.removeMember(groupId, targetUserId, revokeTrips),

    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ['groups', 'members', userId, groupId],
        }),
        queryClient.invalidateQueries({
          queryKey: ['groups', 'details', userId, groupId],
        }),
        queryClient.invalidateQueries({
          queryKey: ['groups', 'my-groups', userId],
        }),
      ])
    },
  })
}
