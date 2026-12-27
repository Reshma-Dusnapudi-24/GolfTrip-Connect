import { readFileSync } from 'node:fs'

import { defineConfig, loadEnv } from 'vite'
import type { Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

/** Emits the service worker with the exact file list of this build, so scoring opens with no signal. */
function offlineShell(): Plugin {
  return {
    name: 'offline-shell',
    apply: 'build',
    generateBundle(_, bundle) {
      // Photographs are decoration: they are not downloaded ahead of time, so installing for offline scoring stays small.
      const files = Object.keys(bundle).filter((f) => f.startsWith('assets/') && !f.endsWith('.webp')).map((f) => `/${f}`)
      const list = ['/index.html', '/favicon.svg', '/manifest.webmanifest', ...files]
      const version = files.join('|').split('').reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7).toString(36)
      const source = readFileSync('src/sw.js', 'utf8')
        .replace('__FILES__', () => JSON.stringify(list)).replace('__VERSION__', () => version)
      this.emitFile({ type: 'asset', fileName: 'sw.js', source })
    },
  }
}

export default defineConfig(({ mode }) => {
  const target = loadEnv(mode, '.', 'API_').API_PROXY_TARGET || process.env.API_PROXY_TARGET || 'http://127.0.0.1:8000'
  const proxy = { '/api': { target, changeOrigin: false } }
  return {
    plugins: [react(), tailwindcss(), offlineShell()],
    server: { host: 'localhost', port: 5173, strictPort: true, proxy },
    preview: { host: 'localhost', port: 4173, strictPort: true, proxy },
  }
})
