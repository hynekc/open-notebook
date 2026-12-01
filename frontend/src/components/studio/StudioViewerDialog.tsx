'use client'

import type { NoteResponse } from '@/lib/types/api'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { MarkdownRenderer } from '@/components/ui/markdown-renderer'
import { useTranslation } from '@/lib/hooks/use-translation'
import { useNote } from '@/lib/hooks/use-notes'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import {
  studioData,
  noteStudioKind,
  studioKindLabel,
  studioReadable,
  type FlashcardsData,
  type MindMapData,
} from '@/lib/studio'
import { FlashcardsViewer } from './FlashcardsViewer'
import { MindMapViewer } from './MindMapViewer'

interface StudioViewerDialogProps {
  note?: NoteResponse
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** Shows a Studio output: summary as text, flashcards to flip, mind map to explore. */
export function StudioViewerDialog({ note, open, onOpenChange }: StudioViewerDialogProps) {
  const { t } = useTranslation()
  // Note lists leave the content out: the full note is loaded when it opens
  const { data: full, isLoading } = useNote(note?.id, { enabled: open && !!note && !note.content })
  const content = note?.content ?? full?.content
  const kind = note ? noteStudioKind(note) : null
  const flashcards = kind === 'flashcards' ? studioData<FlashcardsData>(content) : null
  const mindmap = kind === 'mindmap' ? studioData<MindMapData>(content) : null
  const kindLabel = kind ? studioKindLabel(t, kind) : ''

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-4xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{note?.title || kindLabel}</DialogTitle>
          <DialogDescription>{kindLabel}</DialogDescription>
        </DialogHeader>
        {!content && isLoading ? (
          <div className="flex justify-center py-10">
            <LoadingSpinner />
          </div>
        ) : flashcards && flashcards.cards.length > 0 ? (
          <FlashcardsViewer cards={flashcards.cards} />
        ) : mindmap ? (
          <MindMapViewer root={mindmap.root} />
        ) : (
          <div className="text-sm leading-relaxed">
            <MarkdownRenderer>{studioReadable(content)}</MarkdownRenderer>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
