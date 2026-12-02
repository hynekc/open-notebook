import apiClient from './client'
import type { NoteResponse } from '@/lib/types/api'
import type {
  DeckFormat,
  DeckLength,
  InfographicDetail,
  InfographicOrientation,
  InfographicStyle,
  StudioDifficulty,
  StudioKind,
} from '@/lib/studio'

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
  deck_format?: DeckFormat
  length?: DeckLength
  /** Reviewed outline the presentation follows */
  outline?: OutlineSlide[]
  orientation?: InfographicOrientation
  visual_style?: InfographicStyle
  detail?: InfographicDetail
  progress_id?: string
}

export interface OutlineSlide {
  title: string
  points: string[]
}

export interface PresentationOutline {
  title: string
  slides: OutlineSlide[]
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

  /** Outline of a presentation to review before the slides are made (about a minute) */
  outline: async (
    notebookId: string,
    data: {
      source_ids?: string[]
      language?: string
      deck_format?: DeckFormat
      length?: DeckLength
      focus?: string
      description?: string
    }
  ) => {
    const response = await apiClient.post<PresentationOutline>(
      `/notebooks/${encodeURIComponent(notebookId)}/studio/outline`,
      data
    )
    return response.data
  },

  /** A note as a Word document, Markdown file or (presentations) PowerPoint */
  exportNote: async (noteId: string, format: 'docx' | 'md' | 'pptx') => {
    const response = await apiClient.get<Blob>(`/notes/${encodeURIComponent(noteId)}/export`, {
      params: { format },
      responseType: 'blob',
    })
    return response.data
  },
}
