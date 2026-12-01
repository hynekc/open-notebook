'use client'

import { useState } from 'react'
import { SlidersHorizontal } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import type { ChatConfig } from '@/lib/api/chat-config'
import { useChatConfig, useUpdateChatConfig } from '@/lib/hooks/use-chat-config'
import { useNotebookAccess } from '@/lib/hooks/use-sharing'
import { useTranslation } from '@/lib/hooks/use-translation'
import { cn } from '@/lib/utils'

function Choice({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        'rounded-md border px-3 py-1.5 text-sm transition-colors',
        active ? 'border-teal bg-teal-tint font-medium' : 'border-border hover:border-teal/50'
      )}
    >
      {children}
    </button>
  )
}

function ChatConfigForm({
  notebookId,
  initial,
  readOnly,
  onDone,
}: {
  notebookId: string
  initial: ChatConfig
  readOnly: boolean
  onDone: () => void
}) {
  const { t } = useTranslation()
  const update = useUpdateChatConfig(notebookId)
  const [role, setRole] = useState(initial.role)
  const [customRole, setCustomRole] = useState(initial.custom_role ?? '')
  const [length, setLength] = useState(initial.length)

  const roleHint =
    role === 'guide' ? t('chat.configRoleGuideDesc') : role === 'custom' ? t('chat.configRoleCustomDesc') : t('chat.configRoleDefaultDesc')

  const save = async () => {
    await update.mutateAsync({ role, custom_role: role === 'custom' ? customRole.trim() : null, length })
    onDone()
  }

  return (
    <>
      <div className="space-y-5">
        <section className="space-y-2">
          <Label>{t('chat.configRole')}</Label>
          <div className="flex flex-wrap gap-2">
            <Choice active={role === 'default'} onClick={() => setRole('default')}>
              {t('chat.configRoleDefault')}
            </Choice>
            <Choice active={role === 'guide'} onClick={() => setRole('guide')}>
              {t('chat.configRoleGuide')}
            </Choice>
            <Choice active={role === 'custom'} onClick={() => setRole('custom')}>
              {t('chat.configRoleCustom')}
            </Choice>
          </div>
          <p className="text-xs text-muted-foreground">{roleHint}</p>
          {role === 'custom' && (
            <Textarea
              value={customRole}
              onChange={(event) => setCustomRole(event.target.value)}
              placeholder={t('chat.configCustomPlaceholder')}
              aria-label={t('chat.configRoleCustom')}
              rows={3}
              maxLength={2000}
            />
          )}
        </section>
        <section className="space-y-2">
          <Label>{t('chat.configLength')}</Label>
          <div className="flex flex-wrap gap-2">
            <Choice active={length === 'default'} onClick={() => setLength('default')}>
              {t('chat.configLengthDefault')}
            </Choice>
            <Choice active={length === 'longer'} onClick={() => setLength('longer')}>
              {t('chat.configLengthLonger')}
            </Choice>
            <Choice active={length === 'shorter'} onClick={() => setLength('shorter')}>
              {t('chat.configLengthShorter')}
            </Choice>
          </div>
        </section>
        {readOnly && <p className="text-xs text-muted-foreground">{t('chat.configReadOnly')}</p>}
      </div>
      <DialogFooter>
        <Button variant="outline" onClick={onDone}>
          {t('common.cancel')}
        </Button>
        <Button onClick={() => void save()} disabled={readOnly || update.isPending || (role === 'custom' && !customRole.trim())}>
          {t('common.save')}
        </Button>
      </DialogFooter>
    </>
  )
}

/** Button in the chat header that opens "Configure chat" for the notebook. */
export function ChatConfigButton({ notebookId }: { notebookId: string }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const { data, isLoading } = useChatConfig(notebookId, open)
  const access = useNotebookAccess(notebookId)
  const readOnly = !!access && access.role === 'ctenar'

  return (
    <>
      <Button
        size="sm"
        variant="outline"
        className="shrink-0"
        onClick={() => setOpen(true)}
        title={t('chat.configTitle')}
        aria-label={t('chat.configTitle')}
      >
        <SlidersHorizontal className="h-4 w-4" />
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="sm:max-w-[560px]">
          <DialogHeader>
            <DialogTitle>{t('chat.configTitle')}</DialogTitle>
            <DialogDescription>{t('chat.configDesc')}</DialogDescription>
          </DialogHeader>
          {isLoading || !data ? (
            <p className="text-sm text-muted-foreground">{t('common.loading')}</p>
          ) : (
            <ChatConfigForm
              key={JSON.stringify(data)}
              notebookId={notebookId}
              initial={data}
              readOnly={readOnly}
              onDone={() => setOpen(false)}
            />
          )}
        </DialogContent>
      </Dialog>
    </>
  )
}
