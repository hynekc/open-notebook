'use client'

import type { NoteResponse } from '@/lib/types/api'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import { useNote } from '@/lib/hooks/use-notes'
import { useTranslation } from '@/lib/hooks/use-translation'
import { noteStudioKind, studioKindLabel } from '@/lib/studio'
import { StudioOutputBody } from './StudioOutputBody'

interface StudioViewerDialogProps {
  note?: NoteResponse
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** A Studio output on the whole screen (summary, report, flashcards, quiz, mind map). */
export function StudioViewerDialog({ note, open, onOpenChange }: StudioViewerDialogProps) {
  const { t } = useTranslation()
  // Note lists leave the content out: the full note is loaded when it opens
  const { data: full, isLoading } = useNote(note?.id, { enabled: open && !!note && !note.content })
  const content = note?.content ?? full?.content
  const kind = note ? noteStudioKind(note) : null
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
        ) : note ? (
          <StudioOutputBody note={note} content={content} />
        ) : null}
      </DialogContent>
    </Dialog>
  )
}
