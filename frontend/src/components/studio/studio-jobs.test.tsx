import { act, fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'
import { StudioGenerateDialog } from './StudioGenerateDialog'
import { StudioColumn } from './StudioColumn'
import { useStudioJobsStore } from '@/lib/stores/studio-jobs-store'

const api = vi.hoisted(() => ({ resolve: (() => {}) as (value: unknown) => void, generate: vi.fn() }))

vi.mock('@/lib/hooks/use-translation', () => ({
  useTranslation: () => ({ t: (key: string) => key, language: 'cs-CZ' }),
}))
vi.mock('@/lib/hooks/use-sharing', () => ({ useNotebookAccess: () => undefined }))
vi.mock('@/lib/hooks/use-notes', () => ({
  useDeleteNote: () => ({ mutateAsync: vi.fn(), isPending: false }),
  useNoteGenerationProgress: () => ({ data: { stage: 'writing', stage_elapsed_seconds: 3 } }),
  useNote: () => ({ data: undefined, isLoading: false }),
}))
vi.mock('@/lib/api/studio', () => ({ studioApi: { generate: api.generate } }))

describe('Studio in the background', () => {
  it('closes the dialog at once, shows the job and drops it when done', async () => {
    api.generate.mockImplementation(() => new Promise((resolve) => (api.resolve = resolve)))
    const client = new QueryClient()
    const invalidate = vi.spyOn(client, 'invalidateQueries')
    const onClose = vi.fn()
    render(
      <QueryClientProvider client={client}>
        <StudioGenerateDialog tile="mindmap" onClose={onClose} notebookId="notebook:1" sourceCount={3} />
        <StudioColumn notebookId="notebook:1" sourceSelections={{}} isLoading={false} outputs={[]} />
      </QueryClientProvider>
    )
    fireEvent.click(screen.getByRole('button', { name: /notebooks.generateButton/ }))
    expect(onClose).toHaveBeenCalled()
    expect(api.generate.mock.calls[0][1]).toMatchObject({ kind: 'mindmap' })
    expect(api.generate.mock.calls[0][1].progress_id).toBe(useStudioJobsStore.getState().jobs[0].id)
    expect(screen.getByText('studio.generating: studio.kindMindmap')).toBeInTheDocument()
    expect(screen.getByText(/notebooks.generateProgressStage.writing/)).toBeInTheDocument()

    await act(async () => api.resolve({ id: 'note:9' }))
    expect(useStudioJobsStore.getState().jobs).toHaveLength(0)
    expect(screen.queryByText('studio.generating: studio.kindMindmap')).not.toBeInTheDocument()
    expect(invalidate).toHaveBeenCalled()
  })
})
