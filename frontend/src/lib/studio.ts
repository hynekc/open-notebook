/**
 * Studio outputs (summaries, flashcards, mind map) are saved as notes. Their
 * content starts with a marker and structured outputs carry their data in a
 * fenced JSON block (see api/routers/studio.py).
 */
export type StudioKind = 'summary_brief' | 'summary_detailed' | 'flashcards' | 'mindmap'

export interface Flashcard {
  front: string
  back: string
}

export interface FlashcardsData {
  title: string
  cards: Flashcard[]
}

export interface MindMapNode {
  label: string
  children: MindMapNode[]
}

export interface MindMapData {
  title: string
  root: MindMapNode
}

const MARKER = /^<!--\s*open-notebook-studio:([a-z_]+)(?:\s+sources=(\d+))?\s*-->\s*/
const DATA_BLOCK = /```json open-notebook-studio\n([\s\S]*?)\n```\s*$/
const KINDS: StudioKind[] = ['summary_brief', 'summary_detailed', 'flashcards', 'mindmap']

export function studioKind(content?: string | null): StudioKind | null {
  const match = content?.match(MARKER)
  const kind = match?.[1] as StudioKind | undefined
  return kind && KINDS.includes(kind) ? kind : null
}

/** Kind of a Studio output from a note list entry (content may be left out) */
export function noteStudioKind(note: { content?: string | null; studio_kind?: string | null }): StudioKind | null {
  const kind = note.studio_kind as StudioKind | null | undefined
  return kind && KINDS.includes(kind) ? kind : studioKind(note.content)
}

/** Source count of a Studio output from a note list entry */
export function noteStudioSources(note: { content?: string | null; studio_sources?: number | null }): number | null {
  return note.studio_sources ?? studioSourceCount(note.content)
}

/** How many sources the output was generated from (older outputs: unknown) */
export function studioSourceCount(content?: string | null): number | null {
  const count = content?.match(MARKER)?.[2]
  return count ? Number(count) : null
}

/** Content without the marker and the data block (Markdown for reading) */
export function studioReadable(content?: string | null): string {
  return (content ?? '').replace(MARKER, '').replace(DATA_BLOCK, '').trim()
}

/** One-line preview without Markdown marks */
export function studioPreview(content?: string | null): string {
  return studioReadable(content)
    .replace(/^#+\s*/gm, '')
    .replace(/^\s*[-*]\s+/gm, '')
    .replace(/\*\*|__|`/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

export function studioData<T>(content?: string | null): T | null {
  const match = content?.match(DATA_BLOCK)
  if (!match) return null
  try {
    return JSON.parse(match[1]) as T
  } catch {
    return null
  }
}

/** Translated name of a Studio output (literal keys for the unused-key check) */
export function studioKindLabel(t: (key: string) => string, kind: StudioKind): string {
  switch (kind) {
    case 'summary_brief':
      return t('studio.kindSummaryBrief')
    case 'summary_detailed':
      return t('studio.kindSummaryDetailed')
    case 'flashcards':
      return t('studio.kindFlashcards')
    case 'mindmap':
      return t('studio.kindMindmap')
  }
}
