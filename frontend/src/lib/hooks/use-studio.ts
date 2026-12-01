import { useMutation, useQueryClient } from '@tanstack/react-query'
import { studioApi, type StudioRequest } from '@/lib/api/studio'
import { QUERY_KEYS } from '@/lib/api/query-client'
import { useToast } from '@/lib/hooks/use-toast'
import { useTranslation } from '@/lib/hooks/use-translation'
import { getApiErrorMessage } from '@/lib/utils/error-handler'

export function useGenerateStudio(notebookId: string) {
  const queryClient = useQueryClient()
  const { toast } = useToast()
  const { t } = useTranslation()

  return useMutation({
    mutationFn: (data: StudioRequest) => studioApi.generate(notebookId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: QUERY_KEYS.notes(notebookId) })
      toast({ title: t('common.success'), description: t('studio.generated') })
    },
    onError: (error: unknown) => {
      toast({
        title: t('studio.failed'),
        description: getApiErrorMessage(error, (key) => t(key), 'studio.failed'),
        variant: 'destructive',
      })
    },
  })
}
