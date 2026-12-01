'use client'

import { useState } from 'react'
import { Sparkles } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import { Textarea } from '@/components/ui/textarea'
import { useStartStudioJob } from '@/lib/hooks/use-studio'
import { useTranslation } from '@/lib/hooks/use-translation'
import { studioKindLabel, type StudioKind } from '@/lib/studio'

/** What the tile generates; a summary also picks its length */
export type StudioTile = 'summary' | 'flashcards' | 'mindmap'

interface StudioGenerateDialogProps {
  tile: StudioTile | null
  onClose: () => void
  notebookId: string
  /** Sources included in the chat context; undefined = all */
  sourceIds?: string[]
  sourceCount: number
}

export function StudioGenerateDialog({ tile, onClose, notebookId, sourceIds, sourceCount }: StudioGenerateDialogProps) {
  const { t } = useTranslation()
  const startJob = useStartStudioJob(notebookId)
  const [length, setLength] = useState<'summary_brief' | 'summary_detailed'>('summary_brief')
  const [count, setCount] = useState('15')
  const [focus, setFocus] = useState('')

  const kind: StudioKind | null = tile === 'summary' ? length : tile
  const close = () => {
    setFocus('')
    onClose()
  }

  // Runs in the background; the Studio column shows its progress
  const start = () => {
    if (!kind) return
    startJob({
      kind,
      source_ids: sourceIds,
      focus: focus.trim() || undefined,
      count: kind === 'flashcards' ? Number(count) : undefined,
    })
    close()
  }

  return (
    <Dialog open={tile !== null} onOpenChange={(open) => !open && close()}>
      <DialogContent className="sm:max-w-[520px]">
        <DialogHeader>
          <DialogTitle>{kind ? studioKindLabel(t, kind) : ''}</DialogTitle>
          <DialogDescription>{t('studio.fromSources', { count: sourceCount })}</DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          {tile === 'summary' && (
            <RadioGroup value={length} onValueChange={(value) => setLength(value as typeof length)}>
              <div className="flex items-center gap-2">
                <RadioGroupItem id="studio-length-brief" value="summary_brief" />
                <Label htmlFor="studio-length-brief" className="font-normal">
                  {t('studio.kindSummaryBrief')}
                </Label>
              </div>
              <div className="flex items-center gap-2">
                <RadioGroupItem id="studio-length-detailed" value="summary_detailed" />
                <Label htmlFor="studio-length-detailed" className="font-normal">
                  {t('studio.kindSummaryDetailed')}
                </Label>
              </div>
            </RadioGroup>
          )}
          {tile === 'flashcards' && (
            <RadioGroup value={count} onValueChange={setCount} className="flex gap-4">
              {['10', '15', '25'].map((value) => (
                <div key={value} className="flex items-center gap-2">
                  <RadioGroupItem id={`studio-count-${value}`} value={value} />
                  <Label htmlFor={`studio-count-${value}`} className="font-normal">
                    {t('studio.cardCount', { count: Number(value) })}
                  </Label>
                </div>
              ))}
            </RadioGroup>
          )}
          <div>
            <Label htmlFor="studio-focus" className="mb-2 block">
              {t('studio.focusLabel')}
            </Label>
            <Textarea
              id="studio-focus"
              value={focus}
              onChange={(event) => setFocus(event.target.value)}
              placeholder={t('studio.focusPlaceholder')}
              rows={2}
              maxLength={1000}
            />
          </div>
          <p className="text-xs text-muted-foreground">{t('studio.backgroundHint')}</p>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={close}>
            {t('common.cancel')}
          </Button>
          <Button onClick={start} disabled={sourceCount === 0}>
            <Sparkles className="h-4 w-4 mr-2" />
            {t('notebooks.generateButton')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
