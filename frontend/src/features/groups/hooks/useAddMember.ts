import {
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'

import { groupService } from '../services/group.service'
import { useAuthStore } from '../../auth/store/auth.store'
import type { GroupMemberAddRequest } from '../types/group.types'

export function useAddMember(groupId: string) {
  const queryClient = useQueryClient()
  const userId = useAuthStore((state) => state.user?.id)

  return useMutation({
    mutationFn: (data: GroupMemberAddRequest) =>
      groupService.addMember(groupId, data),

    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ['groups', 'members', userId, groupId],
        }),
        queryClient.invalidateQueries({
          queryKey: ['groups', 'details', userId, groupId],
        }),
      ])
    },
  })
}
