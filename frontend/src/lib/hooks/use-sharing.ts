import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { sharingApi, type NotebookSharing } from '@/lib/api/sharing'
import { useToast } from '@/lib/hooks/use-toast'
import { useTranslation } from '@/lib/hooks/use-translation'
import { getApiErrorMessage } from '@/lib/utils/error-handler'

export const SHARING_KEYS = {
  me: ['sharing', 'me'] as const,
  notebooks: ['sharing', 'notebooks'] as const,
  notebook: (id: string) => ['sharing', 'notebook', id] as const,
  users: (query: string) => ['sharing', 'users', query] as const,
}

/** Signed-in user from the access service; fails (404) without the service. */
export function useAccessMe() {
  return useQuery({
    queryKey: SHARING_KEYS.me,
    queryFn: sharingApi.me,
    retry: false,
    staleTime: 5 * 60 * 1000,
  })
}

/** Whether this install has per-user spaces and sharing. */
export function useSharingAvailable(): boolean {
  return useAccessMe().isSuccess
}

/** Role, owner and sharing state of every notebook the user can see. */
export function useNotebookAccessMap() {
  const available = useSharingAvailable()
  return useQuery({
    queryKey: SHARING_KEYS.notebooks,
    queryFn: sharingApi.notebooks,
    enabled: available,
    staleTime: 30 * 1000,
  })
}

export function useNotebookAccess(notebookId: string) {
  const { data } = useNotebookAccessMap()
  return data?.[notebookId]
}

export function useNotebookSharing(notebookId: string, enabled: boolean) {
  return useQuery({
    queryKey: SHARING_KEYS.notebook(notebookId),
    queryFn: () => sharingApi.get(notebookId),
    enabled,
  })
}

export function useShareUserSearch(query: string, enabled: boolean) {
  return useQuery({
    queryKey: SHARING_KEYS.users(query),
    queryFn: () => sharingApi.searchUsers(query),
    enabled,
    staleTime: 30 * 1000,
  })
}

export function useUpdateNotebookSharing(notebookId: string) {
  const queryClient = useQueryClient()
  const { toast } = useToast()
  const { t } = useTranslation()

  return useMutation({
    mutationFn: (data: Pick<NotebookSharing, 'rezim' | 'role_vsichni' | 'sdileni'>) =>
      sharingApi.update(notebookId, data),
    onSuccess: (data) => {
      queryClient.setQueryData(SHARING_KEYS.notebook(notebookId), data)
      queryClient.invalidateQueries({ queryKey: SHARING_KEYS.notebooks })
      toast({ title: t('common.success'), description: t('sharing.saved') })
    },
    onError: (error: unknown) => {
      toast({
        title: t('sharing.saveFailed'),
        description: getApiErrorMessage(error, (key) => t(key), 'sharing.saveFailed'),
        variant: 'destructive',
      })
    },
  })
}
