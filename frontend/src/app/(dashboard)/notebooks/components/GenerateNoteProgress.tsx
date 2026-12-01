'use client'

import { useEffect, useState } from 'react'
import { Check, Circle, Loader2 } from 'lucide-react'
import type { NoteGenerationProgress, NoteGenerationStage } from '@/lib/types/api'
import { useTranslation } from '@/lib/hooks/use-translation'
import { cn } from '@/lib/utils'

const STAGES: NoteGenerationStage[] = ['sources', 'selecting', 'writing', 'title', 'saving']

function formatDuration(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds))
  const minutes = Math.floor(total / 60)
  return `${minutes}:${String(total % 60).padStart(2, '0')}`
}

interface GenerateNoteProgressProps {
  /** Stage reported by the server; undefined until the first answer arrives */
  progress?: NoteGenerationProgress
  /** When the request was sent (Date.now()), for the overall timer */
  startedAt: number
  /** The server does not report stages (older API): show only the timer */
  unavailable?: boolean
  /** Stages to list (default: the note generation stages) */
  stages?: NoteGenerationStage[]
  /** Heading of the status bar (default: note generation) */
  title?: string
}

/**
 * Status bar of a running note generation: the stages with the current one
 * highlighted, how long it has been running and a bar of the progress.
 */
export function GenerateNoteProgress({
  progress,
  startedAt,
  unavailable = false,
  stages: stageList = STAGES,
  title,
}: GenerateNoteProgressProps) {
  const { t, language } = useTranslation()
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])

  const elapsed = (now - startedAt) / 1000

  if (unavailable) {
    return (
      <p className="flex items-center gap-2 text-sm text-teal" role="status">
        <Loader2 className="h-4 w-4 animate-spin" />
        {t('notebooks.generating')}
        <span className="tabular-nums text-muted-foreground">{formatDuration(elapsed)}</span>
      </p>
    )
  }
  // "selecting" only happens when the sources are over the limit
  const stages = stageList.filter((stage) => stage !== 'selecting' || progress?.shortened)
  const current = progress && progress.stage !== 'error' ? progress.stage : 'sources'
  const currentIndex = current === 'done' ? stages.length : Math.max(0, stages.indexOf(current))
  // The current stage counts as half done, so the bar moves when it starts
  const percent = Math.min(100, Math.round(((currentIndex + 0.5) / stages.length) * 100))

  // Literal keys, so the unused-key check sees them
  const stageLabel: Record<NoteGenerationStage, string> = {
    sources: t('notebooks.generateProgressStage.sources'),
    selecting: t('notebooks.generateProgressStage.selecting'),
    writing: t('notebooks.generateProgressStage.writing'),
    title: t('notebooks.generateProgressStage.title'),
    saving: t('notebooks.generateProgressStage.saving'),
    done: '',
    error: '',
  }

  const detail = (stage: NoteGenerationStage): string | null => {
    if (stage === 'sources' && progress?.source_count) {
      return t('notebooks.generateProgressSourcesDetail', { count: progress.source_count })
    }
    if (stage === 'selecting' && progress?.shortened) {
      return t(
        progress.shortened === 'relevant'
          ? 'notebooks.generateProgressSelectingRelevant'
          : 'notebooks.generateProgressSelectingFair'
      )
    }
    if (stage === 'writing' && progress?.input_chars) {
      return t('notebooks.generateProgressWritingDetail', {
        chars: progress.input_chars.toLocaleString(language),
      })
    }
    return null
  }

  return (
    <div className="space-y-2 rounded-md border border-border p-3" role="status" aria-live="polite">
      <div className="flex items-center justify-between text-sm">
        <span className="font-medium">{title ?? t('notebooks.generateProgressTitle')}</span>
        <span className="tabular-nums text-muted-foreground">{formatDuration(elapsed)}</span>
      </div>
      <div
        className="h-1.5 w-full overflow-hidden rounded-full bg-muted"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
      >
        <div className="h-full rounded-full bg-teal transition-all duration-500" style={{ width: `${percent}%` }} />
      </div>
      <ol className="space-y-1 text-sm">
        {stages.map((stage, index) => {
          const done = index < currentIndex
          const active = index === currentIndex
          const text = detail(stage)
          return (
            <li
              key={stage}
              className={cn('flex items-start gap-2', !done && !active && 'text-muted-foreground')}
              aria-current={active ? 'step' : undefined}
            >
              {done ? (
                <Check className="mt-0.5 h-4 w-4 shrink-0 text-teal" />
              ) : active ? (
                <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin text-teal" />
              ) : (
                <Circle className="mt-0.5 h-4 w-4 shrink-0" />
              )}
              <span className="flex-1">
                {stageLabel[stage]}
                {text && (done || active) && <span className="text-muted-foreground"> · {text}</span>}
              </span>
              {active && progress && (
                <span className="tabular-nums text-muted-foreground">
                  {formatDuration(progress.stage_elapsed_seconds)}
                </span>
              )}
            </li>
          )
        })}
      </ol>
      {current === 'writing' && (
        <p className="text-xs text-muted-foreground">{t('notebooks.generateProgressWritingHint')}</p>
      )}
    </div>
  )
}
