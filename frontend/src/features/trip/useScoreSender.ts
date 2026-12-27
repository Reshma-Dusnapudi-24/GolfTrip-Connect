import { useEffect } from 'react'

import { api } from '../../lib/api'
import { store } from '../../lib/store'
import { useAuthStore } from '../auth/store/auth.store'
import type { SyncAnswer } from './useRound'

/** Sends scores still waiting on this device from any screen, not only the round they belong to (SCR-001). */
export function useScoreSender() {
  const userId = useAuthStore((s) => s.user?.id)
  useEffect(() => {
    if (!userId) return
    let busy = false
    const send = async () => {
      // The round page does its own sending, with feedback.
      if (busy || !navigator.onLine || window.location.pathname.includes('/play/')) return
      busy = true
      try {
        const waiting = (await store.queue(userId)).filter((q) => !q.refused)
        for (const round of new Set(waiting.map((q) => q.round_id))) {
          const batch = waiting.filter((q) => q.round_id === round).slice(0, 200)
          const events = batch.map(({ id, player_id, hole, result, strokes, parents, device_seq, recorded_at }) => ({ id, player_id, hole, result, strokes, parents, device_seq, recorded_at }))
          const answer = await api.post<SyncAnswer>(`/api/rounds/${round}/score-events:sync`, { device_id: await store.device(), events })
          for (const r of answer.results) {
            const entry = batch.find((q) => q.id === r.id)
            if (!entry || r.code === 'round_setup') continue
            if (r.status === 'rejected') await store.add({ ...entry, refused: r.message ?? 'The server did not accept this score' })
            else await store.remove(entry.id)
          }
        }
      } catch {
        // Still offline or signed out: everything stays on the device for the next attempt.
      } finally {
        busy = false
      }
    }
    void send()
    const timer = window.setInterval(() => void send(), 30_000)
    const online = () => void send()
    window.addEventListener('online', online)
    return () => { window.clearInterval(timer); window.removeEventListener('online', online) }
  }, [userId])
}
