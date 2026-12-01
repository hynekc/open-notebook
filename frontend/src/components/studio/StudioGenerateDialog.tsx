'use client'

import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ChevronDown, ChevronRight, Loader2, Sparkles } from 'lucide-react'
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
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { studioApi, type ReportSuggestion, type ReportTemplate } from '@/lib/api/studio'
import { useStartStudioJob } from '@/lib/hooks/use-studio'
import { useTranslation } from '@/lib/hooks/use-translation'
import { languages } from '@/lib/locales'
import { useOutputLanguageStore } from '@/lib/stores/output-language-store'
import { studioKindLabel, type StudioDifficulty } from '@/lib/studio'
import type { SourceListResponse } from '@/lib/types/api'
import { cn } from '@/lib/utils'

/** What a Studio tile generates */
export type StudioTile = 'report' | 'flashcards' | 'quiz' | 'mindmap'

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
    queryFn: () => studioApi.reportSuggestions(notebookId, { source_ids: sourceIds, language: uiLanguage }),
    enabled: tile === 'report' && selected.size > 0,
    staleTime: 60 * 60 * 1000,
    retry: false,
  })

  const close = () => {
    setFocus('')
    setInstructions('')
    onClose()
  }

  const needsInstructions = tile === 'report' && template === 'custom' && !instructions.trim()
  const canStart = tile !== null && selected.size > 0 && !needsInstructions

  // Runs in the background; the Studio column shows its progress
  const start = () => {
    if (!tile || !canStart) return
    const counted = tile === 'flashcards' || tile === 'quiz'
    startJob({
      kind: tile,
      source_ids: sourceIds,
      focus: focus.trim() || undefined,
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
          : undefined,
      language: outputLanguage || undefined,
    })
    close()
  }

  const templates: { id: ReportTemplate; title: string; description: string }[] = [
    { id: 'summary_brief', title: t('studio.kindSummaryBrief'), description: t('studio.templateSummaryBriefDesc') },
    { id: 'summary_detailed', title: t('studio.kindSummaryDetailed'), description: t('studio.templateSummaryDetailedDesc') },
    { id: 'briefing', title: t('studio.templateBriefing'), description: t('studio.templateBriefingDesc') },
    { id: 'study_guide', title: t('studio.templateStudyGuide'), description: t('studio.templateStudyGuideDesc') },
    { id: 'blog', title: t('studio.templateBlog'), description: t('studio.templateBlogDesc') },
    { id: 'custom', title: t('studio.templateCustom'), description: t('studio.templateCustomDesc') },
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

          {(tile === 'flashcards' || tile === 'quiz') && (
            <div className="grid gap-4 sm:grid-cols-2">
              <section className="space-y-2">
                <Label>{tile === 'quiz' ? t('studio.questionCountLabel') : t('studio.cardCountLabel')}</Label>
                <div className="flex flex-wrap gap-2">
                  {(['less', 'standard', 'more'] as CountLevel[]).map((level) => (
                    <Choice key={level} active={countLevel === level} onClick={() => setCountLevel(level)}>
                      {level === 'less' ? t('studio.countLess') : level === 'standard' ? t('studio.countStandard') : t('studio.countMore')}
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
                      {level === 'easy' ? t('studio.difficultyEasy') : level === 'medium' ? t('studio.difficultyMedium') : t('studio.difficultyHard')}
                    </Choice>
                  ))}
                </div>
              </section>
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <section className="space-y-2">
              <Label htmlFor="studio-language">{t('studio.languageLabel')}</Label>
              <Select value={outputLanguage || AUTO_LANGUAGE} onValueChange={(value) => setOutputLanguage(value === AUTO_LANGUAGE ? '' : value)}>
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
                {t('studio.sourcesSelected', { selected: selected.size, total: sources.length })}
                {showSources ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
              </button>
            </section>
          </div>
          {showSources && (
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
          <Button variant="outline" onClick={close}>
            {t('common.cancel')}
          </Button>
          <Button onClick={start} disabled={!canStart}>
            <Sparkles className="mr-2 h-4 w-4" />
            {t('notebooks.generateButton')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
