'use client'

import { useState } from 'react'
import { Check, ChevronLeft, ChevronRight, Lightbulb, RotateCcw, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useTranslation } from '@/lib/hooks/use-translation'
import type { QuizQuestion } from '@/lib/studio'
import { cn } from '@/lib/utils'

interface QuizViewerProps {
  questions: QuizQuestion[]
}

/** Multiple-choice quiz one question at a time: answer, hint, explanation, score. */
export function QuizViewer({ questions }: QuizViewerProps) {
  const { t } = useTranslation()
  const [index, setIndex] = useState(0)
  const [answers, setAnswers] = useState<(number | null)[]>(() => questions.map(() => null))
  const [hint, setHint] = useState(false)
  const [finished, setFinished] = useState(false)
  const question = questions[index]

  const restart = () => {
    setAnswers(questions.map(() => null))
    setIndex(0)
    setHint(false)
    setFinished(false)
  }
  const go = (step: number) => {
    setHint(false)
    setIndex((current) => Math.min(questions.length - 1, Math.max(0, current + step)))
  }

  if (!question) return null
  const score = answers.filter((answer, i) => answer === questions[i].answer).length

  if (finished) {
    return (
      <div className="flex flex-col items-center gap-4 py-6 text-center" role="status">
        <p className="text-sm text-muted-foreground">{t('studio.quizDone')}</p>
        <p className="text-3xl font-semibold tabular-nums">
          {score} / {questions.length}
        </p>
        <Button variant="outline" onClick={restart}>
          <RotateCcw className="mr-2 h-4 w-4" />
          {t('studio.quizRestart')}
        </Button>
      </div>
    )
  }

  const chosen = answers[index]
  const answered = chosen !== null
  const last = index === questions.length - 1

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between text-xs text-muted-foreground">
        <span className="tabular-nums">
          {index + 1} / {questions.length}
        </span>
        <span className="tabular-nums">{t('studio.quizScore', { score, count: questions.length })}</span>
      </div>
      <p className="font-medium leading-snug">{question.question}</p>
      <ol className="space-y-2">
        {question.options.map((option, i) => {
          const correct = i === question.answer
          const picked = i === chosen
          return (
            <li key={i}>
              <button
                type="button"
                disabled={answered}
                onClick={() => setAnswers((current) => current.map((value, q) => (q === index ? i : value)))}
                className={cn(
                  'flex w-full items-start gap-3 rounded-md border px-3 py-2.5 text-left text-sm transition-colors',
                  !answered && 'hover:border-teal/50 hover:bg-accent/40',
                  answered && correct && 'border-teal bg-teal-tint',
                  answered && picked && !correct && 'border-warn/60 bg-warn-tint'
                )}
              >
                <span className="font-medium text-muted-foreground">{String.fromCharCode(65 + i)}.</span>
                <span className="flex-1">{option}</span>
                {answered && correct && <Check className="h-4 w-4 shrink-0 text-teal" aria-label={t('studio.quizCorrect')} />}
                {answered && picked && !correct && (
                  <X className="h-4 w-4 shrink-0 text-warn" aria-label={t('studio.quizWrong')} />
                )}
              </button>
            </li>
          )
        })}
      </ol>
      {answered && question.explanation && (
        <p className="rounded-md bg-muted/60 px-3 py-2 text-sm" aria-live="polite">
          <span className="font-medium">{chosen === question.answer ? t('studio.quizCorrect') : t('studio.quizWrong')}</span>{' '}
          {question.explanation}
        </p>
      )}
      {!answered && hint && question.hint && (
        <p className="rounded-md bg-gold-tint px-3 py-2 text-sm" aria-live="polite">
          {question.hint}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        {!answered && question.hint && (
          <Button variant="ghost" size="sm" onClick={() => setHint((value) => !value)}>
            <Lightbulb className="mr-2 h-4 w-4" />
            {t('studio.quizHint')}
          </Button>
        )}
        <div className="ml-auto flex items-center gap-2">
          <Button variant="outline" size="icon" onClick={() => go(-1)} disabled={index === 0} aria-label={t('studio.quizPrevious')}>
            <ChevronLeft className="h-4 w-4" />
          </Button>
          {last ? (
            <Button size="sm" onClick={() => setFinished(true)} disabled={!answered}>
              {t('studio.quizFinish')}
            </Button>
          ) : (
            <Button size="sm" onClick={() => go(1)}>
              {t('studio.quizNext')}
              <ChevronRight className="ml-1 h-4 w-4" />
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}
