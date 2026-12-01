import { act, fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'
import { StudioGenerateDialog } from './StudioGenerateDialog'
import { StudioColumn } from './StudioColumn'
import { useStudioJobsStore } from '@/lib/stores/studio-jobs-store'
import type { SourceListResponse } from '@/lib/types/api'

const api = vi.hoisted(() => ({
  resolve: (() => {}) as (value: unknown) => void,
  generate: vi.fn(),
  estimate: vi.fn(),
  reportSuggestions: vi.fn(),
}))

vi.mock('@/lib/hooks/use-translation', () => ({
  useTranslation: () => ({ t: (key: string) => key, language: 'cs-CZ' }),
}))
vi.mock('@/lib/hooks/use-sharing', () => ({ useNotebookAccess: () => undefined }))
vi.mock('@/lib/hooks/use-notes', () => ({
  useDeleteNote: () => ({ mutateAsync: vi.fn(), isPending: false }),
  useNoteGenerationProgress: () => ({ data: { stage: 'writing', stage_elapsed_seconds: 3 } }),
  useNote: () => ({ data: undefined, isLoading: false }),
}))
vi.mock('@/lib/api/studio', () => ({
  studioApi: { generate: api.generate, estimate: api.estimate, reportSuggestions: api.reportSuggestions },
}))

describe('Studio in the background', () => {
  it('closes the dialog at once, shows the job and drops it when done', async () => {
    api.generate.mockImplementation(() => new Promise((resolve) => (api.resolve = resolve)))
    const client = new QueryClient()
    const invalidate = vi.spyOn(client, 'invalidateQueries')
    const onClose = vi.fn()
    render(
      <QueryClientProvider client={client}>
        <StudioGenerateDialog
          tile="mindmap"
          onClose={onClose}
          notebookId="notebook:1"
          sources={[{ id: 'source:a', title: 'A' } as SourceListResponse]}
          defaultSourceIds={['source:a']}
        />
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

describe('Studio dialog options', () => {
  const sources = [
    { id: 'source:a', title: 'Rybníky' },
    { id: 'source:b', title: 'Lesy' },
  ] as SourceListResponse[]

  const open = (tile: 'quiz' | 'report') => {
    api.generate.mockResolvedValue({ id: 'note:1' })
    api.estimate.mockResolvedValue({ source_count: 2, source_chars: 9000, input_chars: 9000, seconds: 120 })
    api.reportSuggestions.mockResolvedValue([
      { title: 'Bezpečnostní analýza', description: 'Rizika', instructions: 'Popiš rizika.' },
    ])
    return render(
      <QueryClientProvider client={new QueryClient()}>
        <StudioGenerateDialog
          tile={tile}
          onClose={() => {}}
          notebookId="notebook:1"
          sources={sources}
          defaultSourceIds={['source:a', 'source:b']}
        />
      </QueryClientProvider>
    )
  }

  it('sends the quiz size, difficulty and chosen sources', async () => {
    api.generate.mockClear()
    open('quiz')
    expect(await screen.findByText(/studio.estimate/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /studio.countMore/ }))
    fireEvent.click(screen.getByRole('button', { name: 'studio.difficultyHard' }))
    fireEvent.click(screen.getByRole('button', { name: /studio.sourcesSelected/ }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Rybníky' }))
    fireEvent.click(screen.getByRole('button', { name: /notebooks.generateButton/ }))
    expect(api.generate.mock.calls[0][1]).toMatchObject({
      kind: 'quiz',
      count: 15,
      difficulty: 'hard',
      source_ids: ['source:b'],
    })
  })

  it('needs instructions for a custom report and uses a suggested template', async () => {
    api.generate.mockClear()
    open('report')
    fireEvent.click(screen.getByRole('button', { name: /studio.templateCustom/ }))
    const generate = screen.getByRole('button', { name: /notebooks.generateButton/ })
    expect(generate).toBeDisabled()
    fireEvent.change(screen.getByLabelText('studio.instructionsLabel'), { target: { value: 'Srovnej řešení.' } })
    expect(generate).toBeEnabled()
    fireEvent.click(await screen.findByRole('button', { name: /Bezpečnostní analýza/ }))
    fireEvent.click(generate)
    expect(api.generate.mock.calls[0][1]).toMatchObject({
      kind: 'report',
      template: 'suggested',
      template_title: 'Bezpečnostní analýza',
      instructions: 'Popiš rizika.',
    })
    // all sources chosen: the server takes every source
    expect(api.generate.mock.calls[0][1].source_ids).toBeUndefined()
  })
})
