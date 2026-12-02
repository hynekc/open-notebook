'use client'

import {
  Banknote,
  BarChart3,
  Brain,
  CircleCheck,
  Clock,
  Cloud,
  Database,
  Factory,
  FileText,
  Lightbulb,
  Lock,
  Network,
  Rocket,
  Scale,
  Server,
  Settings,
  Shield,
  Target,
  TriangleAlert,
  Users,
  type LucideIcon,
} from 'lucide-react'
import type { InfographicData, InfographicOrientation, InfographicStyle } from '@/lib/studio'

// Icons the model may pick (api/routers/studio.py INFOGRAPHIC_ICONS)
const ICONS: Record<string, LucideIcon> = {
  alert: TriangleAlert,
  brain: Brain,
  chart: BarChart3,
  check: CircleCheck,
  clock: Clock,
  cloud: Cloud,
  database: Database,
  document: FileText,
  factory: Factory,
  gear: Settings,
  lightbulb: Lightbulb,
  lock: Lock,
  money: Banknote,
  network: Network,
  rocket: Rocket,
  scale: Scale,
  server: Server,
  shield: Shield,
  target: Target,
  users: Users,
}

interface Theme {
  background: string
  header: string
  headerText: string
  headerSoft: string
  ink: string
  inkSoft: string
  card: string
  cardBorder: string
  accents: string[]
  iconText: string
  statBackground: string
  statValue: string
  takeaway: string
  takeawayText: string
}

// An infographic is an image, so it keeps its colours in the light and dark theme
const THEMES: Record<Exclude<InfographicStyle, 'auto'>, Theme> = {
  clean: {
    background: '#ffffff',
    header: '#ffffff',
    headerText: '#1f4a37',
    headerSoft: '#565a61',
    ink: '#23252a',
    inkSoft: '#565a61',
    card: '#f6f5f1',
    cardBorder: '#e4e1d8',
    accents: ['#0e7268'],
    iconText: '#ffffff',
    statBackground: '#ddece8',
    statValue: '#0e7268',
    takeaway: '#0e7268',
    takeawayText: '#ffffff',
  },
  bold: {
    background: '#f6f5f1',
    header: '#1f4a37',
    headerText: '#ffffff',
    headerSoft: '#ddece8',
    ink: '#23252a',
    inkSoft: '#4c5057',
    card: '#ffffff',
    cardBorder: '#e4e1d8',
    accents: ['#0e7268', '#a97b12', '#2e6b4f', '#b4532a'],
    iconText: '#ffffff',
    statBackground: '#ffffff',
    statValue: '#1f4a37',
    takeaway: '#a97b12',
    takeawayText: '#ffffff',
  },
  dark: {
    background: '#18221e',
    header: '#18221e',
    headerText: '#ffffff',
    headerSoft: '#b9cbc4',
    ink: '#eef2f0',
    inkSoft: '#b9c3bf',
    card: '#22302a',
    cardBorder: '#2f423a',
    accents: ['#e0b24a', '#5fb3a6', '#9fc58b', '#e08a5f'],
    iconText: '#18221e',
    statBackground: '#22302a',
    statValue: '#e0b24a',
    takeaway: '#e0b24a',
    takeawayText: '#18221e',
  },
  pastel: {
    background: '#fbf8f2',
    header: '#fbf8f2',
    headerText: '#2c3a33',
    headerSoft: '#5f655f',
    ink: '#2c2f33',
    inkSoft: '#5f6368',
    card: '#ffffff',
    cardBorder: '#ece6da',
    accents: ['#6aa89c', '#d49a5b', '#8f9fd1', '#c98aa3'],
    iconText: '#ffffff',
    statBackground: '#eef5f2',
    statValue: '#3f7f73',
    takeaway: '#e9f1ee',
    takeawayText: '#2c3a33',
  },
}

