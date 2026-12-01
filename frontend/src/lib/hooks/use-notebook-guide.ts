import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { notebookGuideApi } from '@/lib/api/notebook-guide'
import { QUERY_KEYS } from '@/lib/api/query-client'
import { useToast } from '@/lib/hooks/use-toast'
import { useTranslation } from '@/lib/hooks/use-translation'
import { getApiErrorMessage } from '@/lib/utils/error-handler'

export const notebookGuideKey = (notebookId: string) => ['notebooks', notebookId, 'guide'] as const

export function useNotebookGuide(notebookId: string) {
  return useQuery({
    queryKey: notebookGuideKey(notebookId),
    queryFn: () => notebookGuideApi.get(notebookId),
    enabled: !!notebookId,
    retry: false,
  })
}

export function useGenerateNotebookGuide(notebookId: string) {
  const queryClient = useQueryClient()
  const { toast } = useToast()
  const { t } = useTranslation()

  return useMutation({
    mutationFn: (data: { apply_title?: boolean; progress_id?: string }) =>
      notebookGuideApi.generate(notebookId, data),
    onSuccess: (guide) => {
      queryClient.setQueryData(notebookGuideKey(notebookId), guide)
      queryClient.invalidateQueries({ queryKey: QUERY_KEYS.notebook(notebookId) })
      queryClient.invalidateQueries({ queryKey: QUERY_KEYS.notebooks })
    },
    onError: (error: unknown) => {
      toast({
        title: t('notebooks.guideFailed'),
        description: getApiErrorMessage(error, (key) => t(key), 'notebooks.guideFailed'),
        variant: 'destructive',
      })
    },
  })
}
