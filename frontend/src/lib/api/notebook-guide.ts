import apiClient from './client'
import type { NotebookGuide, NotebookGuideResponse } from '@/lib/types/api'

export const notebookGuideApi = {
  /** Stored guide; null when none has been generated yet */
  get: async (notebookId: string): Promise<NotebookGuide | null> => {
    try {
      const response = await apiClient.get<NotebookGuide>(
        `/notebooks/${encodeURIComponent(notebookId)}/guide`
      )
      return response.data
    } catch (error: unknown) {
      const status = (error as { response?: { status?: number } })?.response?.status
      if (status === 404) return null
      throw error
    }
  },

  /** Reads the sources and writes the summary, a title and questions (can take minutes) */
  generate: async (notebookId: string, data: { apply_title?: boolean; progress_id?: string }) => {
    const response = await apiClient.post<NotebookGuideResponse>(
      `/notebooks/${encodeURIComponent(notebookId)}/guide`,
      data
    )
    return response.data
  },
}
