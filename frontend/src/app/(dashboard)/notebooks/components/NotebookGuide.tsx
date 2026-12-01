'use client'

import { useEffect, useRef, useState } from 'react'
import { MessageCircleQuestion, RefreshCw, Sparkles } from 'lucide-react'
import type { SourceListResponse } from '@/lib/types/api'
import { Button } from '@/components/ui/button'
import { MarkdownRenderer } from '@/components/ui/markdown-renderer'
import { useNotebook, useUpdateNotebook } from '@/lib/hooks/use-notebooks'
import { useGenerateNotebookGuide, useNotebookGuide } from '@/lib/hooks/use-notebook-guide'
import { useNoteGenerationProgress } from '@/lib/hooks/use-notes'
import { useNotebookAccess } from '@/lib/hooks/use-sharing'
import { useTranslation } from '@/lib/hooks/use-translation'
import { formatDate } from '@/lib/utils/date-locale'
import { GenerateNoteProgress } from './GenerateNoteProgress'

const GUIDE_STAGES = ['sources', 'selecting', 'writing'] as const

function newProgressId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return `p-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
}

interface NotebookGuideProps {
  notebookId: string
  sources: SourceListResponse[]
  /** Asks the question in the notebook chat */
  onAsk: (question: string) => void
}

/**
 * Notebook guide shown in the empty chat, like in NotebookLM: a summary of the
 * sources, a suggested notebook title and questions to ask. Generated
 * automatically once the notebook has sources; a notebook created without a
 * name gets the suggested title.
 */
export function NotebookGuide({ notebookId, sources, onAsk }: NotebookGuideProps) {
  const { t, language } = useTranslation()
  const { data: notebook } = useNotebook(notebookId)
  const { data: guide, isLoading, isError } = useNotebookGuide(notebookId)
  const generate = useGenerateNotebookGuide(notebookId)
  const updateNotebook = useUpdateNotebook()
  const access = useNotebookAccess(notebookId)
  const [run, setRun] = useState<{ id: string; startedAt: number } | null>(null)
  const { data: progress, isError: progressUnavailable } = useNoteGenerationProgress(run?.id ?? null)
  const autoStarted = useRef(false)

  // Readers of a shared notebook may read the guide but not (re)generate it
  const canEdit = !access || access.role !== 'ctenar'
  const untitled = notebook?.name === t('notebooks.untitledNotebook')
  // Sources still being processed have no text yet
  const sourcesWithText = sources.filter(
    (s) => s.status !== 'running' && s.status !== 'queued' && s.status !== 'new'
  ).length

  const start = (applyTitle: boolean) => {
    const progressId = newProgressId()
    setRun({ id: progressId, startedAt: Date.now() })
    generate.mutate(
      { apply_title: applyTitle, progress_id: progressId },
      { onSettled: () => setRun(null) }
    )
  }

  // First guide: generate on its own as soon as the notebook has sources
  useEffect(() => {
    if (autoStarted.current || isLoading || isError || guide || !notebook) return
    if (!canEdit || sourcesWithText === 0 || generate.isPending) return
    autoStarted.current = true
    // Started outside the effect body (no synchronous setState in an effect)
    const timer = setTimeout(() => start(untitled), 0)
    return () => {
      clearTimeout(timer)
      autoStarted.current = false
    }
    // start() is stable enough for a one-shot trigger
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isLoading, isError, guide, notebook, canEdit, sourcesWithText, untitled, generate.isPending])

  // Top of the chat, like in NotebookLM: mark, notebook name, sources and date
  const header = notebook ? (
    <header className="space-y-2 pt-2">
      <span className="flex items-center gap-[3px]" aria-hidden="true">
        <span className="size-[11px] rounded-[3px] bg-fern" />
        <span className="size-[11px] rounded-[3px] bg-gold" />
        <span className="size-[11px] rounded-[3px] bg-teal" />
      </span>
      <h2 className="font-display text-2xl font-semibold leading-tight text-foreground">{notebook.name}</h2>
      <p className="text-xs text-muted-foreground">
        {t('notebooks.guideMeta', { count: sources.length, date: formatDate(notebook.created, language) })}
      </p>
    </header>
  ) : null

  if (generate.isPending && run) {
    return (
      <div className="space-y-4 py-2">
        {header}
        <GenerateNoteProgress
          progress={progress}
          startedAt={run.startedAt}
          unavailable={progressUnavailable && !progress}
          stages={[...GUIDE_STAGES]}
          title={t('notebooks.guideGenerating')}
        />
      </div>
    )
  }

  if (!guide) {
    return (
      <div className="space-y-4 py-2">
        {header}
      <div className="text-center text-muted-foreground py-6">
        <Sparkles className="h-10 w-10 mx-auto mb-4 opacity-50" />
        <p className="text-sm">
          {sourcesWithText === 0 ? t('notebooks.guideNoSources') : t('chat.startConversationNotebook')}
        </p>
        {sourcesWithText > 0 && canEdit && (
          <Button variant="outline" size="sm" className="mt-4" onClick={() => start(untitled)}>
            <Sparkles className="h-4 w-4 mr-2" />
            {t('notebooks.guideGenerate')}
          </Button>
        )}
      </div>
      </div>
    )
  }

  const stale = guide.source_count !== sources.length
  const showTitle =
    canEdit && !!guide.suggested_title && !!notebook && guide.suggested_title !== notebook.name

  return (
    <section className="space-y-4 py-2" aria-label={t('notebooks.guideTitle')}>
      {header}
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-sm font-semibold">{t('notebooks.guideTitle')}</h3>
        {canEdit && (
          <Button
            variant="ghost"
            size="sm"
            className="h-7 px-2 text-xs"
            onClick={() => start(false)}
            title={t('notebooks.guideRefresh')}
          >
            <RefreshCw className="h-3.5 w-3.5 mr-1" />
            {t('notebooks.guideRefresh')}
          </Button>
        )}
      </div>

      <div className="text-sm leading-relaxed">
        <MarkdownRenderer>{guide.summary}</MarkdownRenderer>
      </div>

      {stale && canEdit && (
        <p className="text-xs text-muted-foreground">{t('notebooks.guideStale')}</p>
      )}

      {showTitle && (
        <div className="flex flex-wrap items-center gap-2 rounded-md border border-border p-2 text-sm">
          <span className="text-muted-foreground">{t('notebooks.guideSuggestedTitle')}</span>
          <span className="font-medium">{guide.suggested_title}</span>
          <Button
            variant="outline"
            size="sm"
            className="ml-auto h-7 text-xs"
            disabled={updateNotebook.isPending}
            onClick={() => updateNotebook.mutate({ id: notebookId, data: { name: guide.suggested_title } })}
          >
            {t('notebooks.guideUseTitle')}
          </Button>
        </div>
      )}

      {guide.questions.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            {t('notebooks.guideQuestions')}
          </p>
          <ul className="space-y-1.5">
            {guide.questions.map((question) => (
              <li key={question}>
                <button
                  type="button"
                  className="flex w-full items-start gap-2 rounded-md border border-border px-3 py-2 text-left text-sm hover:bg-muted"
                  onClick={() => onAsk(question)}
                >
                  <MessageCircleQuestion className="mt-0.5 h-4 w-4 shrink-0 text-teal" />
                  <span>{question}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
