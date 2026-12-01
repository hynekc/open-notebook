import apiClient from './client'
import type { NoteResponse } from '@/lib/types/api'
import type { StudioKind } from '@/lib/studio'

export interface StudioRequest {
  kind: StudioKind
  /** Omitted = all sources of the notebook */
  source_ids?: string[]
  focus?: string
  count?: number
  progress_id?: string
}

export const studioApi = {
  /** Generates a Studio output and saves it as a note (can take minutes) */
  generate: async (notebookId: string, data: StudioRequest) => {
    const response = await apiClient.post<NoteResponse>(
      `/notebooks/${encodeURIComponent(notebookId)}/studio`,
      data
    )
    return response.data
  },
}
