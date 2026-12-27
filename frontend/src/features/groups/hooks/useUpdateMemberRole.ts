import {
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'

import { groupService } from '../services/group.service'
import { useAuthStore } from '../../auth/store/auth.store'
import type { GroupRole } from '../types/group.types'

interface UpdateRoleInput {
  userId: string
  role: GroupRole
}

export function useUpdateMemberRole(groupId: string) {
  const queryClient = useQueryClient()
  const userId = useAuthStore((state) => state.user?.id)

  return useMutation({
    mutationFn: (data: UpdateRoleInput) =>
      groupService.updateMemberRole(
        groupId,
        data.userId,
        { role: data.role },
      ),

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
