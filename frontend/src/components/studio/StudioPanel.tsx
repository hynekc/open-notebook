'use client'

import { useMemo, useState } from 'react'
import { FileText, GalleryVerticalEnd, Image as ImageIcon, Mic, Network, Presentation, type LucideIcon } from 'lucide-react'
import type { SourceListResponse } from '@/lib/types/api'
import type { ContextMode } from '@/lib/types/notebook-context'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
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

  const { sourceIds, sourceCount } = useMemo(() => {
    const included = sources.filter((source) => sourceSelections[source.id] !== 'off')
    return {
      // All included = let the server take every source
      sourceIds: included.length === sources.length ? undefined : included.map((source) => source.id),
      sourceCount: included.length,
    }
  }, [sources, sourceSelections])

  const ready: { id: StudioTile; icon: LucideIcon; label: string }[] = [
    { id: 'summary', icon: FileText, label: t('studio.tileSummary') },
    { id: 'flashcards', icon: GalleryVerticalEnd, label: t('studio.kindFlashcards') },
    { id: 'mindmap', icon: Network, label: t('studio.kindMindmap') },
  ]
  const planned: { icon: LucideIcon; label: string }[] = [
    { icon: Presentation, label: t('studio.tilePresentation') },
    { icon: Mic, label: t('studio.tilePodcast') },
    { icon: ImageIcon, label: t('studio.tileInfographic') },
  ]

  return (
    <Card className="flex-shrink-0">
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.13em] text-muted-foreground">
          <span aria-hidden className="h-3.5 w-[3px] rounded-full bg-teal" />
          {t('studio.title')}
        </CardTitle>
      </CardHeader>
      <CardContent className="grid grid-cols-2 gap-2">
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
      </CardContent>
      <StudioGenerateDialog
        tile={tile}
        onClose={() => setTile(null)}
        notebookId={notebookId}
        sourceIds={sourceIds}
        sourceCount={sourceCount}
      />
    </Card>
  )
}
