import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { chatConfigApi, type ChatConfig } from '@/lib/api/chat-config'
import { useToast } from '@/lib/hooks/use-toast'
import { useTranslation } from '@/lib/hooks/use-translation'
import { getApiErrorMessage } from '@/lib/utils/error-handler'

const key = (notebookId: string) => ['notebooks', notebookId, 'chat-config'] as const

export function useChatConfig(notebookId: string, enabled = true) {
  return useQuery({
    queryKey: key(notebookId),
    queryFn: () => chatConfigApi.get(notebookId),
    enabled: !!notebookId && enabled,
  })
}

export function useUpdateChatConfig(notebookId: string) {
  const queryClient = useQueryClient()
  const { toast } = useToast()
  const { t } = useTranslation()
  return useMutation({
    mutationFn: (data: ChatConfig) => chatConfigApi.update(notebookId, data),
    onSuccess: (data) => {
      queryClient.setQueryData(key(notebookId), data)
      toast({ title: t('common.success'), description: t('chat.configSaved') })
    },
    onError: (error: unknown) => {
      toast({
        title: t('common.error'),
        description: getApiErrorMessage(error, (k) => t(k), 'chat.configSaveFailed'),
        variant: 'destructive',
      })
    },
  })
}
