'use client'

import type { ComponentProps } from 'react'
import type { ContextMode } from '@/lib/types/notebook-context'
import { NotesColumn } from '@/app/(dashboard)/notebooks/components/NotesColumn'
import { useNotebookColumnsStore } from '@/lib/stores/notebook-columns-store'
import { StudioPanel } from './StudioPanel'

type StudioColumnProps = ComponentProps<typeof NotesColumn> & {
  sourceSelections: Record<string, ContextMode>
}

/** Right column: Studio tiles above the notes, where the generated outputs land. */
export function StudioColumn({ sourceSelections, ...notesProps }: StudioColumnProps) {
  const { notesCollapsed } = useNotebookColumnsStore()
  if (notesCollapsed) return <NotesColumn {...notesProps} />
  return (
    <div className="flex h-full min-h-0 flex-col gap-4">
      <StudioPanel
        notebookId={notesProps.notebookId}
        sources={notesProps.sources ?? []}
        sourceSelections={sourceSelections}
      />
      <div className="min-h-0 flex-1">
        <NotesColumn {...notesProps} />
      </div>
    </div>
  )
}
