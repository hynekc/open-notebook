'use client'

import { useMemo, useState } from 'react'
import { formatDistanceToNow } from 'date-fns'
import { BarChart3, Eye, FileText, GalleryVerticalEnd, ListChecks, MoreVertical, Network, Presentation, Sparkles, Trash2, type LucideIcon } from 'lucide-react'
import type { NoteResponse, SourceListResponse } from '@/lib/types/api'
import type { ContextMode } from '@/lib/types/notebook-context'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import { CollapsibleColumn, createCollapseButton } from '@/components/notebooks/CollapsibleColumn'
import { useDeleteNote } from '@/lib/hooks/use-notes'
import { useTranslation } from '@/lib/hooks/use-translation'
import { useNotebookColumnsStore } from '@/lib/stores/notebook-columns-store'
import { noteStudioKind, noteStudioSources, studioKindLabel, type StudioKind } from '@/lib/studio'
import { getDateLocale } from '@/lib/utils/date-locale'
import { cn } from '@/lib/utils'
import { StudioPanel } from './StudioPanel'
import { StudioOutputView } from './StudioOutputView'
import { useStudioViewStore } from '@/lib/stores/studio-view-store'
import { StudioJobRow } from './StudioJobRow'
import { useStudioJobsStore } from '@/lib/stores/studio-jobs-store'

const KIND_ICONS: Record<StudioKind, { icon: LucideIcon; color: string }> = {
  report: { icon: FileText, color: 'text-teal' },
  summary_brief: { icon: FileText, color: 'text-teal' },
  summary_detailed: { icon: FileText, color: 'text-teal' },
  flashcards: { icon: GalleryVerticalEnd, color: 'text-gold' },
  quiz: { icon: ListChecks, color: 'text-type-video' },
  presentation: { icon: Presentation, color: 'text-sage' },
  infographic: { icon: BarChart3, color: 'text-gold' },
  mindmap: { icon: Network, color: 'text-sage' },
}

interface StudioColumnProps {
  notebookId: string
  sources?: SourceListResponse[]
  /** Chat context of the sources; Studio generates from the included ones */
  sourceSelections: Record<string, ContextMode>
  /** Studio outputs of the notebook (notes with the Studio marker) */
  outputs: NoteResponse[]
  isLoading: boolean
}

/**
 * Right column (like NotebookLM Studio): tiles of what can be generated and,
 * below them, the generated outputs; a click opens the output's viewer.
 */
export function StudioColumn({ notebookId, sources, sourceSelections, outputs, isLoading }: StudioColumnProps) {
  const { t, language } = useTranslation()
  const { notesCollapsed, toggleNotes } = useNotebookColumnsStore()
  const { viewed: viewedRef, open: openOutput, close: closeOutput } = useStudioViewStore()
  const viewed = viewedRef?.notebookId === notebookId ? outputs.find((note) => note.id === viewedRef.noteId) : undefined
  const setViewed = (note?: NoteResponse) => (note ? openOutput(notebookId, note.id) : closeOutput())
  const [toDelete, setToDelete] = useState<string | null>(null)
  const deleteNote = useDeleteNote()
  const allJobs = useStudioJobsStore((state) => state.jobs)
  const jobs = useMemo(() => allJobs.filter((job) => job.notebookId === notebookId), [allJobs, notebookId])

  const label = t('studio.title')
  const collapseButton = useMemo(() => createCollapseButton(toggleNotes, label, 'right'), [toggleNotes, label])

  const handleDeleteConfirm = async () => {
    if (!toDelete) return
    try {
      await deleteNote.mutateAsync(toDelete)
      if (viewed?.id === toDelete) closeOutput()
      setToDelete(null)
    } catch (error) {
      console.error('Failed to delete Studio output:', error)
    }
  }

  return (
    <>
      <CollapsibleColumn isCollapsed={notesCollapsed} onToggle={toggleNotes} collapsedIcon={Sparkles} collapsedLabel={label}>
        <Card className="flex h-full flex-1 flex-col overflow-hidden">
          <CardHeader className="flex-shrink-0 pb-3">
            <div className="flex items-center justify-between gap-2">
              <CardTitle className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.13em] text-muted-foreground">
                <span aria-hidden className="h-3.5 w-[3px] rounded-full bg-teal" />
                {label}
              </CardTitle>
              {collapseButton}
            </div>
          </CardHeader>
          <CardContent className="flex min-h-0 flex-1 flex-col gap-3">
            {viewed ? (
              <StudioOutputView note={viewed} onClose={() => setViewed(undefined)} onDelete={setToDelete} />
            ) : (
            <>
            <div className="flex-shrink-0">
              <StudioPanel notebookId={notebookId} sources={sources ?? []} sourceSelections={sourceSelections} />
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto border-t pt-2">
              {isLoading ? (
                <div className="flex justify-center py-6">
                  <LoadingSpinner />
                </div>
              ) : outputs.length === 0 && jobs.length === 0 ? (
                <p className="px-1 py-4 text-center text-xs text-muted-foreground">{t('studio.outputsEmpty')}</p>
              ) : (
                <ul className="space-y-0.5">
                  {jobs.map((job) => (
                    <StudioJobRow key={job.id} job={job} />
                  ))}
                  {outputs.map((note) => {
                    const kind = noteStudioKind(note)
                    const { icon: Icon, color } = KIND_ICONS[kind ?? 'summary_brief']
                    const count = noteStudioSources(note)
                    const when = formatDistanceToNow(new Date(note.updated), {
                      addSuffix: true,
                      locale: getDateLocale(language),
                    })
                    return (
                      <li
                        key={note.id}
                        className="group flex cursor-pointer items-center gap-3 rounded-md px-2 py-2 hover:bg-accent/50"
                        onClick={() => setViewed(note)}
                        title={kind ? studioKindLabel(t, kind) : undefined}
                      >
                        <Icon className={cn('h-5 w-5 shrink-0', color)} aria-hidden />
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm">{note.title || t('sources.untitledNote')}</p>
                          <p className="truncate text-xs text-muted-foreground">
                            {[kind ? studioKindLabel(t, kind) : null, count ? t('studio.outputSources', { count }) : null, when]
                              .filter(Boolean)
                              .join(' · ')}
                          </p>
                        </div>
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button
                              variant="ghost"
                              size="sm"
                              className="h-7 w-7 shrink-0 p-0"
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
                                setViewed(note)
                              }}
                            >
                              <Eye className="mr-2 h-4 w-4" />
                              {t('studio.open')}
                            </DropdownMenuItem>
                            <DropdownMenuItem
                              onClick={(event) => {
                                event.stopPropagation()
                                setToDelete(note.id)
                              }}
                              className="text-destructive focus:text-destructive"
                            >
                              <Trash2 className="mr-2 h-4 w-4" />
                              {t('common.delete')}
                            </DropdownMenuItem>
                          </DropdownMenuContent>
                        </DropdownMenu>
                      </li>
                    )
                  })}
                </ul>
              )}
            </div>
            </>
            )}
          </CardContent>
        </Card>
      </CollapsibleColumn>


      <ConfirmDialog
        open={!!toDelete}
        onOpenChange={(open) => !open && setToDelete(null)}
        title={t('common.delete')}
        description={t('studio.deleteConfirm')}
        confirmText={t('common.delete')}
        onConfirm={handleDeleteConfirm}
        isLoading={deleteNote.isPending}
        confirmVariant="destructive"
      />
    </>
  )
}
