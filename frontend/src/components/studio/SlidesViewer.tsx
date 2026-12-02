'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, MessageSquareText, Play } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useTranslation } from '@/lib/hooks/use-translation'
import type { PresentationData, Slide } from '@/lib/studio'
import { cn } from '@/lib/utils'

// The deck's own colours, the same as in the .pptx export (api/studio_pptx.py):
// a slide is a document, so it looks the same in the light and dark theme
export const DECK = {
  dark: '#1f4a37',
  ink: '#23252a',
  inkSoft: '#565a61',
  fern: '#2e6b4f',
  teal: '#0e7268',
  tealTint: '#ddece8',
  gold: '#a97b12',
  paper: '#f6f5f1',
  white: '#ffffff',
}

/** A list of points with the deck's square markers */
function Points({ items, size }: { items: string[]; size: number }) {
  return (
    <ul className="space-y-[1.2cqw]">
      {items.map((item, i) => (
        <li key={i} className="flex gap-[1.2cqw]" style={{ fontSize: `${size}cqw` }}>
          <span className="mt-[0.9cqw] size-[0.8cqw] shrink-0" style={{ background: DECK.teal }} aria-hidden />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  )
}

function pointSize(items: string[]): number {
  const length = items.join('').length
  return length > 700 ? 1.45 : length > 450 ? 1.65 : length > 250 ? 1.9 : 2.3
}

/** One slide at any size (16:9; text scales with the slide's width). */
export function SlideView({
  slide,
  number,
  deckTitle,
  subtitle,
}: {
  slide: Slide | 'title'
  number: number
  deckTitle: string
  subtitle?: string
}) {
  const frame = 'relative aspect-video w-full overflow-hidden rounded-md border [container-type:inline-size]'
  if (slide === 'title' || slide.type === 'section') {
    const title = slide === 'title' ? deckTitle : slide.title
    return (
      <div className={frame} style={{ background: DECK.dark, color: DECK.white }}>
        <div className="absolute left-[5.5cqw] right-[5.5cqw] top-[32%]">
          <div className="mb-[2cqw] h-[0.45cqw] w-[10cqw]" style={{ background: DECK.gold }} />
          <h3 className="font-semibold leading-tight" style={{ fontSize: slide === 'title' ? '4.2cqw' : '3.8cqw' }}>
            {title}
          </h3>
          {slide === 'title' && subtitle && (
            <p className="mt-[2cqw]" style={{ fontSize: '1.9cqw', color: DECK.tealTint }}>
              {subtitle}
            </p>
          )}
        </div>
      </div>
    )
  }
  return (
    <div className={frame} style={{ background: DECK.white, color: DECK.ink }}>
      <div className="absolute inset-x-[5.5cqw] top-[3.5cqw]">
        <h3 className="font-semibold leading-tight" style={{ fontSize: '2.9cqw' }}>
          {slide.title}
        </h3>
        <div className="mt-[1.4cqw] h-[0.3cqw] w-[9cqw]" style={{ background: DECK.teal }} />
      </div>
      <div className="absolute inset-x-[5.5cqw] top-[15cqw] bottom-[6cqw] overflow-hidden">
        {slide.type === 'bullets' && <Points items={slide.bullets} size={pointSize(slide.bullets)} />}
        {slide.type === 'two_columns' && (
          <div className="grid h-full grid-cols-2 gap-[4cqw]">
            {(['left', 'right'] as const).map((side) => (
              <div key={side}>
                <p
                  className="mb-[1.6cqw] px-[1.5cqw] py-[0.9cqw] font-semibold"
                  style={{ background: DECK.tealTint, color: DECK.teal, fontSize: '1.7cqw' }}
                >
                  {side === 'left' ? slide.left_title : slide.right_title}
                </p>
                <Points items={slide[side]} size={pointSize([...slide.left, ...slide.right]) - 0.2} />
              </div>
            ))}
          </div>
        )}
        {slide.type === 'stats' && (
          <div className="flex h-[70%] gap-[2.3cqw] pt-[2cqw]">
            {slide.stats.map((stat, i) => (
              <div key={i} className="flex flex-1 flex-col items-center justify-center px-[1.5cqw] text-center" style={{ background: DECK.paper }}>
                <p className="font-semibold" style={{ fontSize: slide.stats.length <= 3 ? '4.2cqw' : '3.3cqw', color: DECK.fern }}>
                  {stat.value}
                </p>
                <p className="mt-[1.2cqw]" style={{ fontSize: '1.5cqw', color: DECK.inkSoft }}>
                  {stat.label}
                </p>
              </div>
            ))}
          </div>
        )}
        {slide.type === 'quote' && (
          <div className="flex h-[75%] gap-[3.5cqw] pt-[2cqw]">
            <div className="w-[0.6cqw] shrink-0" style={{ background: DECK.gold }} />
            <div className="flex flex-col justify-center">
              <p style={{ fontSize: '2.6cqw' }}>„{slide.quote}“</p>
              {slide.source && (
                <p className="mt-[2cqw]" style={{ fontSize: '1.5cqw', color: DECK.inkSoft }}>
                  — {slide.source}
                </p>
              )}
            </div>
          </div>
        )}
      </div>
      <div className="absolute inset-x-[5.5cqw] bottom-[2cqw] flex justify-between" style={{ fontSize: '0.95cqw', color: DECK.inkSoft }}>
        <span className="truncate">{deckTitle}</span>
        <span>{number}</span>
      </div>
    </div>
  )
}

/** Presentation: one slide at a time, speaker notes and full-screen slideshow. */
export function SlidesViewer({ deck }: { deck: PresentationData }) {
  const { t } = useTranslation()
  // 0 = title slide, then the slides
  const [index, setIndex] = useState(0)
  const [notes, setNotes] = useState(false)
  const stage = useRef<HTMLDivElement>(null)
  const count = deck.slides.length + 1
  const go = useCallback((step: number) => setIndex((i) => Math.min(count - 1, Math.max(0, i + step))), [count])

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target
      if (target instanceof Element && target.closest('input, textarea, select, [contenteditable="true"]')) return
      if (event.key === 'ArrowRight' || event.key === 'PageDown') go(1)
      if (event.key === 'ArrowLeft' || event.key === 'PageUp') go(-1)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go])

  const slide = index === 0 ? 'title' : deck.slides[index - 1]
  const speakerNotes = slide === 'title' ? undefined : slide.notes

  return (
    <div className="space-y-3">
      <div ref={stage} className="bg-black/0 [&:fullscreen]:flex [&:fullscreen]:items-center [&:fullscreen]:bg-black">
        <div className="w-full" onClick={() => go(1)}>
          <SlideView slide={slide} number={index + 1} deckTitle={deck.title} subtitle={deck.subtitle} />
        </div>
      </div>
      <div className="flex items-center gap-2">
        <Button variant="outline" size="icon" onClick={() => go(-1)} disabled={index === 0} aria-label={t('studio.slidePrevious')}>
          <ChevronLeft className="h-4 w-4" />
        </Button>
        <span className="text-xs tabular-nums text-muted-foreground">
          {index + 1} / {count}
        </span>
        <Button variant="outline" size="icon" onClick={() => go(1)} disabled={index === count - 1} aria-label={t('studio.slideNext')}>
          <ChevronRight className="h-4 w-4" />
        </Button>
        <div className="ml-auto flex gap-2">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setNotes((value) => !value)}
            aria-pressed={notes}
            className={cn(notes && 'text-teal')}
          >
            <MessageSquareText className="mr-2 h-4 w-4" />
            {t('studio.speakerNotes')}
          </Button>
          <Button variant="outline" size="sm" onClick={() => void stage.current?.requestFullscreen?.()}>
            <Play className="mr-2 h-4 w-4" />
            {t('studio.slideshow')}
          </Button>
        </div>
      </div>
      {notes && (
        <p className="rounded-md bg-muted/60 px-3 py-2 text-sm" aria-live="polite">
          {speakerNotes || t('studio.noSpeakerNotes')}
        </p>
      )}
      <ol className="grid grid-cols-3 gap-2 sm:grid-cols-4">
        {[...Array(count).keys()].map((i) => (
          <li key={i}>
            <button
              type="button"
              onClick={() => setIndex(i)}
              aria-label={t('studio.goToSlide', { number: i + 1 })}
              aria-current={i === index}
              className={cn('block w-full rounded-md ring-offset-2', i === index && 'ring-2 ring-teal')}
            >
              <SlideView slide={i === 0 ? 'title' : deck.slides[i - 1]} number={i + 1} deckTitle={deck.title} subtitle={deck.subtitle} />
            </button>
          </li>
        ))}
      </ol>
    </div>
  )
}

