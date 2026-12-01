import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { noteStudioKind, noteStudioSources } from '@/lib/studio'
import { StudioViewerDialog } from './StudioViewerDialog'
import type { NoteResponse } from '@/lib/types/api'

const useNote = vi.hoisted(() => vi.fn())
vi.mock('@/lib/hooks/use-translation', () => ({
  useTranslation: () => ({ t: (key: string) => key, language: 'cs-CZ' }),
}))
vi.mock('@/lib/hooks/use-notes', () => ({ useNote }))

// Seznam poznámek z API obsah vynechává (jako skutečné GET /api/notes?notebook_id=…)
const fromList = {
  id: 'note:1',
  title: 'Kartičky',
  content: null,
  note_type: 'ai',
  created: '2026-12-01T10:00:00Z',
  updated: '2026-12-01T10:00:00Z',
  studio_kind: 'flashcards',
  studio_sources: 15,
} as NoteResponse

describe('Studio outputs from a note list without content', () => {
  it('recognises the kind and source count from the list fields', () => {
    expect(noteStudioKind(fromList)).toBe('flashcards')
    expect(noteStudioSources(fromList)).toBe(15)
    expect(noteStudioKind({ ...fromList, studio_kind: null })).toBeNull()
    expect(noteStudioKind({ ...fromList, studio_kind: 'neznamy' })).toBeNull()
  })

  it('loads the full note when the viewer opens', () => {
    useNote.mockReturnValue({
      isLoading: false,
      data: {
        ...fromList,
        content:
          '<!-- open-notebook-studio:flashcards sources=15 -->\n\n- a\n\n```json open-notebook-studio\n{"title": "K", "cards": [{"front": "Otázka 1", "back": "Odpověď 1"}]}\n```\n',
      },
    })
    render(<StudioViewerDialog note={fromList} open onOpenChange={() => {}} />)
    expect(useNote).toHaveBeenCalledWith('note:1', { enabled: true })
    expect(screen.getByText('Otázka 1')).toBeInTheDocument()
  })
})
