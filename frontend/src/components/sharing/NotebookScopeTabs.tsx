'use client'

import { Button } from '@/components/ui/button'
import type { NotebookResponse } from '@/lib/types/api'
import type { NotebookAccess } from '@/lib/api/sharing'
import { useNotebookAccessMap, useSharingAvailable } from '@/lib/hooks/use-sharing'
import { useTranslation } from '@/lib/hooks/use-translation'

export type NotebookScope = 'all' | 'mine' | 'shared'

const SCOPES: { value: NotebookScope; label: string }[] = [
  { value: 'all', label: 'sharing.scopeAll' },
  { value: 'mine', label: 'sharing.scopeMine' },
  { value: 'shared', label: 'sharing.scopeShared' },
]

/** Keep the notebooks of the chosen scope (own / shared with me). */
export function filterByScope(
  notebooks: NotebookResponse[] | undefined,
  scope: NotebookScope,
  access: Record<string, NotebookAccess> | undefined
): NotebookResponse[] | undefined {
  if (!notebooks || scope === 'all' || !access) return notebooks
  return notebooks.filter((nb) => {
    const role = access[nb.id]?.role
    return scope === 'mine' ? role === 'vlastnik' : role !== undefined && role !== 'vlastnik'
  })
}

/** All / My notebooks / Shared with me – only with per-user spaces. */
export function NotebookScopeTabs({
  value,
  onChange,
}: {
  value: NotebookScope
  onChange: (scope: NotebookScope) => void
}) {
  const { t } = useTranslation()
  const available = useSharingAvailable()
  useNotebookAccessMap()
  if (!available) return null
  return (
    <div className="flex items-center gap-1" role="group" aria-label={t('notebooks.title')}>
      {SCOPES.map((s) => (
        <Button
          key={s.value}
          variant={value === s.value ? 'secondary' : 'ghost'}
          size="sm"
          aria-pressed={value === s.value}
          onClick={() => onChange(s.value)}
        >
          {t(s.label)}
        </Button>
      ))}
    </div>
  )
}