const SIZES: Record<InfographicOrientation, { width: number; height: number }> = {
  landscape: { width: 1600, height: 900 },
  portrait: { width: 1080, height: 1600 },
  square: { width: 1200, height: 1200 },
}

const FONT = 'Inter, "Segoe UI", Roboto, Helvetica, Arial, sans-serif'

/** Splits text into lines that fit the width (an estimate from the font size). */
export function wrapText(text: string, width: number, size: number, maxLines = 99): string[] {
  const perLine = Math.max(6, Math.floor(width / (size * 0.54)))
  const lines: string[] = []
  let line = ''
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const next = line ? `${line} ${word}` : word
    if (next.length <= perLine) line = next
    else {
      if (line) lines.push(line)
      line = word.length > perLine ? word.slice(0, perLine - 1) + '…' : word
    }
  }
  if (line) lines.push(line)
  if (lines.length > maxLines) {
    const kept = lines.slice(0, maxLines)
    kept[maxLines - 1] = kept[maxLines - 1].replace(/\s*\S*$/, '') + '…'
    return kept
  }
  return lines
}

function columns(orientation: InfographicOrientation, count: number): number {
  if (orientation === 'portrait') return count <= 3 ? 1 : 2
  if (orientation === 'square') return count <= 3 ? count : count === 5 || count === 6 ? 3 : 2
  return count <= 4 ? count : count <= 6 ? 3 : 4
}

/** Which style "auto" means: bold headers for wide images, clean otherwise */
export function resolveStyle(style: InfographicStyle | null | undefined, orientation: InfographicOrientation) {
  if (style && style !== 'auto') return style
  return orientation === 'portrait' ? 'clean' : 'bold'
}

interface InfographicProps {
  data: InfographicData
  orientation?: InfographicOrientation | null
  visualStyle?: InfographicStyle | null
}

/**
 * The infographic as one SVG image (the model writes the content, the layout
 * is drawn here), so it can be downloaded as SVG or PNG.
 */
