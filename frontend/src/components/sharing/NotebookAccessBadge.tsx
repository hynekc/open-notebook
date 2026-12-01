'use client'

import { Users, UserRound } from 'lucide-react'
import { useNotebookAccess } from '@/lib/hooks/use-sharing'
import { useTranslation } from '@/lib/hooks/use-translation'
import type { NotebookRole } from '@/lib/api/sharing'

export function roleLabelKey(role: NotebookRole): string {
  return role === 'vlastnik'
    ? 'sharing.roleOwner'
    : role === 'editor'
      ? 'sharing.roleEditor'
      : 'sharing.roleReader'
}

interface NotebookAccessBadgeProps {
  notebookId: string
  className?: string
}

/**
 * Sharing state of a notebook on cards, rows and the notebook header:
 * - the owner sees who it is shared with ("Shared: 3" / "Shared: everyone"),
 * - everyone else sees that it is someone else's notebook and their role.
 * Renders nothing in single-user installs and for unshared own notebooks.
 */
export function NotebookAccessBadge({ notebookId, className }: NotebookAccessBadgeProps) {
  const { t } = useTranslation()
  const access = useNotebookAccess(notebookId)
  if (!access) return null

  if (access.role === 'vlastnik') {
    let text: string | null = null
    if (access.rezim === 'vsichni') {
      text = t('sharing.sharedWithEveryone')
    } else if (access.sdileno > 0) {
      text = t('sharing.sharedWithCount', { count: access.sdileno })
    }
    if (!text) return null
    return (
      <span
        className={`inline-flex items-center gap-1 text-xs text-muted-foreground ${className ?? ''}`}
        data-testid="notebook-access-badge"
      >
        <Users className="h-3 w-3" aria-hidden />
        {text}
      </span>
    )
  }

  const role = t(roleLabelKey(access.role))
  const owner = t('sharing.ownerIs', { owner: access.vlastnik })
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-sm bg-muted px-1.5 py-0.5 text-xs text-foreground ${className ?? ''}`}
      title={owner}
      data-testid="notebook-access-badge"
    >
      <UserRound className="h-3 w-3" aria-hidden />
      {t('sharing.sharedRole', { role })}
      <span className="sr-only">, {owner}</span>
    </span>
  )
}
