import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { SourceCard } from './SourceCard'
import type { SourceListResponse } from '@/lib/types/api'

vi.mock('@/lib/hooks/use-translation', () => ({
  useTranslation: () => ({ t: (key: string) => key, language: 'cs-CZ' }),
}))
vi.mock('@/lib/hooks/use-sources', () => ({
  useSourceStatus: () => ({ data: undefined, isLoading: false }),
}))

const source = {
  id: 'source:a',
  title: 'Rybníky jižních Čech',
  status: 'completed',
  insights_count: 1,
  embedded: true,
  asset: { url: 'https://example.lab/rybniky' },
} as unknown as SourceListResponse

describe('SourceCard compact', () => {
  it('shows one row, opens the source and offers rename', async () => {
    const onClick = vi.fn()
    const onRename = vi.fn()
    render(<SourceCard source={source} compact onClick={onClick} onRename={onRename} onDelete={() => {}} />)
    expect(screen.queryByText('sources.addUrl')).not.toBeInTheDocument()
    fireEvent.click(screen.getByText('Rybníky jižních Čech'))
    expect(onClick).toHaveBeenCalledWith('source:a')
    fireEvent.keyDown(screen.getByRole('button', { name: 'common.actions' }), { key: 'Enter' })
    expect(onClick).toHaveBeenCalledTimes(1)
    fireEvent.click(await screen.findByRole('menuitem', { name: 'sources.rename' }))
    expect(onRename).toHaveBeenCalledWith('source:a')
  })

  it('keeps the full card while the source is processing', () => {
    render(<SourceCard source={{ ...source, status: 'running' } as SourceListResponse} compact />)
    expect(screen.getByText('sources.statusProcessing')).toBeInTheDocument()
  })
})