export function InfographicSvg({ data, orientation, visualStyle }: InfographicProps) {
  const shape = orientation ?? 'landscape'
  const theme = THEMES[resolveStyle(visualStyle, shape)]
  const { width, height: minHeight } = SIZES[shape]
  const pad = shape === 'landscape' ? 64 : 56
  const inner = width - pad * 2

  // Header
  const titleSize = shape === 'portrait' ? 50 : 54
  const titleLines = wrapText(data.title, inner, titleSize, 3)
  const subtitleLines = data.subtitle ? wrapText(data.subtitle, inner, 25, 3) : []
  const headerHeight = pad + titleLines.length * titleSize * 1.15 + (subtitleLines.length ? 28 + subtitleLines.length * 34 : 0) + pad * 0.7
  let y = headerHeight + 36

  // Key figures
  const stats = data.stats.slice(0, 4)
  const statGap = 20
  const statWidth = stats.length ? (inner - statGap * (stats.length - 1)) / stats.length : 0
  const statLabels = stats.map((stat) => wrapText(stat.label, statWidth - 40, 20, 3))
  const statHeight = stats.length ? 150 + Math.max(...statLabels.map((l) => l.length - 1)) * 26 : 0
  const statsY = y
  if (stats.length) y += statHeight + 36

  // Sections in a grid; a row is as tall as its tallest card
  const cols = columns(shape, data.sections.length)
  const gap = 24
  const cardWidth = (inner - gap * (cols - 1)) / cols
  const textWidth = cardWidth - 56
  const cards = data.sections.map((section) => {
    const heading = wrapText(section.heading, textWidth - 76, 26, 3)
    const text = wrapText(section.text, textWidth, 19, 8)
    const points = section.points.map((point) => wrapText(point, textWidth - 26, 18, 3))
    const headingHeight = Math.max(60, heading.length * 31)
    const height =
      28 + headingHeight + 16 + text.length * 27 + (points.length ? 12 + points.flat().length * 25 + points.length * 8 : 0) + 28
    return { section, heading, text, points, headingHeight, height }
  })
  const rows: (typeof cards)[] = []
  for (let i = 0; i < cards.length; i += cols) rows.push(cards.slice(i, i + cols))
  let rowHeights = rows.map((row) => Math.max(...row.map((card) => card.height)))

  const takeawayLines = data.takeaway ? wrapText(data.takeaway, inner - 80, 24, 4) : []
  const takeawayHeight = takeawayLines.length ? 48 + takeawayLines.length * 32 : 0
  const contentHeight =
    y + rowHeights.reduce((a, b) => a + b, 0) + gap * Math.max(0, rows.length - 1) + (takeawayHeight ? 36 + takeawayHeight : 0) + pad
  // Short content: stretch the cards so the image keeps its shape
  if (contentHeight < minHeight && rows.length) {
    const extra = (minHeight - contentHeight) / rows.length
    rowHeights = rowHeights.map((h) => h + extra)
  }
  const height = Math.max(minHeight, Math.ceil(contentHeight))

  const gridY = y
  const rowTops: number[] = []
  rowHeights.forEach((h, i) => rowTops.push(i === 0 ? gridY : rowTops[i - 1] + rowHeights[i - 1] + gap))
  const takeawayY = (rowTops.length ? rowTops[rowTops.length - 1] + rowHeights[rowHeights.length - 1] : gridY) + 36

  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox={`0 0 ${width} ${height}`}
      width={width}
      height={height}
      role="img"
      aria-label={data.title}
      data-infographic
      className="h-auto w-full"
      fontFamily={FONT}
    >
      <rect width={width} height={height} fill={theme.background} />
      <rect width={width} height={headerHeight} fill={theme.header} />
      {theme.header === theme.background && (
        <rect x={pad} y={headerHeight - 4} width={120} height={6} fill={theme.accents[0]} />
      )}
      <text x={pad} y={pad + titleSize * 0.9} fill={theme.headerText} fontSize={titleSize} fontWeight={700}>
        {titleLines.map((line, i) => (
          <tspan key={i} x={pad} dy={i === 0 ? 0 : titleSize * 1.15}>
            {line}
          </tspan>
        ))}
      </text>
      {subtitleLines.length > 0 && (
        <text
          x={pad}
          y={pad + titleLines.length * titleSize * 1.15 + 34}
          fill={theme.headerSoft}
          fontSize={25}
        >
          {subtitleLines.map((line, i) => (
            <tspan key={i} x={pad} dy={i === 0 ? 0 : 34}>
              {line}
            </tspan>
          ))}
        </text>
      )}

      {stats.map((stat, i) => {
        const x = pad + i * (statWidth + statGap)
        return (
          <g key={i}>
            <rect x={x} y={statsY} width={statWidth} height={statHeight} rx={16} fill={theme.statBackground} stroke={theme.cardBorder} />
            <text x={x + statWidth / 2} y={statsY + 78} textAnchor="middle" fill={theme.statValue} fontSize={54} fontWeight={700}>
              {stat.value}
            </text>
            <text x={x + statWidth / 2} y={statsY + 116} textAnchor="middle" fill={theme.inkSoft} fontSize={20}>
              {statLabels[i].map((line, j) => (
                <tspan key={j} x={x + statWidth / 2} dy={j === 0 ? 0 : 26}>
                  {line}
                </tspan>
              ))}
            </text>
          </g>
        )
      })}

      {rows.map((row, r) =>
        row.map((card, c) => {
          const index = r * cols + c
          const accent = theme.accents[index % theme.accents.length]
          const Icon = ICONS[card.section.icon] ?? Lightbulb
          const x = pad + c * (cardWidth + gap)
          const top = rowTops[r]
          const textTop = top + 28 + card.headingHeight + 16 + 19
          let pointY = textTop + card.text.length * 27 + 12
          return (
            <g key={index}>
              <rect x={x} y={top} width={cardWidth} height={rowHeights[r]} rx={18} fill={theme.card} stroke={theme.cardBorder} />
              <rect x={x} y={top} width={cardWidth} height={6} rx={3} fill={accent} />
              <circle cx={x + 28 + 28} cy={top + 28 + 30} r={28} fill={accent} />
              <Icon x={x + 28 + 12} y={top + 28 + 14} width={32} height={32} color={theme.iconText} strokeWidth={2} />
              <text
                x={x + 28 + 72}
                y={top + 28 + 30 - ((card.heading.length - 1) * 31) / 2 + 9}
                fill={theme.ink}
                fontSize={26}
                fontWeight={700}
              >
                {card.heading.map((line, i) => (
                  <tspan key={i} x={x + 28 + 72} dy={i === 0 ? 0 : 31}>
                    {line}
                  </tspan>
                ))}
              </text>
              <text x={x + 28} y={textTop} fill={theme.inkSoft} fontSize={19}>
                {card.text.map((line, i) => (
                  <tspan key={i} x={x + 28} dy={i === 0 ? 0 : 27}>
                    {line}
                  </tspan>
                ))}
              </text>
              {card.points.map((lines, p) => {
                const first = pointY + 18
                pointY += lines.length * 25 + 8
                return (
                  <g key={p}>
                    <rect x={x + 28} y={first - 11} width={9} height={9} rx={2} fill={accent} />
                    <text x={x + 28 + 24} y={first} fill={theme.ink} fontSize={18}>
                      {lines.map((line, i) => (
                        <tspan key={i} x={x + 28 + 24} dy={i === 0 ? 0 : 25}>
                          {line}
                        </tspan>
                      ))}
                    </text>
                  </g>
                )
              })}
            </g>
          )
        })
      )}

      {takeawayLines.length > 0 && (
        <g>
          <rect x={pad} y={takeawayY} width={inner} height={takeawayHeight} rx={18} fill={theme.takeaway} />
          <text x={pad + 40} y={takeawayY + 24 + 26} fill={theme.takeawayText} fontSize={24} fontWeight={600}>
            {takeawayLines.map((line, i) => (
              <tspan key={i} x={pad + 40} dy={i === 0 ? 0 : 32}>
                {line}
              </tspan>
            ))}
          </text>
        </g>
      )}
    </svg>
  )
}

