'use client'

import { useState } from 'react'
import { Share2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useNotebookAccess } from '@/lib/hooks/use-sharing'
import { useTranslation } from '@/lib/hooks/use-translation'
import { NotebookAccessBadge } from './NotebookAccessBadge'
import { ShareNotebookDialog } from './ShareNotebookDialog'

interface ShareNotebookButtonProps {
  notebookId: string
  notebookName: string
}

/**
 * Notebook header: the owner gets a Share button, anyone the notebook is
 * shared with sees that it is a shared notebook, whose it is and their role.
 */
export function ShareNotebookButton({ notebookId, notebookName }: ShareNotebookButtonProps) {
  const { t } = useTranslation()
  const access = useNotebookAccess(notebookId)
  const [open, setOpen] = useState(false)

  if (!access) return null
  if (access.role !== 'vlastnik') {
    return <NotebookAccessBadge notebookId={notebookId} className="self-center" />
  }

  return (
    <>
      <NotebookAccessBadge notebookId={notebookId} className="self-center" />
      <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
        <Share2 className="h-4 w-4 mr-2" />
        {t('sharing.share')}
      </Button>
      <ShareNotebookDialog
        open={open}
        onOpenChange={setOpen}
        notebookId={notebookId}
        notebookName={notebookName}
      />
    </>
  )
}
