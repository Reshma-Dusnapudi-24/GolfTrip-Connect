import {
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'

import { groupService } from '../services/group.service'
import { useAuthStore } from '../../auth/store/auth.store'

export function useDeactivateGroup(groupId: string) {
  const queryClient = useQueryClient()
  const userId = useAuthStore((state) => state.user?.id)

  return useMutation({
    mutationFn: () =>
      groupService.deactivateGroup(groupId),

    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ['groups', 'my-groups', userId],
      })
    },
  })
}
