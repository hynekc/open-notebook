import { create } from 'zustand'

interface StudioViewState {
  /** The Studio output open in the Studio column, per notebook */
  viewed: { notebookId: string; noteId: string } | null
  open: (notebookId: string, noteId: string) => void
  close: () => void
}

// Not persisted: an output opens only on request
export const useStudioViewStore = create<StudioViewState>()((set) => ({
  viewed: null,
  open: (notebookId, noteId) => set({ viewed: { notebookId, noteId } }),
  close: () => set({ viewed: null }),
}))
