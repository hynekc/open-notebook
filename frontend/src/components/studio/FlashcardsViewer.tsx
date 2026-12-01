'use client'

import { useCallback, useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, RotateCcw, Shuffle } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useTranslation } from '@/lib/hooks/use-translation'
import type { Flashcard } from '@/lib/studio'
import { cn } from '@/lib/utils'

interface FlashcardsViewerProps {
  cards: Flashcard[]
}

/** Study cards one at a time: click (or Space) flips, arrows move. */
export function FlashcardsViewer({ cards: initialCards }: FlashcardsViewerProps) {
  const { t } = useTranslation()
  const [cards, setCards] = useState(initialCards)
  const [index, setIndex] = useState(0)
  const [flipped, setFlipped] = useState(false)
  const card = cards[index]

  const go = useCallback(
    (step: number) => {
      setFlipped(false)
      setIndex((current) => Math.min(cards.length - 1, Math.max(0, current + step)))
    },
    [cards.length]
  )

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      // Shown next to the chat: keys typed into a field are not for the cards
      const target = event.target
      if (target instanceof Element && target.closest('input, textarea, select, [contenteditable="true"]')) return
      if (event.key === 'ArrowRight') go(1)
      else if (event.key === 'ArrowLeft') go(-1)
      else if (event.key === ' ') {
        event.preventDefault()
        setFlipped((value) => !value)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go])

  const shuffle = () => {
    setCards((current) => [...current].sort(() => Math.random() - 0.5))
    setIndex(0)
    setFlipped(false)
  }

  if (!card) return null

  return (
    <div className="flex flex-col items-center gap-4">
      <button
        type="button"
        onClick={() => setFlipped((value) => !value)}
        className="w-full max-w-xl [perspective:1200px] focus-visible:outline-none"
        aria-label={flipped ? t('studio.flashcardShowFront') : t('studio.flashcardShowBack')}
        aria-live="polite"
      >
        <div
          className={cn(
            'relative h-64 w-full transition-transform duration-500 [transform-style:preserve-3d]',
            flipped && '[transform:rotateY(180deg)]'
          )}
        >
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 rounded-lg border border-border bg-card p-6 [backface-visibility:hidden]">
            <span className="text-xs uppercase tracking-wide text-muted-foreground">{t('studio.flashcardQuestion')}</span>
            <p className="text-lg font-medium leading-snug text-foreground">{card.front}</p>
          </div>
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 rounded-lg border border-teal/40 bg-teal-tint p-6 [backface-visibility:hidden] [transform:rotateY(180deg)]">
            <span className="text-xs uppercase tracking-wide text-teal">{t('studio.flashcardAnswer')}</span>
            <p className="text-base leading-relaxed text-foreground">{card.back}</p>
          </div>
        </div>
      </button>

      <p className="text-xs text-muted-foreground">{t('studio.flashcardHint')}</p>

      <div className="flex items-center gap-2">
        <Button variant="outline" size="sm" onClick={() => go(-1)} disabled={index === 0} aria-label={t('common.back')}>
          <ChevronLeft className="h-4 w-4" />
        </Button>
        <span className="min-w-16 text-center text-sm tabular-nums">
          {index + 1} / {cards.length}
        </span>
        <Button
          variant="outline"
          size="sm"
          onClick={() => go(1)}
          disabled={index === cards.length - 1}
          aria-label={t('common.next')}
        >
          <ChevronRight className="h-4 w-4" />
        </Button>
        <Button variant="ghost" size="sm" onClick={shuffle} title={t('studio.flashcardShuffle')}>
          <Shuffle className="h-4 w-4" />
        </Button>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            setIndex(0)
            setFlipped(false)
          }}
          title={t('studio.flashcardRestart')}
        >
          <RotateCcw className="h-4 w-4" />
        </Button>
      </div>
    </div>
  )
}
