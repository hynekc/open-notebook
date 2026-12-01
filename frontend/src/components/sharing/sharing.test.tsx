import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { NotebookAccess, NotebookSharing } from '@/lib/api/sharing'
import { NotebookAccessBadge } from './NotebookAccessBadge'
import { ShareNotebookButton } from './ShareNotebookButton'
import { filterByScope } from './NotebookScopeTabs'
import type { NotebookResponse } from '@/lib/types/api'

const state: {
  access: Record<string, NotebookAccess>
  sharing: NotebookSharing
  users: string[]
} = {
  access: {},
  sharing: { vlastnik: 'hynek@example.lab', rezim: 'nikdo', role_vsichni: 'ctenar', sdileni: [] },
  users: [],
}
const mutateAsync = vi.fn()

vi.mock('@/lib/hooks/use-sharing', () => ({
  useNotebookAccess: (id: string) => state.access[id],
  useNotebookSharing: () => ({ data: state.sharing, isLoading: false, dataUpdatedAt: 1 }),
  useShareUserSearch: () => ({ data: state.users }),
  useUpdateNotebookSharing: () => ({ mutateAsync, isPending: false }),
}))
vi.mock('@/lib/hooks/use-translation', () => ({
  useTranslation: () => ({
    t: (key: string, opts?: Record<string, unknown>) =>
      opts ? `${key}:${Object.values(opts).join(',')}` : key,
    language: 'cs-CZ',
  }),
}))

const own: NotebookAccess = { role: 'vlastnik', vlastnik: 'hynek@example.lab', rezim: 'nikdo', sdileno: 0 }

describe('NotebookAccessBadge', () => {
  beforeEach(() => {
    state.access = {}
  })

  it('shows nothing without the access service or for an unshared own notebook', () => {
    const { container, rerender } = render(<NotebookAccessBadge notebookId="notebook:1" />)
    expect(container).toBeEmptyDOMElement()
    state.access = { 'notebook:1': own }
    rerender(<NotebookAccessBadge notebookId="notebook:1" />)
    expect(container).toBeEmptyDOMElement()
  })

  it('tells the owner who it is shared with', () => {
    state.access = { 'notebook:1': { ...own, rezim: 'vybrani', sdileno: 3 } }
    const { rerender } = render(<NotebookAccessBadge notebookId="notebook:1" />)
    expect(screen.getByText('sharing.sharedWithCount:3')).toBeTruthy()
    state.access = { 'notebook:1': { ...own, rezim: 'vsichni', sdileno: 0 } }
    rerender(<NotebookAccessBadge notebookId="notebook:1" />)
    expect(screen.getByText('sharing.sharedWithEveryone')).toBeTruthy()
  })

  it('tells the recipient that it is a shared notebook, whose and with which role', () => {
    state.access = {
      'notebook:1': { role: 'ctenar', vlastnik: 'hynek@example.lab', rezim: null, sdileno: 0 },
    }
    render(<NotebookAccessBadge notebookId="notebook:1" />)
    const badge = screen.getByTestId('notebook-access-badge')
    expect(badge.textContent).toContain('sharing.sharedRole:sharing.roleReader')
    expect(badge.getAttribute('title')).toBe('sharing.ownerIs:hynek@example.lab')
  })
})

describe('ShareNotebookButton', () => {
  beforeEach(() => {
    mutateAsync.mockReset()
    mutateAsync.mockResolvedValue(state.sharing)
    state.sharing = { vlastnik: 'hynek@example.lab', rezim: 'nikdo', role_vsichni: 'ctenar', sdileni: [] }
    state.users = ['jana@example.lab', 'petr@example.lab']
  })

  it('only the owner gets the Share button', () => {
    state.access = { 'notebook:1': { role: 'editor', vlastnik: 'hynek@example.lab', rezim: null, sdileno: 0 } }
    render(<ShareNotebookButton notebookId="notebook:1" notebookName="Sešit" />)
    expect(screen.queryByRole('button', { name: /sharing.share/ })).toBeNull()
    expect(screen.getByTestId('notebook-access-badge')).toBeTruthy()
  })

  it('shares with selected people with an account', async () => {
    state.access = { 'notebook:1': own }
    render(<ShareNotebookButton notebookId="notebook:1" notebookName="Sešit" />)
    fireEvent.click(screen.getByRole('button', { name: /sharing.share/ }))

    fireEvent.click(screen.getByLabelText('sharing.modeSelected'))
    fireEvent.change(screen.getByLabelText('sharing.people'), { target: { value: 'jana' } })
    fireEvent.click(screen.getByRole('button', { name: 'jana@example.lab' }))
    expect(screen.getByText('jana@example.lab')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'common.save' }))
    await waitFor(() => expect(mutateAsync).toHaveBeenCalled())
    expect(mutateAsync).toHaveBeenCalledWith({
      rezim: 'vybrani',
      role_vsichni: 'ctenar',
      sdileni: [{ komu: 'jana@example.lab', role: 'ctenar' }],
    })
  })

  it('switching to Nobody sends no people', async () => {
    state.access = { 'notebook:1': { ...own, rezim: 'vybrani', sdileni: 1 } as NotebookAccess }
    state.sharing = {
      vlastnik: 'hynek@example.lab',
      rezim: 'vybrani',
      role_vsichni: 'ctenar',
      sdileni: [{ komu: 'jana@example.lab', role: 'editor' }],
    }
    render(<ShareNotebookButton notebookId="notebook:1" notebookName="Sešit" />)
    fireEvent.click(screen.getByRole('button', { name: /sharing.share/ }))
    fireEvent.click(screen.getByLabelText('sharing.modeNobody'))
    fireEvent.click(screen.getByRole('button', { name: 'common.save' }))
    await waitFor(() => expect(mutateAsync).toHaveBeenCalledWith({ rezim: 'nikdo', role_vsichni: 'ctenar', sdileni: [] }))
  })
})

describe('filterByScope', () => {
  const nbs = [{ id: 'notebook:1' }, { id: 'notebook:2' }] as NotebookResponse[]
  const access: Record<string, NotebookAccess> = {
    'notebook:1': own,
    'notebook:2': { role: 'ctenar', vlastnik: 'x@example.lab', rezim: null, sdileni: 0 } as unknown as NotebookAccess,
  }
  it('splits own and shared notebooks', () => {
    expect(filterByScope(nbs, 'all', access)).toHaveLength(2)
    expect(filterByScope(nbs, 'mine', access)?.map((n) => n.id)).toEqual(['notebook:1'])
    expect(filterByScope(nbs, 'shared', access)?.map((n) => n.id)).toEqual(['notebook:2'])
    expect(filterByScope(nbs, 'mine', undefined)).toHaveLength(2)
  })
})
