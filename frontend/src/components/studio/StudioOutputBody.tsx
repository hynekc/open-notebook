'use client'

import { MarkdownRenderer } from '@/components/ui/markdown-renderer'
import {
  noteStudioKind,
  studioData,
  studioMeta,
  studioReadable,
  type FlashcardsData,
  type InfographicData,
  type MindMapData,
  type PresentationData,
  type QuizData,
} from '@/lib/studio'
import type { NoteResponse } from '@/lib/types/api'
import { FlashcardsViewer } from './FlashcardsViewer'
import { InfographicViewer } from './InfographicViewer'
import { MindMapViewer } from './MindMapViewer'
import { QuizViewer } from './QuizViewer'
import { PrintableSlides, SlidesViewer } from './SlidesViewer'

/** The output's content: flashcards, quiz, mind map, slides, infographic or text */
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
  if (kind === 'presentation') {
    const data = studioData<PresentationData>(content)
    if (data?.slides?.length)
      return (
        <>
          <SlidesViewer deck={data} />
          {/* Every slide drawn out of sight, for printing to PDF */}
          <PrintableSlides deck={data} />
        </>
      )
  }
  if (kind === 'infographic') {
    const data = studioData<InfographicData>(content)
    const meta = studioMeta(content)
    if (data?.sections?.length)
      return <InfographicViewer data={data} orientation={meta?.orientation} visualStyle={meta?.visual_style} />
  }
  return (
    <div className="text-sm leading-relaxed">
      <MarkdownRenderer>{studioReadable(content)}</MarkdownRenderer>
    </div>
  )
}
