import apiClient from './client'

/**
 * Sharing API of the access service (deploy/spark/pristup) in front of the
 * Open Notebook API. In a single-user install the service is not there and
 * these endpoints answer 404; the sharing UI then stays hidden.
 */

export type NotebookRole = 'vlastnik' | 'editor' | 'ctenar'
export type ShareRole = 'editor' | 'ctenar'
export type ShareMode = 'nikdo' | 'vybrani' | 'vsichni'

export interface AccessMe {
  email: string
  spravce: boolean
}

export interface NotebookAccess {
  role: NotebookRole
  vlastnik: string
  /** Who the notebook is shared with – only for the owner */
  rezim: ShareMode | null
  /** Number of people it is shared with – only for the owner */
  sdileno: number
}

export interface ShareEntry {
  komu: string
  role: ShareRole
}

export interface NotebookSharing {
  vlastnik: string
  rezim: ShareMode
  role_vsichni: ShareRole
  sdileni: ShareEntry[]
}

export const sharingApi = {
  me: async (): Promise<AccessMe> => {
    const response = await apiClient.get<AccessMe>('/pristup/ja')
    return response.data
  },

  notebooks: async (): Promise<Record<string, NotebookAccess>> => {
    const response = await apiClient.get<Record<string, NotebookAccess>>('/pristup/sesity')
    return response.data
  },

  get: async (notebookId: string): Promise<NotebookSharing> => {
    const response = await apiClient.get<NotebookSharing>(
      `/pristup/sesity/${encodeURIComponent(notebookId)}/sdileni`
    )
    return response.data
  },

  update: async (
    notebookId: string,
    data: Pick<NotebookSharing, 'rezim' | 'role_vsichni' | 'sdileni'>
  ): Promise<NotebookSharing> => {
    const response = await apiClient.put<NotebookSharing>(
      `/pristup/sesity/${encodeURIComponent(notebookId)}/sdileni`,
      data
    )
    return response.data
  },

  searchUsers: async (query: string): Promise<string[]> => {
    const response = await apiClient.get<string[]>('/pristup/uzivatele', {
      params: { hledat: query },
    })
    return response.data
  },
}
