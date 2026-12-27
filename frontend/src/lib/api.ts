import axios from 'axios'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiClient } from '../api/client'

export const api = {
  get: <T,>(url: string) => apiClient.get<T>(url).then((r) => r.data),
  post: <T = void,>(url: string, body?: unknown) => apiClient.post<T>(url, body).then((r) => r.data),
  put: <T = void,>(url: string, body?: unknown) => apiClient.put<T>(url, body).then((r) => r.data),
  patch: <T = void,>(url: string, body?: unknown) => apiClient.patch<T>(url, body).then((r) => r.data),
  del: (url: string) => apiClient.delete(url).then(() => undefined),
}

export const statusOf = (error: unknown) => (axios.isAxiosError(error) ? error.response?.status : undefined)
export const isOffline = (error: unknown) => axios.isAxiosError(error) && !error.response

export interface FieldProblem { field: string; message: string }

export function fieldProblems(error: unknown): FieldProblem[] {
  return (axios.isAxiosError(error) && (error.response?.data as { errors?: FieldProblem[] } | undefined)?.errors) || []
}

/** "source_name" reads as "Source name"; "holes.0.par" as "Holes 1 par". */
function fieldName(field: string) {
  const words = field.split('.').map((part) => (/^\d+$/.test(part) ? String(Number(part) + 1) : part.replaceAll('_', ' '))).join(' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** The server explains itself in plain language, so show what it says. */
export function errorText(error: unknown): string {
  if (!axios.isAxiosError(error)) return error instanceof Error ? error.message : 'Something went wrong. Please try again.'
  if (!error.response) return 'You appear to be offline, or the server cannot be reached.'
  const data = error.response.data as { detail?: unknown; errors?: { field: string; message: string }[] } | undefined
  if (data?.errors?.length) return data.errors.map((e) => (e.field ? `${fieldName(e.field)}: ${e.message}` : e.message)).join('. ')
  if (typeof data?.detail === 'string') return data.detail
  return 'Something went wrong. Please try again.'
}

/** Reads share a trip-scoped key, so any change on a trip refreshes everything shown about it. */
export function useApi<T>(url: string | null, scope: string = 'app') {
  return useQuery<T>({ queryKey: [scope, url], queryFn: () => api.get<T>(url!), enabled: url !== null })
}

export function useAction<V = void, R = unknown>(run: (input: V) => Promise<R>, scope: string | null, done?: (result: R) => void) {
  const client = useQueryClient()
  return useMutation<R, unknown, V>({
    mutationFn: run,
    onSuccess: async (result) => {
      await client.invalidateQueries(scope ? { queryKey: [scope] } : undefined)
      // The older trip screens keep their own cache.
      if (scope) await client.invalidateQueries({ queryKey: ['trips'] })
      done?.(result)
    },
  })
}

export const fetchBlob = (url: string) => apiClient.get<Blob>(url, { responseType: 'blob' }).then((r) => r.data)

/** Files need the access token, so a plain link would not work. */
export async function download(url: string, name: string) {
  const href = URL.createObjectURL(await fetchBlob(url))
  Object.assign(document.createElement('a'), { href, download: name }).click()
  setTimeout(() => URL.revokeObjectURL(href), 10_000)
}
