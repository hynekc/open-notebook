'use client'

import { MarkdownRenderer } from '@/components/ui/markdown-renderer'
import {
  noteStudioKind,
  studioData,
  studioReadable,
  type FlashcardsData,
  type MindMapData,
  type QuizData,
} from '@/lib/studio'
import type { NoteResponse } from '@/lib/types/api'
import { FlashcardsViewer } from './FlashcardsViewer'
import { MindMapViewer } from './MindMapViewer'
import { QuizViewer } from './QuizViewer'

/** The output's content: flashcards, quiz, mind map or text */
export function StudioOutputBody({ note, content }: { note: NoteResponse; content?: string | null }) {
  const kind = noteStudioKind({ ...note, content })
  if (kind === 'flashcards') {
    const data = studioData<FlashcardsData>(content)
    if (data?.cards.length) return <FlashcardsViewer cards={data.cards} />
  }
  if (kind === 'quiz') {
    const data = studioData<QuizData>(content)
    if (data?.questions.length) return <QuizViewer questions={data.questions} />
  }
  if (kind === 'mindmap') {
    const data = studioData<MindMapData>(content)
    if (data) return <MindMapViewer root={data.root} />
  }
  return (
    <div className="text-sm leading-relaxed">
      <MarkdownRenderer>{studioReadable(content)}</MarkdownRenderer>
    </div>
  )
}
