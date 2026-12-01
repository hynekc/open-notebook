import { act, renderHook } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { SIGN_IN_PROXY_SIGN_OUT, useAuth } from './use-auth'

const { push, storeLogout, me } = vi.hoisted(() => ({
  push: vi.fn(),
  storeLogout: vi.fn(),
  me: vi.fn(),
}))

// The test setup mocks this hook globally; here the real one is tested
vi.unmock('@/lib/hooks/use-auth')

vi.mock('next/navigation', () => ({ useRouter: () => ({ push }) }))
vi.mock('@/lib/api/sharing', () => ({ sharingApi: { me: () => me() } }))
vi.mock('@/lib/stores/auth-store', () => ({
  useAuthStore: () => ({
    isAuthenticated: true,
    isLoading: false,
    login: vi.fn(),
    logout: storeLogout,
    checkAuth: vi.fn(),
    checkAuthRequired: vi.fn(),
    error: null,
    hasHydrated: true,
    authRequired: false,
  }),
}))

describe('useAuth logout', () => {
  const assign = vi.fn()

  beforeEach(() => {
    push.mockReset()
    storeLogout.mockReset()
    me.mockReset()
    assign.mockReset()
    Object.defineProperty(window, 'location', { value: { assign }, writable: true })
  })

  it('signs out at the sign-in proxy behind the access service', async () => {
    me.mockResolvedValue({ email: 'jana@example.lab', spravce: false })
    const { result } = renderHook(() => useAuth())
    await act(() => result.current.logout())
    expect(storeLogout).toHaveBeenCalled()
    expect(assign).toHaveBeenCalledWith(SIGN_IN_PROXY_SIGN_OUT)
    expect(push).not.toHaveBeenCalled()
  })

  it('goes to the password page without the access service', async () => {
    me.mockRejectedValue(new Error('404'))
    const { result } = renderHook(() => useAuth())
    await act(() => result.current.logout())
    expect(assign).not.toHaveBeenCalled()
    expect(push).toHaveBeenCalledWith('/login')
  })
})
