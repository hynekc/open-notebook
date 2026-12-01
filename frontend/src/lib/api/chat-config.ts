import apiClient from './client'

/** How the notebook's chat answers (like NotebookLM "Configure chat") */
export interface ChatConfig {
  role: 'default' | 'guide' | 'custom'
  custom_role?: string | null
  length: 'default' | 'longer' | 'shorter'
}

export const chatConfigApi = {
  get: async (notebookId: string) => {
    const response = await apiClient.get<ChatConfig>(`/notebooks/${encodeURIComponent(notebookId)}/chat-config`)
    return response.data
  },
  update: async (notebookId: string, data: ChatConfig) => {
    const response = await apiClient.put<ChatConfig>(`/notebooks/${encodeURIComponent(notebookId)}/chat-config`, data)
    return response.data
  },
}
