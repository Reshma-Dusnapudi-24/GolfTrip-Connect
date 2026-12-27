import {
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'

import { groupService } from '../services/group.service'
import { useAuthStore } from '../../auth/store/auth.store'
import type { GroupUpdateRequest } from '../types/group.types'

export function useUpdateGroup(groupId: string) {
  const queryClient = useQueryClient()
  const userId = useAuthStore((state) => state.user?.id)

  return useMutation({
    mutationFn: (data: GroupUpdateRequest) =>
      groupService.updateGroup(groupId, data),

    onSuccess: async () => {
      await Promise.all([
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
