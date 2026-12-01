import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { studioKind, studioSourceCount } from '@/lib/studio'
import { StudioColumn } from './StudioColumn'
import { NotesSection } from '@/components/notebooks/NotesSection'
import type { NoteResponse } from '@/lib/types/api'

vi.mock('@/lib/hooks/use-translation', () => ({
  useTranslation: () => ({ t: (key: string) => key, language: 'cs-CZ' }),
}))
vi.mock('@/lib/hooks/use-sharing', () => ({ useNotebookAccess: () => undefined }))
vi.mock('@/lib/hooks/use-notes', () => ({
  useDeleteNote: () => ({ mutateAsync: vi.fn(), isPending: false }),
}))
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
  it('lists the outputs and opens one in its viewer', () => {
    render(
      <StudioColumn
        notebookId="notebook:1"
        sources={[]}
        sourceSelections={{}}
        isLoading={false}
        outputs={[note('note:1', 'AI mapa', '<!-- open-notebook-studio:mindmap sources=7 -->\n\n- x')]}
      />
    )
    expect(screen.getByText('AI mapa')).toBeInTheDocument()
    expect(screen.getByText(/studio.kindMindmap · studio.outputSources ·/)).toBeInTheDocument()
    fireEvent.click(screen.getByText('AI mapa'))
    expect(screen.getByTestId('viewer')).toHaveTextContent('AI mapa')
  })

  it('shows a hint while there are no outputs', () => {
    render(<StudioColumn notebookId="notebook:1" sourceSelections={{}} isLoading={false} outputs={[]} />)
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
