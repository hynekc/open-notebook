/**
 * Studio outputs (reports, flashcards, quiz, mind map) are saved as notes. Their
 * content starts with a marker and carries the viewer data and how the output
 * was made (meta) in a fenced JSON block (see api/routers/studio.py).
 * summary_brief / summary_detailed are outputs of older versions.
 */
export type StudioKind =
  | 'report'
  | 'flashcards'
  | 'quiz'
  | 'mindmap'
  | 'presentation'
  | 'infographic'
  | 'summary_brief'
  | 'summary_detailed'

export type StudioDifficulty = 'easy' | 'medium' | 'hard'
export type DeckFormat = 'detailed' | 'presenter'
export type DeckLength = 'short' | 'default'
export type InfographicOrientation = 'landscape' | 'portrait' | 'square'
export type InfographicStyle = 'auto' | 'clean' | 'bold' | 'dark' | 'pastel'
export type InfographicDetail = 'brief' | 'standard' | 'detailed'

export type Slide =
  | { type: 'section'; title: string; notes?: string }
  | { type: 'bullets'; title: string; bullets: string[]; notes?: string }
  | {
      type: 'two_columns'
      title: string
      left_title: string
      left: string[]
      right_title: string
      right: string[]
      notes?: string
    }
  | { type: 'stats'; title: string; stats: { value: string; label: string }[]; notes?: string }
  | { type: 'quote'; title: string; quote: string; source?: string; notes?: string }

export interface PresentationData {
  title: string
  subtitle?: string
  slides: Slide[]
}

export interface InfographicData {
  title: string
  subtitle?: string
  stats: { value: string; label: string }[]
  sections: { heading: string; icon: string; text: string; points: string[] }[]
  takeaway?: string
}

/** How an output was made: shown by "Show prompt and sources" */
export interface StudioMeta {
  template?: string | null
  template_title?: string | null
  instructions?: string | null
  focus?: string | null
  language?: string | null
  difficulty?: StudioDifficulty | null
  count?: number | null
  sources?: { id: string; title: string }[]
  feedback?: 'good' | 'bad' | null
  deck_format?: DeckFormat | null
  length?: DeckLength | null
  outline_reviewed?: boolean | null
  orientation?: InfographicOrientation | null
  visual_style?: InfographicStyle | null
  detail?: InfographicDetail | null
}

export interface QuizQuestion {
  question: string
  options: string[]
  answer: number
  hint?: string
  explanation?: string
}

export interface QuizData {
  title: string
  questions: QuizQuestion[]
}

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
const KINDS: StudioKind[] = [
  'report',
  'flashcards',
  'quiz',
  'mindmap',
  'presentation',
  'infographic',
  'summary_brief',
  'summary_detailed',
]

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

/** How the output was made (older outputs have no meta) */
export function studioMeta(content?: string | null): StudioMeta | null {
  return studioData<{ meta?: StudioMeta }>(content)?.meta ?? null
}

/** Content with the meta changed (e.g. feedback); null when it has no data block */
export function withStudioMeta(content: string, change: Partial<StudioMeta>): string | null {
  const match = content.match(DATA_BLOCK)
  if (!match) return null
  try {
    const data = JSON.parse(match[1]) as { meta?: StudioMeta }
    data.meta = { ...(data.meta ?? {}), ...change }
    return content.replace(DATA_BLOCK, '```json open-notebook-studio\n' + JSON.stringify(data) + '\n```\n')
  } catch {
    return null
  }
}

function csvCell(value: string): string {
  return /[",\n;]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value
}

/** Flashcards or quiz as CSV (front/back), e.g. for importing into Anki */
export function studioCsv(kind: StudioKind, content?: string | null): string | null {
  if (kind === 'flashcards') {
    const cards = studioData<FlashcardsData>(content)?.cards ?? []
    return cards.map((card) => [card.front, card.back].map(csvCell).join(',')).join('\n') + '\n'
  }
  if (kind === 'quiz') {
    const questions = studioData<QuizData>(content)?.questions ?? []
    return (
      questions
        .map((q) => {
          const options = q.options.map((option, i) => `${String.fromCharCode(65 + i)}) ${option}`).join('\n')
          const answer = `${String.fromCharCode(65 + q.answer)}) ${q.options[q.answer] ?? ''}`
          return [`${q.question}\n${options}`, [answer, q.explanation].filter(Boolean).join('\n')]
            .map(csvCell)
            .join(',')
        })
        .join('\n') + '\n'
    )
  }
  return null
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
    case 'quiz':
      return t('studio.kindQuiz')
    case 'report':
      return t('studio.kindReport')
    case 'mindmap':
      return t('studio.kindMindmap')
    case 'presentation':
      return t('studio.kindPresentation')
    case 'infographic':
      return t('studio.kindInfographic')
  }
}
