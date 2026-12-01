import { useCallback } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { studioApi, type StudioRequest } from '@/lib/api/studio'
import { QUERY_KEYS } from '@/lib/api/query-client'
import { useToast } from '@/lib/hooks/use-toast'
import { useTranslation } from '@/lib/hooks/use-translation'
import { useStudioJobsStore } from '@/lib/stores/studio-jobs-store'
import { getApiErrorMessage } from '@/lib/utils/error-handler'

function newProgressId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return `p-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
}

/**
 * Starts a Studio output in the background (like NotebookLM): the dialog can
 * close at once, the Studio column shows the job with its stage, and the
 * output appears in the list when the request finishes. The request is not
 * tied to a component, so it keeps running when the dialog unmounts.
 */
export function useStartStudioJob(notebookId: string) {
  const queryClient = useQueryClient()
  const { toast } = useToast()
  const { t } = useTranslation()

  return useCallback(
    (data: Omit<StudioRequest, 'progress_id'>) => {
      const id = newProgressId()
      const { add, remove } = useStudioJobsStore.getState()
      add({ id, notebookId, kind: data.kind, startedAt: Date.now() })
      void studioApi
        .generate(notebookId, { ...data, progress_id: id })
        .then(() => {
          void queryClient.invalidateQueries({ queryKey: QUERY_KEYS.notes(notebookId) })
          toast({ title: t('common.success'), description: t('studio.generated') })
        })
        .catch((error: unknown) => {
          toast({
            title: t('studio.failed'),
            description: getApiErrorMessage(error, (key) => t(key), 'studio.failed'),
            variant: 'destructive',
          })
        })
        .finally(() => remove(id))
      return id
    },
    [notebookId, queryClient, toast, t]
  )
}