const PRINT_STYLE = `
@page { size: A4 landscape; margin: 0 }
@media print {
  html, body { height: auto !important; overflow: visible !important; background: #fff !important }
  body > *:not([data-printing]) { display: none !important }
  [data-printing] { position: static !important; left: auto !important; width: 297mm !important }
  [data-printing] [data-print-slide] { width: 297mm; height: 209mm; display: flex; align-items: center; break-after: page }
  [data-printing] [data-print-slide] > div { border: 0; border-radius: 0 }
}
@media screen { [data-printing] { display: none } }`

function cleanUpPrint() {
  document.querySelectorAll('[data-printing], style[data-print-style]').forEach((el) => el.remove())
}

/**
 * Prints the slides (one slide per landscape page), so the browser can print
 * them or save them as PDF. A copy of the hidden slides is placed right in the
 * page body for the print, so the app's own styles apply.
 */
export function printSlides(title: string, container: HTMLElement | null): boolean {
  const printable = container?.querySelector<HTMLElement>('[data-printable-slides]')
  if (!printable) return false
  cleanUpPrint()
  const copy = printable.cloneNode(true) as HTMLElement
  copy.removeAttribute('data-printable-slides')
  copy.setAttribute('data-printing', '')
  const style = document.createElement('style')
  style.setAttribute('data-print-style', '')
  style.textContent = PRINT_STYLE
  document.head.appendChild(style)
  document.body.appendChild(copy)
  // The title is the suggested PDF file name
  const pageTitle = document.title
  document.title = title
  window.addEventListener(
    'afterprint',
    () => {
      document.title = pageTitle
      cleanUpPrint()
    },
    { once: true }
  )
  window.print()
  return true
}

/** All slides rendered for printing (kept out of sight) */
export function PrintableSlides({ deck }: { deck: PresentationData }) {
  return (
    <div data-printable-slides aria-hidden className="pointer-events-none fixed -left-[10000px] top-0 w-[1100px]">
      <div data-print-slide>
        <SlideView slide="title" number={1} deckTitle={deck.title} subtitle={deck.subtitle} />
      </div>
      {deck.slides.map((slide, i) => (
        <div key={i} data-print-slide>
          <SlideView slide={slide} number={i + 2} deckTitle={deck.title} />
        </div>
      ))}
    </div>
  )
}
