import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

import './index.css'
import App from './App.tsx'
import { configureAuthInterceptors } from './features/auth/services/auth.interceptor'
import { useAuthStore } from './features/auth/store/auth.store'

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: true, staleTime: 15_000, networkMode: 'always' }, mutations: { networkMode: 'always' } },
})

configureAuthInterceptors(() => {
  useAuthStore.getState().logout()
  queryClient.clear()
})

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  void navigator.serviceWorker.register('/sw.js')
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
)
