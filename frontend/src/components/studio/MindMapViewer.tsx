'use client'

import { useState } from 'react'
import { ChevronRight, Minus, Plus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useTranslation } from '@/lib/hooks/use-translation'
import type { MindMapNode } from '@/lib/studio'
import { cn } from '@/lib/utils'

interface MindMapViewerProps {
  root: MindMapNode
}

function pathKey(path: number[]): string {
  return path.join('.')
}

function allKeys(node: MindMapNode, path: number[] = [], keys: string[] = []): string[] {
  if (node.children.length > 0) keys.push(pathKey(path))
  node.children.forEach((child, index) => allKeys(child, [...path, index], keys))
  return keys
}

/** Mind map growing to the right; a node with branches opens and closes on click. */
export function MindMapViewer({ root }: MindMapViewerProps) {
  const { t } = useTranslation()
  // Starts with the main branches visible; deeper levels open on click
  const [open, setOpen] = useState<Set<string>>(() => new Set(['']))

  const toggle = (key: string) =>
    setOpen((current) => {
      const next = new Set(current)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })

  const renderNode = (node: MindMapNode, path: number[], depth: number) => {
    const key = pathKey(path)
    const hasChildren = node.children.length > 0
    const isOpen = open.has(key)
    return (
      <div className="flex items-center" key={key}>
        <button
          type="button"
          onClick={() => hasChildren && toggle(key)}
          aria-expanded={hasChildren ? isOpen : undefined}
          className={cn(
            'flex max-w-56 shrink-0 items-center gap-1.5 rounded-md border px-3 py-1.5 text-left text-sm leading-snug',
            depth === 0 && 'border-primary bg-primary text-primary-foreground font-medium',
            depth === 1 && 'border-teal/50 bg-teal-tint text-foreground font-medium',
            depth >= 2 && 'border-border bg-card text-foreground',
            hasChildren ? 'cursor-pointer' : 'cursor-default'
          )}
        >
          <span>{node.label}</span>
          {hasChildren && (
            <ChevronRight className={cn('h-3.5 w-3.5 shrink-0 transition-transform', isOpen && 'rotate-180')} />
          )}
        </button>
        {hasChildren && isOpen && (
          <div className="flex items-center">
            <span className="h-px w-5 bg-border" aria-hidden />
            <div className="flex flex-col gap-2 border-l border-border py-1 pl-5">
              {node.children.map((child, index) => (
                <div key={index} className="relative flex items-center">
                  <span className="absolute -left-5 h-px w-5 bg-border" aria-hidden />
                  {renderNode(child, [...path, index], depth + 1)}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Button variant="outline" size="sm" onClick={() => setOpen(new Set(allKeys(root)))}>
          <Plus className="h-4 w-4 mr-1" />
          {t('studio.mindmapExpandAll')}
        </Button>
        <Button variant="outline" size="sm" onClick={() => setOpen(new Set(['']))}>
          <Minus className="h-4 w-4 mr-1" />
          {t('studio.mindmapCollapseAll')}
        </Button>
      </div>
      <div className="overflow-auto rounded-md border border-border bg-muted/40 p-4">{renderNode(root, [], 0)}</div>
    </div>
  )
}
