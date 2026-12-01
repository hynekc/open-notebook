'use client'

import { useEffect, useState } from 'react'
import { Loader2 } from 'lucide-react'
import type { NoteGenerationStage } from '@/lib/types/api'
import { useNoteGenerationProgress } from '@/lib/hooks/use-notes'
import { useTranslation } from '@/lib/hooks/use-translation'
import type { StudioJob } from '@/lib/stores/studio-jobs-store'
import { studioKindLabel } from '@/lib/studio'

function formatDuration(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds))
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}

/** A Studio output still being generated: its kind, current stage and time. */
export function StudioJobRow({ job }: { job: StudioJob }) {
  const { t } = useTranslation()
  const { data: progress } = useNoteGenerationProgress(job.id)
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])

  // Literal keys, so the unused-key check sees them
  const stageLabel: Partial<Record<NoteGenerationStage, string>> = {
    sources: t('notebooks.generateProgressStage.sources'),
    selecting: t('notebooks.generateProgressStage.selecting'),
    writing: t('notebooks.generateProgressStage.writing'),
    title: t('notebooks.generateProgressStage.title'),
    saving: t('notebooks.generateProgressStage.saving'),
  }
  const stage = progress ? stageLabel[progress.stage] : undefined

  return (
    <li className="flex items-center gap-3 rounded-md bg-teal-tint/60 px-2 py-2" role="status" aria-live="polite">
      <Loader2 className="h-5 w-5 shrink-0 animate-spin text-teal" aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm">
          {t('studio.generating')}: {studioKindLabel(t, job.kind)}
        </p>
        <p className="truncate text-xs text-muted-foreground">
          {[stage, formatDuration((now - job.startedAt) / 1000)].filter(Boolean).join(' · ')}
        </p>
      </div>
    </li>
  )
}
