import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { studioData, studioKind, studioReadable, type MindMapData } from '@/lib/studio'
import { FlashcardsViewer } from './FlashcardsViewer'
import { MindMapViewer } from './MindMapViewer'
import { StudioPanel } from './StudioPanel'
import type { SourceListResponse } from '@/lib/types/api'

const access = vi.hoisted(() => ({ role: undefined as string | undefined }))

vi.mock('@/lib/hooks/use-translation', () => ({
  useTranslation: () => ({ t: (key: string) => key, language: 'cs-CZ' }),
}))
vi.mock('@/lib/hooks/use-sharing', () => ({
  useNotebookAccess: () => (access.role ? { role: access.role } : undefined),
}))
vi.mock('./StudioGenerateDialog', () => ({
  StudioGenerateDialog: ({ tile, defaultSourceIds }: { tile: string | null; defaultSourceIds: string[] }) =>
    tile ? <div data-testid="dialog">{`${tile}|${JSON.stringify(defaultSourceIds)}`}</div> : null,
}))

const CONTENT = [
  '<!-- open-notebook-studio:mindmap -->',
  '',
  '- Rybníky',
  '  - Rožmberk',
  '',
  '```json open-notebook-studio',
  '{"title": "Mapa", "root": {"label": "Rybníky", "children": [{"label": "Rožmberk", "children": [{"label": "1590", "children": []}]}]}}',
  '```',
  '',
].join('\n')

describe('studio content', () => {
  it('reads the kind, the text and the data', () => {
    expect(studioKind(CONTENT)).toBe('mindmap')
    expect(studioKind('Obyčejná poznámka')).toBeNull()
    expect(studioKind('<!-- open-notebook-studio:neznamy -->')).toBeNull()
    expect(studioReadable(CONTENT)).toBe('- Rybníky\n  - Rožmberk')
    expect(studioData<MindMapData>(CONTENT)?.root.children[0].label).toBe('Rožmberk')
    expect(studioData('<!-- open-notebook-studio:mindmap -->\n```json open-notebook-studio\n{chyba\n```')).toBeNull()
  })
})

describe('FlashcardsViewer', () => {
  const cards = [
    { front: 'Co je Rožmberk?', back: 'Největší rybník.' },
    { front: 'Kdo ho postavil?', back: 'Jakub Krčín.' },
  ]

  it('flips a card and moves between cards', () => {
    render(<FlashcardsViewer cards={cards} />)
    const card = screen.getByRole('button', { name: 'studio.flashcardShowBack' })
    fireEvent.click(card)
    expect(screen.getByRole('button', { name: 'studio.flashcardShowFront' })).toBeInTheDocument()
    expect(screen.getByText('1 / 2')).toBeInTheDocument()
    fireEvent.keyDown(window, { key: 'ArrowRight' })
    expect(screen.getByText('2 / 2')).toBeInTheDocument()
    // a new card starts on the question side
    expect(screen.getByRole('button', { name: 'studio.flashcardShowBack' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'common.next' })).toBeDisabled()
  })
})

describe('MindMapViewer', () => {
  it('shows the main branches, toggles a branch, collapses and expands all', () => {
    const data = studioData<MindMapData>(CONTENT)!
    render(<MindMapViewer root={data.root} />)
    expect(screen.getByText('Rožmberk')).toBeInTheDocument()
    expect(screen.queryByText('1590')).not.toBeInTheDocument()
    fireEvent.click(screen.getByText('Rožmberk'))
    expect(screen.getByText('1590')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /studio.mindmapCollapseAll/ }))
    expect(screen.getByText('Rožmberk')).toBeInTheDocument()
    expect(screen.queryByText('1590')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /studio.mindmapExpandAll/ }))
    expect(screen.getByText('1590')).toBeInTheDocument()
  })
})

describe('StudioPanel', () => {
  const sources = [
    { id: 'source:a', title: 'A' },
    { id: 'source:b', title: 'B' },
  ] as SourceListResponse[]

  it('generates from the sources included in the chat', () => {
    access.role = undefined
    render(
      <StudioPanel notebookId="notebook:1" sources={sources} sourceSelections={{ 'source:a': 'full', 'source:b': 'off' }} />
    )
    fireEvent.click(screen.getByRole('button', { name: /studio.kindFlashcards/ }))
    expect(screen.getByTestId('dialog')).toHaveTextContent('flashcards|["source:a"]')
  })

  it('preselects every included source, offers the quiz and blocks readers', () => {
    const { unmount } = render(
      <StudioPanel notebookId="notebook:1" sources={sources} sourceSelections={{ 'source:a': 'full', 'source:b': 'insights' }} />
    )
    fireEvent.click(screen.getByRole('button', { name: /studio.tileReports/ }))
    expect(screen.getByTestId('dialog')).toHaveTextContent('report|["source:a","source:b"]')
    unmount()
    const second = render(<StudioPanel notebookId="notebook:1" sources={sources} sourceSelections={{}} />)
    fireEvent.click(screen.getByRole('button', { name: /studio.kindQuiz/ }))
    expect(screen.getByTestId('dialog')).toHaveTextContent('quiz|["source:a","source:b"]')
    second.unmount()
    access.role = 'ctenar'
    render(<StudioPanel notebookId="notebook:1" sources={sources} sourceSelections={{}} />)
    expect(screen.getByRole('button', { name: /studio.kindMindmap/ })).toBeDisabled()
  })
})
