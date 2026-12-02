import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'
import type { InfographicData, PresentationData } from '@/lib/studio'
import type { SourceListResponse } from '@/lib/types/api'
import { InfographicSvg, resolveStyle, wrapText } from './InfographicViewer'
import { SlidesViewer } from './SlidesViewer'
import { StudioGenerateDialog } from './StudioGenerateDialog'

const api = vi.hoisted(() => ({
  generate: vi.fn(),
  estimate: vi.fn(),
  reportSuggestions: vi.fn(),
  outline: vi.fn(),
}))

vi.mock('@/lib/hooks/use-translation', () => ({
  useTranslation: () => ({ t: (key: string) => key, language: 'cs-CZ' }),
}))
vi.mock('@/lib/hooks/use-sharing', () => ({ useNotebookAccess: () => undefined }))
vi.mock('@/lib/api/studio', () => ({ studioApi: api }))

const DECK: PresentationData = {
  title: 'Rybníkářství',
  subtitle: 'Jižní Čechy',
  slides: [
    { type: 'bullets', title: 'Proč rybníky', bullets: ['Voda', 'Ryby'], notes: 'Začněte historií.' },
    { type: 'stats', title: 'Čísla', stats: [{ value: '489 ha', label: 'Rožmberk' }] },
    { type: 'quote', title: 'Citát', quote: 'Voda je život.', source: 'Krčín' },
  ],
}

describe('SlidesViewer', () => {
  it('starts on the title slide, moves with buttons and keys and shows notes', () => {
    render(<SlidesViewer deck={DECK} />)
    expect(screen.getByText('1 / 4')).toBeInTheDocument()
    expect(screen.getAllByText('Rybníkářství').length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: 'studio.slideNext' }))
    expect(screen.getByText('2 / 4')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /studio.speakerNotes/ }))
    expect(screen.getByText('Začněte historií.')).toBeInTheDocument()
    fireEvent.keyDown(window, { key: 'ArrowRight' })
    expect(screen.getByText('3 / 4')).toBeInTheDocument()
    expect(screen.getByText('studio.noSpeakerNotes')).toBeInTheDocument()
    // thumbnails: title slide + 3 slides; typing in a field does not move the slides
    const thumbnails = screen.getAllByRole('button', { name: 'studio.goToSlide' })
    expect(thumbnails).toHaveLength(4)
    fireEvent.click(thumbnails[0])
    expect(screen.getByText('1 / 4')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'studio.slidePrevious' })).toBeDisabled()
  })
})

const INFO: InfographicData = {
  title: 'Rybníky jižních Čech',
  subtitle: 'Přehled',
  stats: [
    { value: '7 000', label: 'rybníků' },
    { value: '489 ha', label: 'Rožmberk' },
  ],
  sections: [
    { heading: 'Historie', icon: 'clock', text: 'Zakládány od 14. století.', points: ['Krčín', 'Štěpánek'] },
    { heading: 'Příroda', icon: 'neznama', text: 'Mokřady a ptáci.', points: [] },
    { heading: 'Hospodaření', icon: 'money', text: 'Kapr na Vánoce.', points: ['Výlovy'] },
  ],
  takeaway: 'Rybníky jsou krajina, příroda i hospodářství.',
}

describe('InfographicSvg', () => {
  it('draws the title, figures, sections and takeaway in the chosen shape', () => {
    const { container } = render(<InfographicSvg data={INFO} orientation="portrait" visualStyle="dark" />)
    const svg = container.querySelector('svg[data-infographic]')!
    expect(svg.getAttribute('width')).toBe('1080')
    expect(Number(svg.getAttribute('height'))).toBeGreaterThanOrEqual(1600)
    expect(svg).toHaveAttribute('aria-label', 'Rybníky jižních Čech')
    expect(screen.getByText('489 ha')).toBeInTheDocument()
    expect(screen.getByText('Historie')).toBeInTheDocument()
    expect(screen.getByText('Výlovy')).toBeInTheDocument()
    // three section icons, an unknown one falls back to a light bulb
    expect(container.querySelectorAll('svg[data-infographic] svg')).toHaveLength(3)
    expect(container.querySelector('.lucide-lightbulb')).not.toBeNull()
    // dark style: dark background
    expect(svg.querySelector('rect')?.getAttribute('fill')).toBe('#18221e')
  })

  it('wraps text to the width and keeps a line limit', () => {
    const lines = wrapText('jedna dva tři čtyři pět šest sedm osm devět deset', 100, 20)
    expect(lines.length).toBeGreaterThan(1)
    expect(lines.every((line) => line.length <= Math.floor(100 / (20 * 0.54)))).toBe(true)
    expect(wrapText('a '.repeat(200), 100, 20, 2)).toHaveLength(2)
    expect(resolveStyle('auto', 'portrait')).toBe('clean')
    expect(resolveStyle(undefined, 'landscape')).toBe('bold')
    expect(resolveStyle('pastel', 'landscape')).toBe('pastel')
  })
})

