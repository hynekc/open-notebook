import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export type SourcesSort = 'updated' | 'title' | 'type'

interface NotebookColumnsState {
  /** Order of the sources list */
  sourcesSort: SourcesSort
  setSourcesSort: (sort: SourcesSort) => void
  sourcesCollapsed: boolean
  notesCollapsed: boolean
  toggleSources: () => void
  toggleNotes: () => void
  setSources: (collapsed: boolean) => void
  setNotes: (collapsed: boolean) => void
}

export const useNotebookColumnsStore = create<NotebookColumnsState>()(
  persist(
    (set) => ({
      sourcesSort: 'updated',
      setSourcesSort: (sourcesSort) => set({ sourcesSort }),
      sourcesCollapsed: false,
      notesCollapsed: false,
      toggleSources: () => set((state) => ({ sourcesCollapsed: !state.sourcesCollapsed })),
      toggleNotes: () => set((state) => ({ notesCollapsed: !state.notesCollapsed })),
      setSources: (collapsed) => set({ sourcesCollapsed: collapsed }),
      setNotes: (collapsed) => set({ notesCollapsed: collapsed }),
    }),
    {
      name: 'notebook-columns-storage',
    }
  )
)
