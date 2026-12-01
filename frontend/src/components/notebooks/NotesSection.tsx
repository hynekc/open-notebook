'use client'

import { useState } from 'react'
import { Bot, ChevronDown, ChevronRight, ListChecks, MoreVertical, Pencil, StickyNote, Trash2 } from 'lucide-react'
import type { NoteResponse } from '@/lib/types/api'
import type { NoteContextMode } from '@/lib/types/notebook-context'
import type { NoteContextDefault } from '@/lib/utils/source-context'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { ContextToggle } from '@/components/common/ContextToggle'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { NoteEditorDialog } from '@/app/(dashboard)/notebooks/components/NoteEditorDialog'
import { useDeleteNote } from '@/lib/hooks/use-notes'
import { useTranslation } from '@/lib/hooks/use-translation'
import { cn } from '@/lib/utils'

interface NotesSectionProps {
  notebookId: string
  /** Notes of the notebook without the Studio outputs */
  notes: NoteResponse[]
  contextSelections?: Record<string, NoteContextMode>
  onContextModeChange?: (noteId: string, mode: NoteContextMode) => void
  onBulkContextModeChange?: (action: NoteContextDefault) => void
}

/**
 * Notes as a group at the top of the sources panel (like NotebookLM): one
 * compact row per note with its chat-context switch; a click opens the editor.
 */
export function NotesSection({
  notebookId,
  notes,
  contextSelections,
  onContextModeChange,
  onBulkContextModeChange,
}: NotesSectionProps) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(true)
  const [editingNote, setEditingNote] = useState<NoteResponse | undefined>()
  const [noteToDelete, setNoteToDelete] = useState<string | null>(null)
  const deleteNote = useDeleteNote()

  const handleDeleteConfirm = async () => {
    if (!noteToDelete) return
    try {
      await deleteNote.mutateAsync(noteToDelete)
      setNoteToDelete(null)
    } catch (error) {
      console.error('Failed to delete note:', error)
    }
  }

  return (
    <section className="mb-3 border-b pb-3" aria-label={t('common.notes')}>
      <div className="flex items-center gap-1">
        <button
          type="button"
          onClick={() => setOpen((value) => !value)}
          aria-expanded={open}
          className="flex flex-1 items-center gap-1.5 rounded-md px-1 py-1 text-left text-sm font-medium hover:bg-accent/50"
        >
          {open ? <ChevronDown className="h-4 w-4 text-muted-foreground" /> : <ChevronRight className="h-4 w-4 text-muted-foreground" />}
          <span>{t('common.notes')}</span>
          <span className="text-xs font-normal text-muted-foreground">{notes.length}</span>
        </button>
        {onBulkContextModeChange && notes.length > 0 && (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="sm" className="h-7 px-2 text-muted-foreground" title={t('sources.bulkContext')}>
                <ListChecks className="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem onClick={() => onBulkContextModeChange('include')}>
                {t('sources.includeAllInContext')}
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => onBulkContextModeChange('exclude')}>
                {t('sources.excludeAllFromContext')}
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}
      </div>

      {open && (
        notes.length === 0 ? (
          <p className="px-7 py-1.5 text-xs text-muted-foreground">{t('notebooks.notesEmptyHint')}</p>
        ) : (
          <ul className="mt-1 space-y-0.5">
            {notes.map((note) => (
              <li
                key={note.id}
                className="group flex cursor-pointer items-center gap-2 rounded-md py-1.5 pl-6 pr-1 hover:bg-accent/50"
                onClick={() => setEditingNote(note)}
              >
                {note.note_type === 'ai' ? (
                  <Bot className="h-4 w-4 shrink-0 text-teal" aria-label={t('common.aiGenerated')} />
                ) : (
                  <StickyNote className="h-4 w-4 shrink-0 text-gold" aria-label={t('common.human')} />
                )}
                <span className={cn('min-w-0 flex-1 truncate text-sm', !note.title && 'text-muted-foreground')}>
                  {note.title || t('sources.untitledNote')}
                </span>
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-7 w-7 p-0 opacity-0 transition-opacity focus-visible:opacity-100 group-hover:opacity-100"
                      onClick={(event) => event.stopPropagation()}
                      aria-label={t('common.actions')}
                    >
                      <MoreVertical className="h-4 w-4" />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end" className="w-44">
                    <DropdownMenuItem
                      onClick={(event) => {
                        event.stopPropagation()
                        setEditingNote(note)
                      }}
                    >
                      <Pencil className="mr-2 h-4 w-4" />
                      {t('common.edit')}
                    </DropdownMenuItem>
                    <DropdownMenuItem
                      onClick={(event) => {
                        event.stopPropagation()
                        setNoteToDelete(note.id)
                      }}
                      className="text-destructive focus:text-destructive"
                    >
                      <Trash2 className="mr-2 h-4 w-4" />
                      {t('notebooks.deleteNote')}
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
                {onContextModeChange && contextSelections?.[note.id] && (
                  <div onClick={(event) => event.stopPropagation()}>
                    <ContextToggle
                      mode={contextSelections[note.id]}
                      hasInsights={false}
                      onChange={(mode) => onContextModeChange(note.id, mode)}
                    />
                  </div>
                )}
              </li>
            ))}
          </ul>
        )
      )}

      <NoteEditorDialog
        open={!!editingNote}
        onOpenChange={(value) => !value && setEditingNote(undefined)}
        notebookId={notebookId}
        note={editingNote}
      />

      <ConfirmDialog
        open={!!noteToDelete}
        onOpenChange={(value) => !value && setNoteToDelete(null)}
        title={t('notebooks.deleteNote')}
        description={t('notebooks.deleteNoteConfirm')}
        confirmText={t('common.delete')}
        onConfirm={handleDeleteConfirm}
        isLoading={deleteNote.isPending}
        confirmVariant="destructive"
      />
    </section>
  )
}
