'use client'

import { useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import {
  Check,
  ChevronRight,
  Download,
  Info,
  Maximize2,
  Pencil,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  X,
} from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import { QUERY_KEYS } from '@/lib/api/query-client'
import { notesApi } from '@/lib/api/notes'
import { studioApi } from '@/lib/api/studio'
import { useNote, useUpdateNote } from '@/lib/hooks/use-notes'
import { useTranslation } from '@/lib/hooks/use-translation'
import { languages } from '@/lib/locales'
import {
  noteStudioKind,
  studioCsv,
  studioKindLabel,
  studioMeta,
  withStudioMeta,
  type StudioMeta,
} from '@/lib/studio'
import type { NoteResponse } from '@/lib/types/api'
import { downloadBlob, fileNameFrom } from '@/lib/utils/download'
import { cn } from '@/lib/utils'
import { svgMarkup, svgToPng } from './InfographicViewer'
import { printSlides } from './SlidesViewer'
import { StudioOutputBody } from './StudioOutputBody'
import { StudioViewerDialog } from './StudioViewerDialog'

/** Name of the report template an output was made with (literal keys) */
export function reportTemplateLabel(t: (key: string) => string, meta: StudioMeta | null): string | null {
  switch (meta?.template) {
    case 'summary_brief':
      return t('studio.kindSummaryBrief')
    case 'summary_detailed':
      return t('studio.kindSummaryDetailed')
    case 'briefing':
      return t('studio.templateBriefing')
    case 'study_guide':
      return t('studio.templateStudyGuide')
    case 'blog':
      return t('studio.templateBlog')
    case 'custom':
      return t('studio.templateCustom')
    case 'suggested':
      return meta.template_title ?? null
    default:
      return null
  }
}

interface StudioOutputViewProps {
  note: NoteResponse
  onClose: () => void
  onDelete: (noteId: string) => void
}

/**
 * A Studio output opened in the Studio column (like NotebookLM): the output
 * with its actions, how it was made, and a rating.
 */
export function StudioOutputView({ note, onClose, onDelete }: StudioOutputViewProps) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { data: full, isLoading } = useNote(note.id)
  const updateNote = useUpdateNote()
  const [renaming, setRenaming] = useState(false)
  const [title, setTitle] = useState(note.title ?? '')
  const [showMeta, setShowMeta] = useState(false)
  const [fullscreen, setFullscreen] = useState(false)
  const [savingFeedback, setSavingFeedback] = useState(false)
  const body = useRef<HTMLDivElement>(null)

  const content = full?.content ?? note.content
  const shown = full ?? note
  const kind = noteStudioKind({ ...note, content })
  const meta = studioMeta(content)
  const kindLabel = kind ? studioKindLabel(t, kind) : ''
  const template = kind === 'report' ? reportTemplateLabel(t, meta) : null
  const csv = kind ? studioCsv(kind, content) : null

  const rename = async () => {
    const value = title.trim()
    if (!value || value === shown.title) {
      setRenaming(false)
      return
    }
    await updateNote.mutateAsync({ id: note.id, data: { title: value } })
    setRenaming(false)
  }

  const download = async (format: 'docx' | 'md' | 'csv' | 'pptx' | 'pdf' | 'png' | 'svg') => {
    try {
      if (format === 'pdf') {
        if (!printSlides(shown.title || kindLabel, body.current)) toast.error(t('studio.downloadFailed'))
        return
      }
      if (format === 'png' || format === 'svg') {
        const svg = body.current?.querySelector<SVGSVGElement>('svg[data-infographic]')
        if (!svg) throw new Error('no infographic')
        const blob =
          format === 'png' ? await svgToPng(svg) : new Blob([svgMarkup(svg)], { type: 'image/svg+xml;charset=utf-8' })
        downloadBlob(blob, fileNameFrom(shown.title, format))
        return
      }
      if (format === 'csv') {
        if (csv) downloadBlob(new Blob([csv], { type: 'text/csv;charset=utf-8' }), fileNameFrom(shown.title, 'csv'))
        return
      }
      downloadBlob(await studioApi.exportNote(note.id, format), fileNameFrom(shown.title, format))
    } catch {
      toast.error(t('studio.downloadFailed'))
    }
  }

  const rate = async (feedback: 'good' | 'bad') => {
    if (!content) return
    const next = withStudioMeta(content, { feedback: meta?.feedback === feedback ? null : feedback })
    if (!next) return
    setSavingFeedback(true)
    try {
      await notesApi.update(note.id, { content: next })
      await queryClient.invalidateQueries({ queryKey: QUERY_KEYS.note(note.id) })
      toast.success(t('studio.feedbackThanks'))
    } catch {
      toast.error(t('studio.feedbackFailed'))
    } finally {
      setSavingFeedback(false)
    }
  }

  const languageName = meta?.language ? languages.find((l) => l.code === meta.language)?.label : null

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex flex-shrink-0 items-center gap-1 text-xs text-muted-foreground">
        <button type="button" onClick={onClose} className="hover:text-foreground hover:underline">
          {t('studio.title')}
        </button>
        <ChevronRight className="h-3 w-3" />
        <span>{kindLabel}</span>
      </div>

      <div className="mt-2 flex flex-shrink-0 items-start gap-1">
        {renaming ? (
          <form
            className="flex flex-1 items-center gap-1"
            onSubmit={(event) => {
              event.preventDefault()
              void rename()
            }}
          >
            <Input
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              aria-label={t('studio.rename')}
              autoFocus
              maxLength={200}
            />
            <Button type="submit" size="icon" variant="ghost" aria-label={t('common.save')} disabled={updateNote.isPending}>
              <Check className="h-4 w-4" />
            </Button>
          </form>
        ) : (
          <h3 className="flex-1 text-base font-medium leading-snug">{shown.title || kindLabel}</h3>
        )}
        {!renaming && (
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8"
            onClick={() => {
              setTitle(shown.title ?? '')
              setRenaming(true)
            }}
            aria-label={t('studio.rename')}
            title={t('studio.rename')}
          >
            <Pencil className="h-4 w-4" />
          </Button>
        )}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" className="h-8 w-8" aria-label={t('studio.download')} title={t('studio.download')}>
              <Download className="h-4 w-4" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            {kind === 'presentation' && (
              <>
                <DropdownMenuItem onClick={() => void download('pptx')}>{t('studio.downloadPptx')}</DropdownMenuItem>
                <DropdownMenuItem onClick={() => void download('pdf')}>{t('studio.downloadPdf')}</DropdownMenuItem>
              </>
            )}
            {kind === 'infographic' && (
              <>
                <DropdownMenuItem onClick={() => void download('png')}>{t('studio.downloadPng')}</DropdownMenuItem>
                <DropdownMenuItem onClick={() => void download('svg')}>{t('studio.downloadSvg')}</DropdownMenuItem>
              </>
            )}
            <DropdownMenuItem onClick={() => void download('docx')}>{t('studio.downloadDocx')}</DropdownMenuItem>
            <DropdownMenuItem onClick={() => void download('md')}>{t('studio.downloadMarkdown')}</DropdownMenuItem>
            {csv && <DropdownMenuItem onClick={() => void download('csv')}>{t('studio.downloadCsv')}</DropdownMenuItem>}
          </DropdownMenuContent>
        </DropdownMenu>
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8"
          onClick={() => setFullscreen(true)}
          aria-label={t('studio.fullscreen')}
          title={t('studio.fullscreen')}
        >
          <Maximize2 className="h-4 w-4" />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8"
          onClick={() => onDelete(note.id)}
          aria-label={t('common.delete')}
          title={t('common.delete')}
        >
          <Trash2 className="h-4 w-4" />
        </Button>
        <Button variant="ghost" size="icon" className="h-8 w-8" onClick={onClose} aria-label={t('common.close')} title={t('common.close')}>
          <X className="h-4 w-4" />
        </Button>
      </div>

      <button
        type="button"
        onClick={() => setShowMeta((value) => !value)}
        aria-expanded={showMeta}
        className="mt-1 flex w-fit flex-shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs text-muted-foreground hover:text-foreground"
      >
        <Info className="h-3.5 w-3.5" />
        {meta?.sources?.length
          ? t('studio.showPromptAndSources', { count: meta.sources.length })
          : t('studio.showPrompt')}
      </button>
      {showMeta && (
        <div className="mt-2 flex-shrink-0 space-y-1.5 rounded-md border bg-muted/40 p-3 text-xs">
          {!meta ? (
            <p className="text-muted-foreground">{t('studio.noMeta')}</p>
          ) : (
            <>
              {template && (
                <p>
                  <span className="font-medium">{t('studio.templateLabel')}:</span> {template}
                </p>
              )}
              {meta.instructions && (
                <p>
                  <span className="font-medium">{t('studio.instructionsLabel')}:</span> {meta.instructions}
                </p>
              )}
              {meta.focus && (
                <p>
                  <span className="font-medium">{t('studio.metaFocus')}:</span> {meta.focus}
                </p>
              )}
              <p>
                <span className="font-medium">{t('studio.languageLabel')}:</span> {languageName ?? t('studio.languageAuto')}
              </p>
              {meta.count && (
                <p>
                  <span className="font-medium">{t('studio.countAndDifficulty')}:</span> {meta.count}
                  {meta.difficulty &&
                    ` · ${
                      meta.difficulty === 'easy'
                        ? t('studio.difficultyEasy')
                        : meta.difficulty === 'medium'
                          ? t('studio.difficultyMedium')
                          : t('studio.difficultyHard')
                    }`}
                </p>
              )}
              {meta.deck_format && (
                <p>
                  <span className="font-medium">{t('studio.metaSettings')}:</span>{' '}
                  {[
                    meta.deck_format === 'presenter' ? t('studio.deckPresenter') : t('studio.deckDetailed'),
                    meta.length === 'short' ? t('studio.deckLengthShort') : t('studio.deckLengthDefault'),
                    meta.outline_reviewed ? t('studio.metaOutlineReviewed') : null,
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
              )}
              {meta.orientation && (
                <p>
                  <span className="font-medium">{t('studio.metaSettings')}:</span>{' '}
                  {[
                    meta.orientation === 'portrait'
                      ? t('studio.orientationPortrait')
                      : meta.orientation === 'square'
                        ? t('studio.orientationSquare')
                        : t('studio.orientationLandscape'),
                    meta.visual_style === 'clean'
                      ? t('studio.styleClean')
                      : meta.visual_style === 'bold'
                        ? t('studio.styleBold')
                        : meta.visual_style === 'dark'
                          ? t('studio.styleDark')
                          : meta.visual_style === 'pastel'
                            ? t('studio.stylePastel')
                            : t('studio.styleAuto'),
                    meta.detail === 'brief'
                      ? t('studio.detailBrief')
                      : meta.detail === 'detailed'
                        ? t('studio.detailDetailed')
                        : t('studio.detailStandard'),
                  ].join(' · ')}
                </p>
              )}
              {meta.sources && meta.sources.length > 0 && (
                <div>
                  <p className="font-medium">{t('studio.sourcesLabel')}:</p>
                  <ul className="mt-1 list-disc space-y-0.5 pl-5">
                    {meta.sources.map((source) => (
                      <li key={source.id}>{source.title || t('sources.untitledSource')}</li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </div>
      )}

      <div ref={body} className="mt-3 min-h-0 flex-1 overflow-y-auto pr-1">
        {isLoading && !content ? (
          <div className="flex justify-center py-10">
            <LoadingSpinner />
          </div>
        ) : (
          <StudioOutputBody note={shown} content={content} />
        )}
      </div>

      <div className="mt-2 flex flex-shrink-0 items-center gap-2 border-t pt-2">
        <Button
          variant="ghost"
          size="sm"
          disabled={savingFeedback || !meta}
          onClick={() => void rate('good')}
          aria-pressed={meta?.feedback === 'good'}
          className={cn(meta?.feedback === 'good' && 'text-teal')}
        >
          <ThumbsUp className="mr-2 h-4 w-4" />
          {t('studio.feedbackGood')}
        </Button>
        <Button
          variant="ghost"
          size="sm"
          disabled={savingFeedback || !meta}
          onClick={() => void rate('bad')}
          aria-pressed={meta?.feedback === 'bad'}
          className={cn(meta?.feedback === 'bad' && 'text-warn')}
        >
          <ThumbsDown className="mr-2 h-4 w-4" />
          {t('studio.feedbackBad')}
        </Button>
      </div>

      <StudioViewerDialog note={full ?? note} open={fullscreen} onOpenChange={setFullscreen} />
    </div>
  )
}
