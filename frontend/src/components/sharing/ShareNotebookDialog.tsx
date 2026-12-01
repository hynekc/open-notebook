'use client'

import { useMemo, useState } from 'react'
import { Loader2, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import type { NotebookSharing, ShareEntry, ShareMode, ShareRole } from '@/lib/api/sharing'
import {
  useNotebookSharing,
  useShareUserSearch,
  useUpdateNotebookSharing,
} from '@/lib/hooks/use-sharing'
import { useTranslation } from '@/lib/hooks/use-translation'

interface ShareNotebookDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  notebookId: string
  notebookName: string
}

const MODES: { value: ShareMode; label: string; hint: string }[] = [
  { value: 'nikdo', label: 'sharing.modeNobody', hint: 'sharing.modeNobodyHint' },
  { value: 'vybrani', label: 'sharing.modeSelected', hint: 'sharing.modeSelectedHint' },
  { value: 'vsichni', label: 'sharing.modeEveryone', hint: 'sharing.modeEveryoneHint' },
]

function RoleSelect({
  value,
  onChange,
  id,
  label,
}: {
  value: ShareRole
  onChange: (role: ShareRole) => void
  id: string
  label: string
}) {
  const { t } = useTranslation()
  return (
    <Select value={value} onValueChange={(v) => onChange(v as ShareRole)}>
      <SelectTrigger id={id} className="w-32" aria-label={label}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="ctenar">{t('sharing.roleReader')}</SelectItem>
        <SelectItem value="editor">{t('sharing.roleEditor')}</SelectItem>
      </SelectContent>
    </Select>
  )
}

export function ShareNotebookDialog({
  open,
  onOpenChange,
  notebookId,
  notebookName,
}: ShareNotebookDialogProps) {
  const { t } = useTranslation()
  const { data, isLoading, dataUpdatedAt } = useNotebookSharing(notebookId, open)
  const update = useUpdateNotebookSharing(notebookId)

  return (
    <Dialog open={open} onOpenChange={(next) => !update.isPending && onOpenChange(next)}>
      <DialogContent className="sm:max-w-[560px]">
        <DialogHeader>
          <DialogTitle>{t('sharing.title', { name: notebookName })}</DialogTitle>
          <DialogDescription>{t('sharing.description')}</DialogDescription>
        </DialogHeader>
        {isLoading || !data ? (
          <div className="flex justify-center py-6">
            <Loader2 className="h-5 w-5 animate-spin" aria-hidden />
          </div>
        ) : (
          // Remounted on every open (and new data), so the form starts from the stored state
          <ShareForm
            key={`${open}-${dataUpdatedAt}`}
            initial={data}
            pending={update.isPending}
            onCancel={() => onOpenChange(false)}
            onSave={async (value) => {
              try {
                await update.mutateAsync(value)
                onOpenChange(false)
              } catch {
                // The hook shows the error; the dialog stays open to fix it
              }
            }}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

function ShareForm({
  initial,
  pending,
  onCancel,
  onSave,
}: {
  initial: NotebookSharing
  pending: boolean
  onCancel: () => void
  onSave: (value: Pick<NotebookSharing, 'rezim' | 'role_vsichni' | 'sdileni'>) => Promise<void>
}) {
  const { t } = useTranslation()
  const [mode, setMode] = useState<ShareMode>(initial.rezim)
  const [everyoneRole, setEveryoneRole] = useState<ShareRole>(initial.role_vsichni)
  const [entries, setEntries] = useState<ShareEntry[]>(initial.sdileni)
  const [query, setQuery] = useState('')

  const trimmed = query.trim().toLowerCase()
  const { data: found = [] } = useShareUserSearch(trimmed, mode !== 'nikdo' && trimmed.length > 0)
  const suggestions = useMemo(
    () => found.filter((email) => !entries.some((e) => e.komu === email)).slice(0, 8),
    [found, entries]
  )

  const addPerson = (email: string) => {
    setEntries((current) => [...current, { komu: email, role: 'ctenar' }])
    setQuery('')
  }

  return (
    <>
          <div className="space-y-5">
            <RadioGroup value={mode} onValueChange={(v) => setMode(v as ShareMode)} className="gap-3">
              {MODES.map((m) => (
                <div key={m.value} className="flex items-start gap-3">
                  <RadioGroupItem value={m.value} id={`share-mode-${m.value}`} className="mt-0.5" />
                  <div className="flex-1">
                    <Label htmlFor={`share-mode-${m.value}`} className="font-medium">
                      {t(m.label)}
                    </Label>
                    <p className="text-xs text-muted-foreground">{t(m.hint)}</p>
                  </div>
                  {m.value === 'vsichni' && mode === 'vsichni' && (
                    <RoleSelect
                      id="share-everyone-role"
                      label={t('sharing.everyoneRole')}
                      value={everyoneRole}
                      onChange={setEveryoneRole}
                    />
                  )}
                </div>
              ))}
            </RadioGroup>

            {mode !== 'nikdo' && (
              <div className="space-y-2">
                <Label htmlFor="share-add-person">{t('sharing.people')}</Label>
                {mode === 'vsichni' && (
                  <p className="text-xs text-muted-foreground">{t('sharing.extraPeopleHint')}</p>
                )}
                <div className="relative">
                  <Input
                    id="share-add-person"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder={t('sharing.addPlaceholder')}
                    autoComplete="off"
                  />
                  {trimmed.length > 0 && (
                    <ul className="absolute z-50 mt-1 max-h-48 w-full overflow-y-auto rounded-md border bg-popover p-1 shadow-md">
                      {suggestions.length === 0 ? (
                        <li className="px-2 py-1.5 text-xs text-muted-foreground">
                          {t('sharing.noUsersFound')}
                        </li>
                      ) : (
                        suggestions.map((email) => (
                          <li key={email}>
                            <button
                              type="button"
                              className="w-full rounded-sm px-2 py-1.5 text-left text-sm hover:bg-accent"
                              onClick={() => addPerson(email)}
                            >
                              {email}
                            </button>
                          </li>
                        ))
                      )}
                    </ul>
                  )}
                </div>
                <p className="text-xs text-muted-foreground">{t('sharing.onlyAccounts')}</p>

                {entries.length > 0 && (
                  <ul className="divide-y rounded-md border">
                    {entries.map((entry, index) => (
                      <li key={entry.komu} className="flex items-center gap-2 px-3 py-2">
                        <span className="flex-1 truncate text-sm">{entry.komu}</span>
                        <RoleSelect
                          id={`share-role-${index}`}
                          label={entry.komu}
                          value={entry.role}
                          onChange={(role) =>
                            setEntries((current) =>
                              current.map((e) => (e.komu === entry.komu ? { ...e, role } : e))
                            )
                          }
                        />
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          aria-label={t('sharing.remove', { email: entry.komu })}
                          onClick={() =>
                            setEntries((current) => current.filter((e) => e.komu !== entry.komu))
                          }
                        >
                          <X className="h-4 w-4" />
                        </Button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>
      <DialogFooter>
        <Button variant="outline" onClick={onCancel} disabled={pending}>
          {t('common.cancel')}
        </Button>
        <Button
          onClick={() =>
            void onSave({ rezim: mode, role_vsichni: everyoneRole, sdileni: mode === 'nikdo' ? [] : entries })
          }
          disabled={pending}
        >
          {pending && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
          {t('common.save')}
        </Button>
      </DialogFooter>
    </>
  )
}
