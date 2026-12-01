import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { GenerateNoteProgress } from './GenerateNoteProgress'

vi.mock('@/lib/hooks/use-translation', () => ({
  useTranslation: () => ({
    t: (key: string, vars?: Record<string, unknown>) => (vars ? `${key} ${JSON.stringify(vars)}` : key),
    language: 'cs-CZ',
  }),
}))

const base = { elapsed_seconds: 10, stage_elapsed_seconds: 65 }

describe('GenerateNoteProgress', () => {
  it('shows the current stage with its time and earlier stages as done', () => {
    render(
      <GenerateNoteProgress
        progress={{ ...base, stage: 'writing', source_count: 14, input_chars: 1234 }}
        startedAt={Date.now() - 5000}
      />
    )
    const current = screen.getByText('notebooks.generateProgressStage.writing').closest('li')
    expect(current).toHaveAttribute('aria-current', 'step')
    expect(current).toHaveTextContent('1:05')
    expect(screen.getByText(/generateProgressSourcesDetail/)).toBeInTheDocument()
    // no shortening -> no selecting stage
    expect(screen.queryByText('notebooks.generateProgressStage.selecting')).not.toBeInTheDocument()
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '38')
    expect(screen.getByText('notebooks.generateProgressWritingHint')).toBeInTheDocument()
  })

  it('shows the selecting stage when the sources were shortened', () => {
    render(
      <GenerateNoteProgress
        progress={{ ...base, stage: 'selecting', shortened: 'relevant' }}
        startedAt={Date.now()}
      />
    )
    expect(screen.getByText('notebooks.generateProgressStage.selecting').closest('li')).toHaveAttribute(
      'aria-current',
      'step'
    )
    expect(screen.getByText(/generateProgressSelectingRelevant/)).toBeInTheDocument()
  })

  it('falls back to a timer when the server reports no stages', () => {
    render(<GenerateNoteProgress startedAt={Date.now()} unavailable />)
    expect(screen.getByText('notebooks.generating')).toBeInTheDocument()
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument()
  })
})
