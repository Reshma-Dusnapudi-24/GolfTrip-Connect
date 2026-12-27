import { useCallback, useEffect, useRef, useState } from 'react'

import { api, isOffline } from '../../lib/api'
import { store } from '../../lib/store'
import type { QueuedScore } from '../../lib/store'
import type { Cell, Round } from './types'

export interface SyncAnswer { results: { id: string; status: 'accepted' | 'duplicate' | 'rejected'; code: string | null; message: string | null }[]; round: Round }

let lastSeq = 0

/**
 * One round, scored on the device first. Every entry is durable in IndexedDB before it is shown
 * as saved, is resent until the server answers for it, and is safe to send twice.
 */
export function useRound(roundId: string, userId: string) {
  const [round, setRound] = useState<Round | null>(null)
  const [queue, setQueue] = useState<QueuedScore[]>([])
  const [offline, setOffline] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const busy = useRef(false)
  const again = useRef(false)

  const keep = useCallback(async (value: Round) => {
    setRound(value)
    setError(null)
    setOffline(false)
    await store.saveRound(userId, roundId, value).catch(() => undefined)
  }, [roundId, userId])

  const sync = useCallback(async () => {
    if (busy.current) { again.current = true; return }
    busy.current = true
    try {
      do {
        again.current = false
        const waiting = (await store.queue(userId, roundId)).filter((q) => !q.refused).slice(0, 200)
        if (waiting.length === 0) { await keep(await api.get<Round>(`/api/rounds/${roundId}`)); continue }
        const events = waiting.map(({ id, player_id, hole, result, strokes, parents, device_seq, recorded_at }) => ({ id, player_id, hole, result, strokes, parents, device_seq, recorded_at }))
        const answer = await api.post<SyncAnswer>(`/api/rounds/${roundId}/score-events:sync`, { device_id: await store.device(), events })
        for (const r of answer.results) {
          const entry = waiting.find((q) => q.id === r.id)
          if (!entry) continue
          // Entered with no signal before the round was started: keep it waiting, it will be accepted once play begins.
          if (r.code === 'round_setup') continue
          if (r.status === 'rejected') await store.add({ ...entry, refused: r.message ?? 'The server did not accept this score' })
          else await store.remove(entry.id)
        }
        await keep(answer.round)
        const left = await store.queue(userId, roundId)
        setQueue(left)
        if (left.some((q) => !q.refused && !waiting.some((w) => w.id === q.id))) again.current = true
      } while (again.current)
    } catch (e) {
      if (isOffline(e)) setOffline(true)
      else setError(e)
    } finally {
      busy.current = false
    }
  }, [keep, roundId, userId])

  useEffect(() => {
    let live = true
    void (async () => {
      const [saved, waiting] = await Promise.all([store.round<Round>(userId, roundId), store.queue(userId, roundId)]).catch(() => [undefined, []] as const)
      if (!live) return
      if (saved) setRound((now) => now ?? saved)
      setQueue([...waiting])
      await sync()
    })()
    const refresh = () => { if (document.visibilityState === 'visible') void sync() }
    const timer = window.setInterval(refresh, 10_000)
    window.addEventListener('online', refresh)
    document.addEventListener('visibilitychange', refresh)
    return () => { live = false; window.clearInterval(timer); window.removeEventListener('online', refresh); document.removeEventListener('visibilitychange', refresh) }
  }, [roundId, sync, userId])

  /** Resolves once the entry is safely on the device. Sending happens afterwards. */
  const score = useCallback(async (player_id: string, hole: number, result: QueuedScore['result'], strokes: number | null) => {
    if (!round) return
    const heads = round.scores.find((c) => c.player_id === player_id && c.hole === hole)?.heads ?? []
    lastSeq = Math.max(lastSeq + 1, Date.now())
    const id = crypto.randomUUID(), device_seq = lastSeq, recorded_at = new Date().toISOString()
    // Durable before the screen says anything.
    const entry = await store.addAfter((waiting) => ({
      id, user_id: userId, round_id: roundId, player_id, hole, result, strokes, device_seq, recorded_at,
      // Replaces only my own earlier entries. Someone else's different score stays, as a conflict.
      parents: [...heads.filter((h) => h.actor_id === userId).map((h) => h.id),
        ...waiting.filter((q) => !q.refused && q.user_id === userId && q.round_id === roundId && q.player_id === player_id && q.hole === hole)
          .sort((x, y) => x.device_seq - y.device_seq).map((q) => q.id)],
    }))
    setQueue((now) => [...now.filter((q) => q.id !== entry.id), entry])
    void sync()
  }, [round, roundId, sync, userId])

  const discard = useCallback(async (id: string) => { await store.remove(id); setQueue(await store.queue(userId, roundId)) }, [roundId, userId])

  const cell = (player_id: string, hole: number): (Pick<Cell, 'result' | 'strokes' | 'conflict'> & { waiting: boolean }) | undefined => {
    const pending = queue.findLast((q) => !q.refused && q.player_id === player_id && q.hole === hole)
    if (pending) return { result: pending.result, strokes: pending.strokes, conflict: false, waiting: true }
    const stored = round?.scores.find((c) => c.player_id === player_id && c.hole === hole)
    return stored && { ...stored, waiting: false }
  }

  return { round, offline, error, sync, score, discard, cell, waiting: queue.filter((q) => !q.refused), refused: queue.filter((q) => q.refused) }
}