describe('Studio dialog: presentation and infographic', () => {
  const sources = [{ id: 'source:a', title: 'Rybníky' }] as SourceListResponse[]
  const open = (tile: 'presentation' | 'infographic') => {
    api.generate.mockReset().mockResolvedValue({ id: 'note:1' })
    api.estimate.mockResolvedValue({ source_count: 1, source_chars: 9000, input_chars: 9000, seconds: 60 })
    return render(
      <QueryClientProvider client={new QueryClient()}>
        <StudioGenerateDialog
          tile={tile}
          onClose={() => {}}
          notebookId="notebook:1"
          sources={sources}
          defaultSourceIds={['source:a']}
        />
      </QueryClientProvider>
    )
  }

  it('reviews and edits the outline before the presentation is made', async () => {
    api.outline.mockReset().mockResolvedValue({
      title: 'Rybníky',
      slides: [
        { title: 'Úvod', points: ['Co jsou rybníky'] },
        { title: 'Historie', points: ['Krčín'] },
        { title: 'Zbytečný', points: [] },
      ],
    })
    open('presentation')
    fireEvent.click(screen.getByRole('button', { name: /studio.deckPresenter/ }))
    fireEvent.click(screen.getByRole('button', { name: 'studio.deckLengthShort' }))
    fireEvent.change(screen.getByLabelText('studio.deckDescriptionLabel'), { target: { value: 'Pro vedení' } })
    fireEvent.click(screen.getByRole('checkbox'))
    // with review on the first step prepares the outline
    expect(screen.queryByRole('button', { name: /notebooks.generateButton/ })).not.toBeInTheDocument()
    await act(async () => fireEvent.click(screen.getByRole('button', { name: /studio.prepareOutline/ })))
    expect(api.outline.mock.calls[0][1]).toMatchObject({
      deck_format: 'presenter',
      length: 'short',
      description: 'Pro vedení',
    })
    const titles = await screen.findAllByLabelText('studio.outlineSlideTitle')
    expect(titles).toHaveLength(3)
    fireEvent.change(titles[0], { target: { value: 'Úvod do rybníků' } })
    fireEvent.change(screen.getAllByLabelText('studio.outlineSlidePoints')[1], {
      target: { value: 'Krčín\n\n Rožmberk ' },
    })
    fireEvent.click(screen.getAllByRole('button', { name: 'studio.outlineRemoveSlide' })[2])
    fireEvent.click(screen.getByRole('button', { name: /notebooks.generateButton/ }))
    expect(api.generate.mock.calls[0][1]).toMatchObject({
      kind: 'presentation',
      deck_format: 'presenter',
      length: 'short',
      instructions: 'Pro vedení',
      outline: [
        { title: 'Úvod do rybníků', points: ['Co jsou rybníky'] },
        { title: 'Historie', points: ['Krčín', 'Rožmberk'] },
      ],
    })
    expect(api.generate.mock.calls[0][1].focus).toBeUndefined()
  })

  it('needs at least two slides in the outline', async () => {
    api.outline.mockReset().mockResolvedValue({
      title: 'R',
      slides: [
        { title: 'A', points: [] },
        { title: 'B', points: [] },
      ],
    })
    open('presentation')
    fireEvent.click(screen.getByRole('checkbox'))
    await act(async () => fireEvent.click(screen.getByRole('button', { name: /studio.prepareOutline/ })))
    await waitFor(() => expect(screen.getAllByLabelText('studio.outlineSlideTitle')).toHaveLength(2))
    fireEvent.change(screen.getAllByLabelText('studio.outlineSlideTitle')[1], { target: { value: ' ' } })
    expect(screen.getByRole('button', { name: /notebooks.generateButton/ })).toBeDisabled()
    // back to the settings keeps nothing half-edited in the request
    fireEvent.click(screen.getByRole('button', { name: 'studio.outlineBack' }))
    expect(screen.getByRole('button', { name: /studio.prepareOutline/ })).toBeInTheDocument()
  })

  it('sends the infographic shape, style and detail', () => {
    open('infographic')
    fireEvent.click(screen.getByRole('button', { name: 'studio.orientationPortrait' }))
    fireEvent.click(screen.getByRole('button', { name: 'studio.styleDark' }))
    fireEvent.click(screen.getByRole('button', { name: 'studio.detailDetailed' }))
    fireEvent.change(screen.getByLabelText('studio.infographicDescriptionLabel'), {
      target: { value: 'Přínosy pro zákazníky' },
    })
    expect(screen.queryByLabelText('studio.focusLabel')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /notebooks.generateButton/ }))
    expect(api.generate.mock.calls[0][1]).toMatchObject({
      kind: 'infographic',
      orientation: 'portrait',
      visual_style: 'dark',
      detail: 'detailed',
      instructions: 'Přínosy pro zákazníky',
    })
  })
})
