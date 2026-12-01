import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ChatConfigButton } from './ChatConfigDialog'

const hooks = vi.hoisted(() => ({ save: vi.fn(), role: undefined as string | undefined }))
vi.mock('@/lib/hooks/use-translation', () => ({
  useTranslation: () => ({ t: (key: string) => key, language: 'cs-CZ' }),
}))
vi.mock('@/lib/hooks/use-sharing', () => ({
  useNotebookAccess: () => (hooks.role ? { role: hooks.role } : undefined),
}))
vi.mock('@/lib/hooks/use-chat-config', () => ({
  useChatConfig: () => ({ data: { role: 'default', custom_role: null, length: 'default' }, isLoading: false }),
  useUpdateChatConfig: () => ({ mutateAsync: hooks.save, isPending: false }),
}))

describe('ChatConfigButton', () => {
  it('saves a custom role and the answer length', async () => {
    hooks.save.mockResolvedValue({})
    render(<ChatConfigButton notebookId="notebook:1" />)
    fireEvent.click(screen.getByRole('button', { name: 'chat.configTitle' }))
    fireEvent.click(screen.getByRole('button', { name: 'chat.configRoleCustom' }))
    const save = screen.getByRole('button', { name: 'common.save' })
    expect(save).toBeDisabled()
    fireEvent.change(screen.getByRole('textbox', { name: 'chat.configRoleCustom' }), {
      target: { value: ' Odpovídej jako auditor. ' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'chat.configLengthShorter' }))
    fireEvent.click(save)
    expect(hooks.save).toHaveBeenCalledWith({ role: 'custom', custom_role: 'Odpovídej jako auditor.', length: 'shorter' })
  })

  it('lets a reader look but not save', () => {
    hooks.role = 'ctenar'
    render(<ChatConfigButton notebookId="notebook:1" />)
    fireEvent.click(screen.getByRole('button', { name: 'chat.configTitle' }))
    expect(screen.getByText('chat.configReadOnly')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'common.save' })).toBeDisabled()
    hooks.role = undefined
  })
})
