'use client'

import { useState } from 'react'
import { Plus, Sparkles } from 'lucide-react'
import type { SourceListResponse } from '@/lib/types/api'
import { Button } from '@/components/ui/button'
import { useTranslation } from '@/lib/hooks/use-translation'
import { GenerateNoteDialog } from './GenerateNoteDialog'
import { NoteEditorDialog } from './NoteEditorDialog'

interface NoteActionsProps {
  notebookId: string
  sources?: SourceListResponse[]
}

/** Generate a note from sources or write a new one; shown in the notebook chat header. */
export function NoteActions({ notebookId, sources }: NoteActionsProps) {
  const { t } = useTranslation()
  const [generateOpen, setGenerateOpen] = useState(false)
  const [editorOpen, setEditorOpen] = useState(false)

  return (
    <>
      <Button
        size="sm"
        variant="outline"
        className="shrink-0 whitespace-nowrap"
        onClick={() => setGenerateOpen(true)}
        title={t('notebooks.generateNote')}
        aria-label={t('notebooks.generateButton')}
      >
        <Sparkles className="h-4 w-4 @xl/card-header:mr-2" />
        {/* Labels only when the chat is wide enough; narrow, the icons carry a tooltip */}
        <span className="hidden @xl/card-header:inline">{t('notebooks.generateButton')}</span>
      </Button>
      <Button
        size="sm"
        variant="outline"
        className="shrink-0 whitespace-nowrap"
        onClick={() => setEditorOpen(true)}
        title={t('notebooks.newNote')}
        aria-label={t('notebooks.newNote')}
      >
        <Plus className="h-4 w-4 @xl/card-header:mr-2" />
        <span className="hidden @xl/card-header:inline">{t('notebooks.newNote')}</span>
      </Button>
      <GenerateNoteDialog open={generateOpen} onOpenChange={setGenerateOpen} notebookId={notebookId} sources={sources} />
      <NoteEditorDialog open={editorOpen} onOpenChange={setEditorOpen} notebookId={notebookId} />
    </>
  )
}
