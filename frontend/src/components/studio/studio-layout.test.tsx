import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactElement } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useStudioViewStore } from '@/lib/stores/studio-view-store'
import { studioKind, studioSourceCount } from '@/lib/studio'
import { StudioColumn } from './StudioColumn'
import { NotesSection } from '@/components/notebooks/NotesSection'
import type { NoteResponse } from '@/lib/types/api'

vi.mock('@/lib/hooks/use-translation', () => ({
  useTranslation: () => ({ t: (key: string) => key, language: 'cs-CZ' }),
}))
vi.mock('@/lib/hooks/use-sharing', () => ({ useNotebookAccess: () => undefined }))
const full = vi.hoisted(() => ({ content: '' as string }))
vi.mock('@/lib/hooks/use-notes', () => ({
  useDeleteNote: () => ({ mutateAsync: vi.fn(), isPending: false }),
  useUpdateNote: () => ({ mutateAsync: vi.fn(), isPending: false }),
  // Seznam poznámek obsah vynechává; otevřený výstup si ho načte celý
  useNote: (id?: string) => ({ data: id ? { ...listed(id), content: full.content } : undefined, isLoading: false }),
}))
const listed = (id: string) =>
  ({ id, title: 'AI kvíz', content: null, note_type: 'ai', created: '2026-12-01', updated: '2026-12-01' }) as NoteResponse
const withQuery = (ui: ReactElement) => <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>
vi.mock('./StudioGenerateDialog', () => ({ StudioGenerateDialog: () => null }))
vi.mock('./StudioViewerDialog', () => ({
  StudioViewerDialog: ({ note, open }: { note?: NoteResponse; open: boolean }) =>
    open ? <div data-testid="viewer">{note?.title}</div> : null,
}))
vi.mock('@/app/(dashboard)/notebooks/components/NoteEditorDialog', () => ({
  NoteEditorDialog: ({ note, open }: { note?: NoteResponse; open: boolean }) =>
    open ? <div data-testid="editor">{note?.title}</div> : null,
}))

const note = (id: string, title: string, content: string, note_type = 'ai') =>
  ({ id, title, content, note_type, created: '2026-12-01T10:00:00Z', updated: '2026-12-01T10:00:00Z' }) as NoteResponse

describe('studio marker', () => {
  it('reads the source count, older outputs have none', () => {
    const content = '<!-- open-notebook-studio:flashcards sources=9 -->\n\n- a'
    expect(studioKind(content)).toBe('flashcards')
    expect(studioSourceCount(content)).toBe(9)
    expect(studioSourceCount('<!-- open-notebook-studio:mindmap -->')).toBeNull()
  })
})

describe('StudioColumn', () => {
  beforeEach(() => useStudioViewStore.getState().close())

  it('lists the outputs and opens one in the column', () => {
    full.content = [
      '<!-- open-notebook-studio:quiz sources=2 -->',
      '',
      '**1. Největší rybník?**',
      '',
      '```json open-notebook-studio',
      JSON.stringify({
        title: 'AI kvíz',
        questions: [{ question: 'Největší rybník?', options: ['Svět', 'Rožmberk'], answer: 1, hint: 'Jih', explanation: 'Má 489 ha.' }],
        meta: { template: null, focus: 'rybníky', language: 'cs-CZ', count: 5, difficulty: 'hard', sources: [{ id: 'source:a', title: 'Rybníky' }] },
      }),
      '```',
      '',
    ].join('\n')
    render(
      withQuery(
        <StudioColumn
          notebookId="notebook:1"
          sources={[]}
          sourceSelections={{}}
          isLoading={false}
          outputs={[{ ...listed('note:1'), studio_kind: 'quiz', studio_sources: 2 }]}
        />
      )
    )
    expect(screen.getByText(/studio.kindQuiz · studio.outputSources ·/)).toBeInTheDocument()
    fireEvent.click(screen.getByText('AI kvíz'))
    // Studio › Kvíz, the quiz itself and how it was made
    expect(screen.getByRole('heading', { name: 'AI kvíz' })).toBeInTheDocument()
    expect(screen.getByText('Největší rybník?')).toBeInTheDocument()
    fireEvent.click(screen.getByText(/studio.showPromptAndSources/))
    expect(screen.getByText('Rybníky')).toBeInTheDocument()
    expect(screen.getByText(/rybníky/)).toBeInTheDocument()
    fireEvent.click(screen.getByText('Rožmberk'))
    expect(screen.getByText('Má 489 ha.')).toBeInTheDocument()
    // back to the list
    fireEvent.click(screen.getByRole('button', { name: 'common.close' }))
    expect(screen.queryByText('Největší rybník?')).not.toBeInTheDocument()
  })

  it('shows a hint while there are no outputs', () => {
    render(withQuery(<StudioColumn notebookId="notebook:1" sourceSelections={{}} isLoading={false} outputs={[]} />))
    expect(screen.getByText('studio.outputsEmpty')).toBeInTheDocument()
  })
})

describe('NotesSection', () => {
  it('lists notes, opens the editor and folds the group', () => {
    render(<NotesSection notebookId="notebook:1" notes={[note('note:2', 'Firemní AI řešení', 'Text', 'human')]} />)
    expect(screen.getAllByRole('listitem')).toHaveLength(1)
    fireEvent.click(screen.getByText('Firemní AI řešení'))
    expect(screen.getByTestId('editor')).toHaveTextContent('Firemní AI řešení')
    fireEvent.click(screen.getByRole('button', { name: /common.notes/ }))
    expect(screen.queryByRole('listitem')).not.toBeInTheDocument()
  })

  it('shows a hint without notes', () => {
    render(<NotesSection notebookId="notebook:1" notes={[]} />)
    expect(screen.getByText('notebooks.notesEmptyHint')).toBeInTheDocument()
  })
})
