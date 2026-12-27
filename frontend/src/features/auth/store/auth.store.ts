import { create } from 'zustand'

import type { LoginResponse, User } from '../types/auth.types'

/** starting: checking for a session. offline: known user, no server; only saved rounds work. */
export type SessionStatus = 'starting' | 'in' | 'offline' | 'out'

interface AuthState {
  status: SessionStatus
  user: User | null
  accessToken: string | null
  expiresAt: number | null
  setSession: (response: LoginResponse) => void
  setOffline: (user: User) => void
  logout: () => void
}

const NOBODY = { status: 'out' as const, user: null, accessToken: null, expiresAt: null }

export const useAuthStore = create<AuthState>((set) => ({
  ...NOBODY,
  status: 'starting',
  setSession: (response) =>
    set({ status: 'in', user: response.user, accessToken: response.access_token, expiresAt: Date.now() + response.expires_in * 1000 }),
  setOffline: (user) => set({ status: 'offline', user, accessToken: null, expiresAt: null }),
  logout: () => set(NOBODY),
}))
