import apiClient from './client'
import {
  NoteResponse,
  CreateNoteRequest,
  GenerateNoteRequest,
  NoteGenerationProgress,
  UpdateNoteRequest,
} from '@/lib/types/api'

export const notesApi = {
  list: async (params?: { notebook_id?: string }) => {
    const response = await apiClient.get<NoteResponse[]>('/notes', { params })
    return response.data
  },

  get: async (id: string) => {
    const response = await apiClient.get<NoteResponse>(`/notes/${id}`)
    return response.data
  },

  create: async (data: CreateNoteRequest) => {
    const response = await apiClient.post<NoteResponse>('/notes', data)
    return response.data
  },

  /** AI note from notebook sources; waits for the model (can take minutes) */
  generate: async (data: GenerateNoteRequest) => {
    const response = await apiClient.post<NoteResponse>('/notes/generate', data)
    return response.data
  },

  /** Stage of a running generation started with this progress_id */
  generationProgress: async (progressId: string) => {
    const response = await apiClient.get<NoteGenerationProgress>(
      `/notes/generate/progress/${encodeURIComponent(progressId)}`
    )
    return response.data
  },

  update: async (id: string, data: UpdateNoteRequest) => {
    const response = await apiClient.put<NoteResponse>(`/notes/${id}`, data)
    return response.data
  },

  delete: async (id: string) => {
    await apiClient.delete(`/notes/${id}`)
  }
}