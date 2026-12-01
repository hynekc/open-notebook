import apiClient from './client'
import type { NoteResponse } from '@/lib/types/api'
import type { StudioDifficulty, StudioKind } from '@/lib/studio'

/** Report templates; "custom" and "suggested" carry their own instructions */
export type ReportTemplate =
  | 'summary_brief'
  | 'summary_detailed'
  | 'briefing'
  | 'study_guide'
  | 'blog'
  | 'custom'
  | 'suggested'

export interface StudioRequest {
  kind: StudioKind
  /** Omitted = all sources of the notebook */
  source_ids?: string[]
  focus?: string
  count?: number
  difficulty?: StudioDifficulty
  template?: ReportTemplate
  template_title?: string
  instructions?: string
  /** Output language (app language code); omitted = language of the sources */
  language?: string
  progress_id?: string
}

export interface ReportSuggestion {
  title: string
  description: string
  instructions: string
}

export interface StudioEstimate {
  source_count: number
  source_chars: number
  input_chars: number
  seconds: number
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

  /** Report formats suited to the sources (the model reads them: can take a minute) */
  reportSuggestions: async (notebookId: string, data: { source_ids?: string[]; language?: string }) => {
    const response = await apiClient.post<{ suggestions: ReportSuggestion[] }>(
      `/notebooks/${encodeURIComponent(notebookId)}/studio/report-suggestions`,
      data
    )
    return response.data.suggestions
  },

  estimate: async (notebookId: string, data: { source_ids?: string[] }) => {
    const response = await apiClient.post<StudioEstimate>(
      `/notebooks/${encodeURIComponent(notebookId)}/studio/estimate`,
      data
    )
    return response.data
  },

  /** A note as a Word document or Markdown file */
  exportNote: async (noteId: string, format: 'docx' | 'md') => {
    const response = await apiClient.get<Blob>(`/notes/${encodeURIComponent(noteId)}/export`, {
      params: { format },
      responseType: 'blob',
    })
    return response.data
  },
}
