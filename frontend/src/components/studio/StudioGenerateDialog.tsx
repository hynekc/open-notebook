'use client'

import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ChevronDown, ChevronRight, ListTree, Loader2, Plus, Sparkles, Trash2 } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { studioApi, type OutlineSlide, type ReportSuggestion, type ReportTemplate } from '@/lib/api/studio'
import { useStartStudioJob } from '@/lib/hooks/use-studio'
import { useTranslation } from '@/lib/hooks/use-translation'
import { languages } from '@/lib/locales'
import { useOutputLanguageStore } from '@/lib/stores/output-language-store'
import {
  studioKindLabel,
  type DeckFormat,
  type DeckLength,
  type InfographicDetail,
  type InfographicOrientation,
  type InfographicStyle,
  type StudioDifficulty,
} from '@/lib/studio'
import type { SourceListResponse } from '@/lib/types/api'
import { cn } from '@/lib/utils'

/** What a Studio tile generates */
export type StudioTile = 'report' | 'flashcards' | 'quiz' | 'mindmap' | 'presentation' | 'infographic'

/** A slide of the outline while it is edited (points one per line) */
interface DraftSlide {
  title: string
  points: string
}

type CountLevel = 'less' | 'standard' | 'more'
const COUNTS: Record<'flashcards' | 'quiz', Record<CountLevel, number>> = {
  flashcards: { less: 10, standard: 20, more: 30 },
  quiz: { less: 5, standard: 10, more: 15 },
}
const AUTO_LANGUAGE = 'auto'

interface StudioGenerateDialogProps {
  tile: StudioTile | null
  onClose: () => void
  notebookId: string
  /** All sources of the notebook (offered in the dialog) */
  sources: SourceListResponse[]
  /** Sources preselected in the dialog (those included in the chat) */
  defaultSourceIds: string[]
}

/** A choice shown as a pressable chip */
function Choice({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        'rounded-md border px-3 py-1.5 text-sm transition-colors',
        active ? 'border-teal bg-teal-tint font-medium' : 'border-border hover:border-teal/50'
      )}
    >
      {children}
    </button>
  )
}

