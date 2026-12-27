import { api, statusOf } from '../../../lib/api'
import { store } from '../../../lib/store'
import { useAuthStore } from '../store/auth.store'
import type { LoginResponse, User } from '../types/auth.types'

let running: Promise<void> | null = null

/** Uses the HttpOnly session cookie to get a fresh short-lived token. */
export function restoreSession(): Promise<void> {
  running ??= restore().finally(() => { running = null })
  return running
}

async function restore() {
  const { setSession, setOffline, logout } = useAuthStore.getState()
  try {
    const session = await api.post<LoginResponse>('/api/auth/refresh')
    setSession(session)
    await remember(session.user)
  } catch (error) {
    const known = await store.user().catch(() => undefined)
    // Only a clear "no" ends the session. A missing server or signal keeps saved rounds usable.
    if (statusOf(error) === 401 || !known) logout()
    else setOffline(known as User)
  }
}

export const remember = (user: User) =>
  store.setUser({ id: user.id, first_name: user.first_name, last_name: user.last_name }).then(() => undefined, () => undefined)

export async function signOut() {
  await api.post('/api/auth/logout').catch(() => undefined)
  await Promise.allSettled([store.setUser(null), store.forgetRounds()]) // unsent scores stay on the device
  useAuthStore.getState().logout()
}
