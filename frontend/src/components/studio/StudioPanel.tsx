'use client'

import { useMemo, useState } from 'react'
import { FileText, GalleryVerticalEnd, Image as ImageIcon, ListChecks, Mic, Network, Presentation, type LucideIcon } from 'lucide-react'
import type { SourceListResponse } from '@/lib/types/api'
import type { ContextMode } from '@/lib/types/notebook-context'
import { useNotebookAccess } from '@/lib/hooks/use-sharing'
import { useTranslation } from '@/lib/hooks/use-translation'
import { cn } from '@/lib/utils'
import { StudioGenerateDialog, type StudioTile } from './StudioGenerateDialog'

interface StudioPanelProps {
  notebookId: string
  sources: SourceListResponse[]
  /** Chat context of the sources; sources switched off are left out */
  sourceSelections: Record<string, ContextMode>
}

/** Tiles of what can be generated from the notebook sources (like NotebookLM Studio). */
export function StudioPanel({ notebookId, sources, sourceSelections }: StudioPanelProps) {
  const { t } = useTranslation()
  const access = useNotebookAccess(notebookId)
  const [tile, setTile] = useState<StudioTile | null>(null)
  const canEdit = !access || access.role !== 'ctenar'

  // The dialog preselects the sources included in the chat
  const defaultSourceIds = useMemo(
    () => sources.filter((source) => sourceSelections[source.id] !== 'off').map((source) => source.id),
    [sources, sourceSelections]
  )
  const sourceCount = sources.length

  const ready: { id: StudioTile; icon: LucideIcon; label: string }[] = [
    { id: 'report', icon: FileText, label: t('studio.tileReports') },
    { id: 'flashcards', icon: GalleryVerticalEnd, label: t('studio.kindFlashcards') },
    { id: 'quiz', icon: ListChecks, label: t('studio.kindQuiz') },
    { id: 'mindmap', icon: Network, label: t('studio.kindMindmap') },
    { id: 'presentation', icon: Presentation, label: t('studio.tilePresentation') },
    { id: 'infographic', icon: ImageIcon, label: t('studio.tileInfographic') },
  ]
  const planned: { icon: LucideIcon; label: string }[] = [
    { icon: Mic, label: t('studio.tilePodcast') },
  ]

  return (
    <>
      <div className="grid grid-cols-2 gap-2">
        {ready.map(({ id, icon: Icon, label }) => (
          <button
            key={id}
            type="button"
            disabled={!canEdit || sourceCount === 0}
            onClick={() => setTile(id)}
            title={!canEdit ? t('studio.readOnly') : sourceCount === 0 ? t('studio.noSources') : label}
            className={cn(
              'flex items-center gap-2 rounded-md border border-border bg-teal-tint px-3 py-2.5 text-left text-sm font-medium leading-tight text-foreground transition-colors',
              'hover:border-teal/50 disabled:cursor-not-allowed disabled:opacity-60'
            )}
          >
            <Icon className="h-4 w-4 shrink-0 text-teal" />
            <span>{label}</span>
          </button>
        ))}
        {planned.map(({ icon: Icon, label }) => (
          <div
            key={label}
            className="flex items-center gap-2 rounded-md border border-dashed border-border px-3 py-2 text-sm leading-tight text-muted-foreground"
            title={t('studio.planned')}
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span className="flex flex-col">
              <span>{label}</span>
              <span className="text-[10px] uppercase tracking-wide">{t('studio.plannedShort')}</span>
            </span>
          </div>
        ))}
      </div>
      {/* Remount per tile so every opening starts from the defaults */}
      <StudioGenerateDialog
        key={tile ?? 'closed'}
        tile={tile}
        onClose={() => setTile(null)}
        notebookId={notebookId}
        sources={sources}
        defaultSourceIds={defaultSourceIds}
      />
    </>
  )
}
