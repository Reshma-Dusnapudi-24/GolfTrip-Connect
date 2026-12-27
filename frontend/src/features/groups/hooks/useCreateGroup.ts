import {
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'

import { groupService } from '../services/group.service'
import { useAuthStore } from '../../auth/store/auth.store'

export function useCreateGroup() {
  const queryClient = useQueryClient()
  const userId = useAuthStore((state) => state.user?.id)

  return useMutation({
    mutationFn: groupService.createGroup,

    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ['groups', 'my-groups', userId],
      })
    },
  })
}
