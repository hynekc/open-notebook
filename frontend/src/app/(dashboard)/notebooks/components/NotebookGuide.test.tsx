import { fireEvent, render, screen } from '@testing-library/react'
import { act } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { NotebookGuide } from './NotebookGuide'
import type { NotebookGuide as Guide, SourceListResponse } from '@/lib/types/api'

const state = vi.hoisted(() => ({
  guide: null as Guide | null,
  notebookName: 'notebooks.untitledNotebook',
  role: undefined as string | undefined,
  pending: false,
}))
const mutate = vi.fn()
const updateMutate = vi.fn()

vi.mock('@/lib/hooks/use-translation', () => ({
  useTranslation: () => ({ t: (key: string) => key, language: 'cs-CZ' }),
}))
vi.mock('@/lib/hooks/use-notebooks', () => ({
  useNotebook: () => ({ data: { id: 'notebook:1', name: state.notebookName } }),
  useUpdateNotebook: () => ({ mutate: updateMutate, isPending: false }),
}))
vi.mock('@/lib/hooks/use-notebook-guide', () => ({
  useNotebookGuide: () => ({ data: state.guide, isLoading: false, isError: false }),
  useGenerateNotebookGuide: () => ({ mutate, isPending: state.pending }),
}))
vi.mock('@/lib/hooks/use-notes', () => ({
  useNoteGenerationProgress: () => ({ data: undefined, isError: false }),
}))
vi.mock('@/lib/hooks/use-sharing', () => ({
  useNotebookAccess: () => (state.role ? { role: state.role } : undefined),
}))
vi.mock('@/components/ui/markdown-renderer', () => ({
  MarkdownRenderer: ({ children }: { children: string }) => <div>{children}</div>,
}))

const SOURCES = [{ id: 'source:a', title: 'Rybníky', status: 'completed' }] as SourceListResponse[]
const GUIDE: Guide = {
  notebook_id: 'notebook:1',
  summary: 'Zdroje popisují **Rožmberk**.',
  suggested_title: 'Rybníky jihu',
  questions: ['Jak velký je Rožmberk?'],
  source_count: 1,
  generated_at: '2026-12-01T20:00:00Z',
}

describe('NotebookGuide', () => {
  beforeEach(() => {
    mutate.mockReset()
    updateMutate.mockReset()
    state.guide = null
    state.notebookName = 'notebooks.untitledNotebook'
    state.role = undefined
    state.pending = false
  })

  it('summarizes an untitled notebook on its own and takes the suggested name', async () => {
    render(<NotebookGuide notebookId="notebook:1" sources={SOURCES} onAsk={vi.fn()} />)
    await act(() => new Promise((resolve) => setTimeout(resolve, 0)))
    expect(mutate).toHaveBeenCalledTimes(1)
    expect(mutate.mock.calls[0][0]).toMatchObject({ apply_title: true, progress_id: expect.any(String) })
  })

  it('keeps a name the user chose', async () => {
    state.notebookName = 'Moje rybníky'
    render(<NotebookGuide notebookId="notebook:1" sources={SOURCES} onAsk={vi.fn()} />)
    await act(() => new Promise((resolve) => setTimeout(resolve, 0)))
    expect(mutate.mock.calls[0][0]).toMatchObject({ apply_title: false })
  })

  it('does not generate without sources or for a reader', async () => {
    const { unmount } = render(<NotebookGuide notebookId="notebook:1" sources={[]} onAsk={vi.fn()} />)
    expect(screen.getByText('notebooks.guideNoSources')).toBeInTheDocument()
    unmount()
    state.role = 'ctenar'
    render(<NotebookGuide notebookId="notebook:1" sources={SOURCES} onAsk={vi.fn()} />)
    await act(() => new Promise((resolve) => setTimeout(resolve, 0)))
    expect(mutate).not.toHaveBeenCalled()
    expect(screen.queryByText('notebooks.guideGenerate')).not.toBeInTheDocument()
  })

  it('shows the summary, asks a question and offers the suggested name', () => {
    state.guide = GUIDE
    state.notebookName = 'Moje rybníky'
    const onAsk = vi.fn()
    render(<NotebookGuide notebookId="notebook:1" sources={SOURCES} onAsk={onAsk} />)
    expect(mutate).not.toHaveBeenCalled()
    expect(screen.getByText('Zdroje popisují **Rožmberk**.')).toBeInTheDocument()
    fireEvent.click(screen.getByText('Jak velký je Rožmberk?'))
    expect(onAsk).toHaveBeenCalledWith('Jak velký je Rožmberk?')
    fireEvent.click(screen.getByRole('button', { name: 'notebooks.guideUseTitle' }))
    expect(updateMutate).toHaveBeenCalledWith({ id: 'notebook:1', data: { name: 'Rybníky jihu' } })
    expect(screen.queryByText('notebooks.guideStale')).not.toBeInTheDocument()
  })

  it('tells the editor when the sources changed and lets a reader only read', () => {
    state.guide = GUIDE
    const two = [...SOURCES, { id: 'source:b', title: 'Třeboň', status: 'completed' }] as SourceListResponse[]
    const { unmount } = render(<NotebookGuide notebookId="notebook:1" sources={two} onAsk={vi.fn()} />)
    expect(screen.getByText('notebooks.guideStale')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /notebooks.guideRefresh/ }))
    expect(mutate.mock.calls[0][0]).toMatchObject({ apply_title: false })
    unmount()
    state.role = 'ctenar'
    render(<NotebookGuide notebookId="notebook:1" sources={two} onAsk={vi.fn()} />)
    expect(screen.queryByRole('button', { name: /notebooks.guideRefresh/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'notebooks.guideUseTitle' })).not.toBeInTheDocument()
  })
})