export function StudioGenerateDialog({
  tile,
  onClose,
  notebookId,
  sources,
  defaultSourceIds,
}: StudioGenerateDialogProps) {
  const { t, language: uiLanguage } = useTranslation()
  const startJob = useStartStudioJob(notebookId)
  const { outputLanguage, setOutputLanguage } = useOutputLanguageStore()
  const [selected, setSelected] = useState<Set<string>>(() => new Set(defaultSourceIds))
  const [showSources, setShowSources] = useState(false)
  const [template, setTemplate] = useState<ReportTemplate>('summary_brief')
  const [suggestion, setSuggestion] = useState<ReportSuggestion | null>(null)
  const [instructions, setInstructions] = useState('')
  const [countLevel, setCountLevel] = useState<CountLevel>('standard')
  const [difficulty, setDifficulty] = useState<StudioDifficulty>('medium')
  const [focus, setFocus] = useState('')
  // Presentation
  const [deckFormat, setDeckFormat] = useState<DeckFormat>('detailed')
  const [deckLength, setDeckLength] = useState<DeckLength>('default')
  const [reviewOutline, setReviewOutline] = useState(false)
  const [outline, setOutline] = useState<DraftSlide[] | null>(null)
  const [outlineLoading, setOutlineLoading] = useState(false)
  // Infographic
  const [orientation, setOrientation] = useState<InfographicOrientation>('landscape')
  const [visualStyle, setVisualStyle] = useState<InfographicStyle>('auto')
  const [detail, setDetail] = useState<InfographicDetail>('standard')

  // All selected = let the server take every source (also new ones)
  const sourceIds = useMemo(
    () => (selected.size === sources.length ? undefined : sources.filter((s) => selected.has(s.id)).map((s) => s.id)),
    [selected, sources]
  )
  const sourceKey = sourceIds ? [...sourceIds].sort().join(',') : 'all'

  const estimate = useQuery({
    queryKey: ['studio', 'estimate', notebookId, sourceKey],
    queryFn: () => studioApi.estimate(notebookId, { source_ids: sourceIds }),
    enabled: tile !== null && selected.size > 0,
    staleTime: 60 * 1000,
    retry: false,
  })
  // Report formats suited to these sources: the model reads them, so they come
  // later than the rest of the dialog (and are kept for an hour on the server)
  const suggestions = useQuery({
    queryKey: ['studio', 'report-suggestions', notebookId, sourceKey, uiLanguage],
    queryFn: () =>
      studioApi.reportSuggestions(notebookId, {
        source_ids: sourceIds,
        language: uiLanguage,
      }),
    enabled: tile === 'report' && selected.size > 0,
    staleTime: 60 * 60 * 1000,
    retry: false,
  })

  const close = () => {
    setFocus('')
    setInstructions('')
    onClose()
  }

  const visual = tile === 'presentation' || tile === 'infographic'
  const needsInstructions = tile === 'report' && template === 'custom' && !instructions.trim()
  const reviewedOutline = outline
    ?.map((slide) => ({
      title: slide.title.trim(),
      points: slide.points
        .split('\n')
        .map((point) => point.trim())
        .filter(Boolean),
    }))
    .filter((slide) => slide.title)
  const needsOutline = tile === 'presentation' && reviewOutline && !(reviewedOutline && reviewedOutline.length >= 2)
  const canStart = tile !== null && selected.size > 0 && !needsInstructions && !needsOutline && !outlineLoading

  // The outline reads the sources, so it takes as long as a short output
  const prepareOutline = async () => {
    if (selected.size === 0) return
    setOutlineLoading(true)
    try {
      const result = await studioApi.outline(notebookId, {
        source_ids: sourceIds,
        language: outputLanguage || undefined,
        deck_format: deckFormat,
        length: deckLength,
        description: instructions.trim() || undefined,
      })
      setOutline(
        result.slides.map((slide: OutlineSlide) => ({
          title: slide.title,
          points: slide.points.join('\n'),
        }))
      )
    } catch {
      toast.error(t('studio.outlineFailed'))
    } finally {
      setOutlineLoading(false)
    }
  }

  const editSlide = (index: number, change: Partial<DraftSlide>) =>
    setOutline((current) => current?.map((slide, i) => (i === index ? { ...slide, ...change } : slide)) ?? null)

  // Runs in the background; the Studio column shows its progress
  const start = () => {
    if (!tile || !canStart) return
    const counted = tile === 'flashcards' || tile === 'quiz'
    startJob({
      kind: tile,
      source_ids: sourceIds,
      focus: visual ? undefined : focus.trim() || undefined,
      count: counted ? COUNTS[tile][countLevel] : undefined,
      difficulty: counted ? difficulty : undefined,
      template: tile === 'report' ? template : undefined,
      template_title: tile === 'report' && template === 'suggested' ? suggestion?.title : undefined,
      instructions:
        tile === 'report'
          ? template === 'custom'
            ? instructions.trim()
            : template === 'suggested'
              ? suggestion?.instructions
              : undefined
          : visual
            ? instructions.trim() || undefined
            : undefined,
      language: outputLanguage || undefined,
      deck_format: tile === 'presentation' ? deckFormat : undefined,
      length: tile === 'presentation' ? deckLength : undefined,
      outline: tile === 'presentation' && reviewOutline ? reviewedOutline : undefined,
      orientation: tile === 'infographic' ? orientation : undefined,
      visual_style: tile === 'infographic' ? visualStyle : undefined,
      detail: tile === 'infographic' ? detail : undefined,
    })
    close()
  }

  const templates: {
    id: ReportTemplate
    title: string
    description: string
  }[] = [
    {
      id: 'summary_brief',
      title: t('studio.kindSummaryBrief'),
      description: t('studio.templateSummaryBriefDesc'),
    },
    {
      id: 'summary_detailed',
      title: t('studio.kindSummaryDetailed'),
      description: t('studio.templateSummaryDetailedDesc'),
    },
    {
      id: 'briefing',
      title: t('studio.templateBriefing'),
      description: t('studio.templateBriefingDesc'),
    },
    {
      id: 'study_guide',
      title: t('studio.templateStudyGuide'),
      description: t('studio.templateStudyGuideDesc'),
    },
    {
      id: 'blog',
      title: t('studio.templateBlog'),
      description: t('studio.templateBlogDesc'),
    },
    {
      id: 'custom',
      title: t('studio.templateCustom'),
      description: t('studio.templateCustomDesc'),
    },
  ]

  const seconds = estimate.data?.seconds
  const minutes = seconds ? Math.max(1, Math.round(seconds / 60)) : null

  return (
    <Dialog open={tile !== null} onOpenChange={(open) => !open && close()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-[640px]">
        <DialogHeader>
          <DialogTitle>{tile ? studioKindLabel(t, tile) : ''}</DialogTitle>
          <DialogDescription>{t('studio.dialogDesc')}</DialogDescription>
        </DialogHeader>

        <div className="space-y-5">
          {tile === 'report' && (
            <section className="space-y-2">
              <Label>{t('studio.templateLabel')}</Label>
              <div className="grid gap-2 sm:grid-cols-2">
                {templates.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    aria-pressed={template === item.id}
                    onClick={() => {
                      setTemplate(item.id)
                      setSuggestion(null)
                    }}
                    className={cn(
                      'rounded-md border px-3 py-2 text-left transition-colors',
                      template === item.id ? 'border-teal bg-teal-tint' : 'border-border hover:border-teal/50'
                    )}
                  >
                    <span className="block text-sm font-medium">{item.title}</span>
                    <span className="block text-xs text-muted-foreground">{item.description}</span>
                  </button>
                ))}
              </div>
              <p className="flex items-center gap-2 pt-1 text-xs font-medium text-muted-foreground">
                <Sparkles className="h-3.5 w-3.5 text-teal" />
                {t('studio.suggestedTemplates')}
              </p>
              {suggestions.isLoading ? (
                <p className="flex items-center gap-2 text-xs text-muted-foreground" role="status">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  {t('studio.suggestionsLoading')}
                </p>
              ) : suggestions.isError || !suggestions.data?.length ? (
                <p className="text-xs text-muted-foreground">{t('studio.suggestionsUnavailable')}</p>
              ) : (
                <div className="grid gap-2 sm:grid-cols-2">
                  {suggestions.data.map((item) => (
                    <button
                      key={item.title}
                      type="button"
                      aria-pressed={template === 'suggested' && suggestion?.title === item.title}
                      onClick={() => {
                        setTemplate('suggested')
                        setSuggestion(item)
                      }}
                      className={cn(
                        'rounded-md border px-3 py-2 text-left transition-colors',
                        template === 'suggested' && suggestion?.title === item.title
                          ? 'border-teal bg-teal-tint'
                          : 'border-border hover:border-teal/50'
                      )}
                    >
                      <span className="block text-sm font-medium">{item.title}</span>
                      <span className="block text-xs text-muted-foreground">{item.description}</span>
                    </button>
                  ))}
                </div>
              )}
              {template === 'custom' && (
                <div className="pt-1">
                  <Label htmlFor="studio-instructions" className="mb-2 block">
                    {t('studio.instructionsLabel')}
                  </Label>
                  <Textarea
                    id="studio-instructions"
                    value={instructions}
                    onChange={(event) => setInstructions(event.target.value)}
                    placeholder={t('studio.instructionsPlaceholder')}
                    rows={3}
                    maxLength={2000}
                  />
                </div>
              )}
            </section>
          )}

          {tile === 'presentation' && outline && (
            <section className="space-y-3">
              <div>
                <Label className="flex items-center gap-2">
                  <ListTree className="h-4 w-4 text-teal" />
                  {t('studio.outlineTitle')}
                </Label>
                <p className="mt-1 text-xs text-muted-foreground">{t('studio.outlineHint')}</p>
              </div>
              <ol className="space-y-2">
                {outline.map((slide, index) => (
                  <li key={index} className="rounded-md border p-2">
                    <div className="flex items-center gap-2">
                      <span className="w-6 shrink-0 text-right text-xs tabular-nums text-muted-foreground">
                        {index + 1}.
                      </span>
                      <Input
                        value={slide.title}
                        onChange={(event) => editSlide(index, { title: event.target.value })}
                        aria-label={t('studio.outlineSlideTitle', {
                          number: index + 1,
                        })}
                        maxLength={200}
                      />
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 shrink-0"
                        onClick={() => setOutline((current) => current?.filter((_, i) => i !== index) ?? null)}
                        aria-label={t('studio.outlineRemoveSlide', {
                          number: index + 1,
                        })}
                        title={t('studio.outlineRemoveSlide', {
                          number: index + 1,
                        })}
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </div>
                    <Textarea
                      value={slide.points}
                      onChange={(event) => editSlide(index, { points: event.target.value })}
                      aria-label={t('studio.outlineSlidePoints', {
                        number: index + 1,
                      })}
                      placeholder={t('studio.outlinePointsPlaceholder')}
                      className="mt-2 ml-8 w-[calc(100%-2rem)] text-sm"
                      rows={Math.min(6, Math.max(2, slide.points.split('\n').length))}
                    />
                  </li>
                ))}
              </ol>
              <Button
                variant="outline"
                size="sm"
                disabled={outline.length >= 30}
                onClick={() => setOutline((current) => [...(current ?? []), { title: '', points: '' }])}
              >
                <Plus className="mr-2 h-4 w-4" />
                {t('studio.outlineAddSlide')}
              </Button>
            </section>
          )}

          {tile === 'presentation' && !outline && (
            <>
              <section className="space-y-2">
                <Label>{t('studio.deckFormatLabel')}</Label>
                <div className="grid gap-2 sm:grid-cols-2">
                  {(['detailed', 'presenter'] as DeckFormat[]).map((format) => (
                    <button
                      key={format}
                      type="button"
                      aria-pressed={deckFormat === format}
                      onClick={() => setDeckFormat(format)}
                      className={cn(
                        'rounded-md border px-3 py-2 text-left transition-colors',
                        deckFormat === format ? 'border-teal bg-teal-tint' : 'border-border hover:border-teal/50'
                      )}
                    >
                      <span className="block text-sm font-medium">
                        {format === 'detailed' ? t('studio.deckDetailed') : t('studio.deckPresenter')}
                      </span>
                      <span className="block text-xs text-muted-foreground">
                        {format === 'detailed' ? t('studio.deckDetailedDesc') : t('studio.deckPresenterDesc')}
                      </span>
                    </button>
                  ))}
                </div>
              </section>
              <section className="space-y-2">
                <Label>{t('studio.deckLengthLabel')}</Label>
                <div className="flex flex-wrap gap-2">
                  {(['short', 'default'] as DeckLength[]).map((length) => (
                    <Choice key={length} active={deckLength === length} onClick={() => setDeckLength(length)}>
                      {length === 'short' ? t('studio.deckLengthShort') : t('studio.deckLengthDefault')}
                    </Choice>
                  ))}
                </div>
              </section>
            </>
          )}

          {tile === 'infographic' && (
            <>
              <section className="space-y-2">
                <Label>{t('studio.orientationLabel')}</Label>
                <div className="flex flex-wrap gap-2">
                  {(['landscape', 'portrait', 'square'] as InfographicOrientation[]).map((value) => (
                    <Choice key={value} active={orientation === value} onClick={() => setOrientation(value)}>
                      {value === 'landscape'
                        ? t('studio.orientationLandscape')
                        : value === 'portrait'
                          ? t('studio.orientationPortrait')
                          : t('studio.orientationSquare')}
                    </Choice>
                  ))}
                </div>
              </section>
              <section className="space-y-2">
                <Label>{t('studio.visualStyleLabel')}</Label>
                <div className="flex flex-wrap gap-2">
                  {(['auto', 'clean', 'bold', 'dark', 'pastel'] as InfographicStyle[]).map((value) => (
                    <Choice key={value} active={visualStyle === value} onClick={() => setVisualStyle(value)}>
                      {value === 'auto'
                        ? t('studio.styleAuto')
                        : value === 'clean'
                          ? t('studio.styleClean')
                          : value === 'bold'
                            ? t('studio.styleBold')
                            : value === 'dark'
                              ? t('studio.styleDark')
                              : t('studio.stylePastel')}
                    </Choice>
                  ))}
                </div>
              </section>
              <section className="space-y-2">
                <Label>{t('studio.detailLabel')}</Label>
                <div className="flex flex-wrap gap-2">
                  {(['brief', 'standard', 'detailed'] as InfographicDetail[]).map((value) => (
                    <Choice key={value} active={detail === value} onClick={() => setDetail(value)}>
                      {value === 'brief'
                        ? t('studio.detailBrief')
                        : value === 'standard'
                          ? t('studio.detailStandard')
                          : t('studio.detailDetailed')}
                    </Choice>
                  ))}
                </div>
              </section>
            </>
          )}

          {visual && !outline && (
            <section className="space-y-2">
              <Label htmlFor="studio-description">
                {tile === 'presentation' ? t('studio.deckDescriptionLabel') : t('studio.infographicDescriptionLabel')}
              </Label>
              <Textarea
                id="studio-description"
                value={instructions}
                onChange={(event) => setInstructions(event.target.value)}
                placeholder={
                  tile === 'presentation'
                    ? t('studio.deckDescriptionPlaceholder')
                    : t('studio.infographicDescriptionPlaceholder')
                }
                rows={3}
                maxLength={2000}
              />
            </section>
          )}

          {tile === 'presentation' && !outline && (
            <label className="flex cursor-pointer items-start gap-2 text-sm">
              <Checkbox
                checked={reviewOutline}
                onCheckedChange={(checked) => setReviewOutline(checked === true)}
                className="mt-0.5"
              />
              <span>
                <span className="block font-medium">{t('studio.reviewOutline')}</span>
                <span className="block text-xs text-muted-foreground">{t('studio.reviewOutlineHint')}</span>
              </span>
            </label>
          )}

          {(tile === 'flashcards' || tile === 'quiz') && (
            <div className="grid gap-4 sm:grid-cols-2">
              <section className="space-y-2">
                <Label>{tile === 'quiz' ? t('studio.questionCountLabel') : t('studio.cardCountLabel')}</Label>
                <div className="flex flex-wrap gap-2">
                  {(['less', 'standard', 'more'] as CountLevel[]).map((level) => (
                    <Choice key={level} active={countLevel === level} onClick={() => setCountLevel(level)}>
                      {level === 'less'
                        ? t('studio.countLess')
                        : level === 'standard'
                          ? t('studio.countStandard')
                          : t('studio.countMore')}
                      <span className="ml-1 text-xs text-muted-foreground">{COUNTS[tile][level]}</span>
                    </Choice>
                  ))}
                </div>
              </section>
              <section className="space-y-2">
                <Label>{t('studio.difficultyLabel')}</Label>
                <div className="flex flex-wrap gap-2">
                  {(['easy', 'medium', 'hard'] as StudioDifficulty[]).map((level) => (
                    <Choice key={level} active={difficulty === level} onClick={() => setDifficulty(level)}>
                      {level === 'easy'
                        ? t('studio.difficultyEasy')
                        : level === 'medium'
                          ? t('studio.difficultyMedium')
                          : t('studio.difficultyHard')}
                    </Choice>
                  ))}
                </div>
              </section>
            </div>
          )}

          {!outline && (
            <div className="grid gap-4 sm:grid-cols-2">
              <section className="space-y-2">
                <Label htmlFor="studio-language">{t('studio.languageLabel')}</Label>
                <Select
                  value={outputLanguage || AUTO_LANGUAGE}
                  onValueChange={(value) => setOutputLanguage(value === AUTO_LANGUAGE ? '' : value)}
                >
                  <SelectTrigger id="studio-language">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value={AUTO_LANGUAGE}>{t('studio.languageAuto')}</SelectItem>
                    {languages.map((item) => (
                      <SelectItem key={item.code} value={item.code}>
                        {item.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </section>
              <section className="space-y-2">
                <Label>{t('studio.sourcesLabel')}</Label>
                <button
                  type="button"
                  onClick={() => setShowSources((value) => !value)}
                  aria-expanded={showSources}
                  className="flex h-9 w-full items-center justify-between rounded-md border border-input px-3 text-sm"
                >
                  {t('studio.sourcesSelected', {
                    selected: selected.size,
                    total: sources.length,
                  })}
                  {showSources ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                </button>
              </section>
            </div>
          )}
          {showSources && !outline && (
            <section className="rounded-md border p-2">
              <div className="mb-1 flex gap-2 px-1">
                <Button variant="ghost" size="sm" onClick={() => setSelected(new Set(sources.map((s) => s.id)))}>
                  {t('studio.selectAll')}
                </Button>
                <Button variant="ghost" size="sm" onClick={() => setSelected(new Set())}>
                  {t('studio.selectNone')}
                </Button>
              </div>
              <ul className="max-h-48 space-y-0.5 overflow-y-auto">
                {sources.map((source) => (
                  <li key={source.id}>
                    <label className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 text-sm hover:bg-accent/50">
                      <Checkbox
                        checked={selected.has(source.id)}
                        onCheckedChange={(checked) =>
                          setSelected((current) => {
                            const next = new Set(current)
                            if (checked) next.add(source.id)
                            else next.delete(source.id)
                            return next
                          })
                        }
                      />
                      <span className="truncate">{source.title || t('sources.untitledSource')}</span>
                    </label>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {!visual && (
            <section className="space-y-2">
              <Label htmlFor="studio-focus">{t('studio.focusLabel')}</Label>
              <Textarea
                id="studio-focus"
                value={focus}
                onChange={(event) => setFocus(event.target.value)}
                placeholder={t('studio.focusPlaceholder')}
                rows={2}
                maxLength={1000}
              />
            </section>
          )}

          {outlineLoading && (
            <p className="flex items-center gap-2 text-sm" role="status">
              <Loader2 className="h-4 w-4 animate-spin text-teal" />
              {t('studio.outlineLoading')}
            </p>
          )}
          <p className="text-xs text-muted-foreground">
            {minutes && estimate.data
              ? t('studio.estimate', {
                  minutes,
                  chars: estimate.data.input_chars.toLocaleString(uiLanguage),
                })
              : null}{' '}
            {t('studio.backgroundHint')}
          </p>
        </div>

        <DialogFooter>
          {outline ? (
            <Button variant="outline" onClick={() => setOutline(null)}>
              {t('studio.outlineBack')}
            </Button>
          ) : (
            <Button variant="outline" onClick={close}>
              {t('common.cancel')}
            </Button>
          )}
          {tile === 'presentation' && reviewOutline && !outline ? (
            <Button onClick={() => void prepareOutline()} disabled={outlineLoading || selected.size === 0}>
              {outlineLoading ? (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <ListTree className="mr-2 h-4 w-4" />
              )}
              {t('studio.prepareOutline')}
            </Button>
          ) : (
            <Button onClick={start} disabled={!canStart}>
              <Sparkles className="mr-2 h-4 w-4" />
              {t('notebooks.generateButton')}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
