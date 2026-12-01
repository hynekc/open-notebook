import { create } from 'zustand'
import type { StudioKind } from '@/lib/studio'

/** A Studio output being generated; the server reports its stage by id. */
export interface StudioJob {
  /** progress_id of the request */
  id: string
  notebookId: string
  kind: StudioKind
  startedAt: number
}

interface StudioJobsState {
  jobs: StudioJob[]
  add: (job: StudioJob) => void
  remove: (id: string) => void
}

// In memory only: a job lives as long as its request in this browser tab
export const useStudioJobsStore = create<StudioJobsState>()((set) => ({
  jobs: [],
  add: (job) => set((state) => ({ jobs: [...state.jobs, job] })),
  remove: (id) => set((state) => ({ jobs: state.jobs.filter((job) => job.id !== id) })),
}))
