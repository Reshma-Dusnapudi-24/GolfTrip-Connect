import axios from 'axios'

import { API_BASE_URL, apiClient } from '../../../api/client'
import { useAuthStore } from '../store/auth.store'
import { restoreSession } from './session'

/** These never carry the access token. */
const NO_TOKEN = new Set([
  '/api/auth/login', '/api/auth/register', '/api/auth/refresh', '/api/auth/logout', '/api/auth/verify-email',
  '/api/health', '/api/db/health', '/api/ai/health',
])

const REFRESH_BEFORE_MS = 60_000

const hasControlCharacter = (path: string) =>
  Array.from(path).some((c) => c.charCodeAt(0) <= 32 || c.charCodeAt(0) === 127)

export function configureAuthInterceptors(onSessionEnded: () => void) {
  apiClient.interceptors.request.use(async (config) => {
    const path = config.url || ''
    if (!path.startsWith('/api/') || path.includes('\\') || hasControlCharacter(path)) {
      throw new Error('Blocked invalid API request path')
    }
    const url = new URL(apiClient.getUri(config), API_BASE_URL)
    if (url.origin !== API_BASE_URL || !url.pathname.startsWith('/api/') || url.username || url.password) {
      throw new Error('Blocked untrusted API destination')
    }
    if (NO_TOKEN.has(url.pathname)) {
      config.headers.delete('Authorization')
      return config
    }
    const { accessToken, expiresAt, status } = useAuthStore.getState()
    if (status === 'offline' || (accessToken && (expiresAt ?? 0) - Date.now() < REFRESH_BEFORE_MS)) {
      await restoreSession()
    }
    const token = useAuthStore.getState().accessToken
    if (token && !config.headers.has('Authorization')) config.headers.set('Authorization', `Bearer ${token}`)
    return config
  })

  apiClient.interceptors.response.use(undefined, (error: unknown) => {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      const token = useAuthStore.getState().accessToken
      if (token && error.config?.headers?.get('Authorization') === `Bearer ${token}`) onSessionEnded()
    }
    return Promise.reject(error)
  })
}