/** The infographic in the Studio column (scrolls when it is tall) */
export function InfographicViewer(props: InfographicProps) {
  return (
    <div className="overflow-hidden rounded-md border">
      <InfographicSvg {...props} />
    </div>
  )
}

/** SVG markup of a rendered infographic, ready for a file */
export function svgMarkup(svg: SVGSVGElement): string {
  const copy = svg.cloneNode(true) as SVGSVGElement
  copy.removeAttribute('class')
  return '<?xml version="1.0" encoding="UTF-8"?>\n' + new XMLSerializer().serializeToString(copy)
}

/** Draws the SVG onto a canvas (twice the size for sharp text) and returns a PNG. */
export async function svgToPng(svg: SVGSVGElement, scale = 2): Promise<Blob> {
  const width = Number(svg.getAttribute('width'))
  const height = Number(svg.getAttribute('height'))
  const url = URL.createObjectURL(new Blob([svgMarkup(svg)], { type: 'image/svg+xml;charset=utf-8' }))
  try {
    const image = new Image()
    image.decoding = 'async'
    await new Promise<void>((resolve, reject) => {
      image.onload = () => resolve()
      image.onerror = () => reject(new Error('svg image failed'))
      image.src = url
    })
    const canvas = document.createElement('canvas')
    canvas.width = width * scale
    canvas.height = height * scale
    const context = canvas.getContext('2d')
    if (!context) throw new Error('no canvas')
    context.scale(scale, scale)
    context.drawImage(image, 0, 0, width, height)
    return await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('png failed'))), 'image/png')
    )
  } finally {
    URL.revokeObjectURL(url)
  }
}
